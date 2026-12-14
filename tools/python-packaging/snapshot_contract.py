"""Normalize LabKit Snapshot operations before they reach a view backend."""
from numbers import Real

import numpy as np

from matlab_numeric_values import round_scalar
from matlab_subset import clone, logical
from matlab_table import Table
from matlab_values import Cell, CellRows, NumericalError, Unsupported, strlength, cell_spread
from sdk_links import Snapshot


def snapshot_subtitle(snapshot, value):
    if not isinstance(snapshot, Snapshot) or not isinstance(value, str) or "\n" in value or "\r" in value:
        raise NumericalError("Window subtitle must be single-line scalar text.",
                             identifier="labkit:app:contract:InvalidValue")
    if snapshot.subtitle is not None:
        raise NumericalError("View snapshot repeats its window subtitle.",
                             identifier="labkit:app:contract:DuplicateId")
    return Snapshot(snapshot.operations, value)


def snapshot_include(snapshot, fragment):
    if not isinstance(snapshot, Snapshot) or not isinstance(fragment, Snapshot):
        raise NumericalError("View snapshot include requires another Snapshot.",
                             identifier="labkit:app:contract:InvalidValue")
    if fragment.subtitle is not None:
        snapshot = snapshot_subtitle(snapshot, fragment.subtitle)
    existing = {(item["kind"], item["target"]) for item in snapshot.operations}
    for item in fragment.operations:
        kind, target = item["kind"], item["target"]
        if (kind, target) in existing:
            raise NumericalError(f"View snapshot repeats {kind} for target {target}.",
                                 identifier="labkit:app:contract:DuplicateId")
    return Snapshot(snapshot.operations + fragment.operations, snapshot.subtitle)


def valid_anchor_points(value):
    data = np.asarray(value)
    return (data.dtype.kind in "iuf" and np.isfinite(data).all()
            and (not data.size or data.ndim == 2 and data.shape[1] == 2))


def point_slot_geometry(value):
    if not isinstance(value, dict):
        value = {"points": value}
    points = np.atleast_2d(value.get("points", ()))
    if points.ndim != 2 or points.shape[1] != 2 or not len(points) or points.dtype.kind not in "iuf":
        raise Unsupported("Point slots require a nonempty real N-by-2 point array")
    count = len(points)
    slot = np.asarray(value.get("selectedIndex", 1))
    if slot.size == 1 and slot.dtype.kind in "iuf" and np.isfinite(slot.item()):
        slot = int(np.clip(round_scalar(slot.item()), 1, count))
    else:
        slot = 1
    selected = np.asarray(value.get("selectedIndices", slot))
    if selected.dtype.kind not in "iuf":
        raise Unsupported("Point slot selection requires real indices")
    selected = round_scalar(selected[np.isfinite(selected)]).ravel(order="F")
    selected = list(dict.fromkeys(int(index) - 1 for index in selected if 1 <= index <= count))
    bounds = np.asarray(value.get("hitBounds", np.full((count, 4), np.nan)))
    if (bounds.shape != (count, 4) or bounds.dtype.kind not in "iuf"
            or np.isinf(bounds).any() or (bounds[:, 2:] < 0).any()):
        bounds = np.full((count, 4), np.nan)
    ellipse = np.asarray(value.get("hitEllipse", ()), dtype=bool).ravel(order="F")
    if ellipse.size != count:
        ellipse = np.zeros(count, dtype=bool)
    outlines = value.get("outlines", [])
    if isinstance(outlines, dict):
        outlines = [outlines]
    if outlines and len(outlines) != count:
        raise Unsupported("Each point must have a corresponding outline")
    for outline in outlines:
        vertices = np.asarray(outline["vertices"])
        if vertices.ndim != 2 or vertices.shape[1] != 2 or np.isinf(vertices).any():
            raise Unsupported("Expected two outline coordinates per vertex")
    shape = value.get("drawShape", "")
    if shape not in ("", "rectangle", "line", "circle"):
        raise Unsupported("Unknown point slot drawing mode")
    return {"Outlines": outlines, "DrawShape": shape,
            "DistanceScale": value.get("distanceScale", 1), "DistanceUnit": value.get("distanceUnit", ""),
            "Points": points.astype(float), "Selected": selected, "Slot": slot - 1,
            "HitBounds": bounds.copy(), "HitEllipse": ellipse.copy(),
            "Locked": logical(value.get("locked", False)),
            "BackgroundOnly": logical(value.get("backgroundClickOnly", False))}


def snapshot_operation(snapshot, kind, target, value, *, ViewRevision=0, WindowRequest=0,
                       Columns=(), RowNames=(), ColumnEditable=False, ImageSize=(), Enabled=True):
    if not isinstance(snapshot, Snapshot):
        raise NumericalError("labkit:app:contract:InvalidValue: Expected a Snapshot receiver.")
    if not isinstance(target, str) or not target:
        raise NumericalError("labkit:app:contract:InvalidValue: Expected a Snapshot target ID.")
    if any((target, kind) == (operation["target"], operation["kind"])
           for operation in snapshot.operations):
        raise NumericalError("labkit:app:contract:DuplicateId: Snapshot repeats an operation.")
    if isinstance(value, np.generic):
        value = value.item()
    if kind in ("choices", "filePaths", "fileItemStatuses"):
        value = [value] if isinstance(value, str) else np.asarray(value, dtype=object).ravel(order="F").tolist()
        valid = all(isinstance(item, str) for item in value)
    elif kind == "limits":
        bounds = np.asarray(value)
        valid = (bounds.shape in ((2,), (1, 2)) and bounds.dtype.kind in "iuf"
                 and np.isfinite(bounds).all() and bounds.flat[0] < bounds.flat[1])
        value = bounds.ravel().tolist()
    elif kind == "text":
        valid = isinstance(value, str)
    elif kind == "enabled":
        valid = isinstance(value, bool)
    elif kind == "value":
        valid = (isinstance(value, (str, bool, Real)) or value is None
                 or isinstance(value, np.ndarray) and value.dtype.kind == "U" and not value.size)
        if not valid:
            pair = np.asarray(value)
            valid = pair.shape in ((2,), (1, 2)) and pair.dtype.kind in "iuf" and np.isfinite(pair).all()
            if valid:
                value = pair.ravel().tolist()
    elif kind in ("tableCellSelection", "listSelection"):
        expected = {"tableCellSelection": "TableCellSelection", "listSelection": "ListSelection"}[kind]
        valid = isinstance(value, dict) and value.get("type") == expected
    elif kind in ("rectangle", "scaleReference", "interval", "anchorPath", "pairedAnchors", "pointSlots", "regionSelection"):
        shape = np.asarray(ImageSize)
        valid = (isinstance(Enabled, (bool, np.bool_))
                 and (not shape.size or shape.size >= 2 and shape.dtype.kind in "iuf"
                      and np.isfinite(shape.flat[:2]).all() and np.min(shape.flat[:2]) >= 1))
        if kind == "regionSelection":
            geometry = {}
        elif kind == "pointSlots":
            geometry = point_slot_geometry(value)
            valid = valid and (not Enabled or shape.size >= 2)
        elif kind == "pairedAnchors":
            if isinstance(value, Cell):
                value = list(cell_spread(value))
            if not isinstance(value, (list, dict)):
                raise Unsupported("Paired anchors require a cell or struct of point arrays")
            arrays = value.values() if isinstance(value, dict) else value
            valid = valid and all(valid_anchor_points(points) for points in arrays)
            geometry = {"PointSets": clone(value)}
        else:
            data = np.asarray(value)
            valid = valid and data.dtype.kind in "iuf" and (kind == "interval" or np.isfinite(data).all())
            if kind == "rectangle":
                valid = valid and data.shape in ((4,), (1, 4), (4, 1))
                geometry = {"Position": data.ravel().tolist()}
            elif kind == "interval":
                geometry = {"Range": sorted(data.flat) if data.size == 2 and np.isfinite(data).all() else []}
            else:
                valid = valid and (not data.size or data.ndim == 2 and data.shape[1] == 2
                                   and (kind == "anchorPath" or data.shape[0] <= 2))
                geometry = {"Points": data.tolist() if data.size else []}
        value = {**geometry, "ImageSize": shape.ravel()[:2].tolist(), "Enabled": bool(Enabled)}
    elif kind == "tableData":
        flags = np.asarray(ColumnEditable)
        if flags.dtype.kind != "b" or flags.ndim > 2 or flags.ndim == 2 and flags.shape[0] != 1:
            raise NumericalError("Snapshot ColumnEditable must be a logical scalar or row",
                                 identifier="labkit:app:contract:InvalidValue")
        if np.any(flags) and not (isinstance(value, Cell) or type(value) is Table):
            raise Unsupported("Editable Snapshot data requires a cell array or a table")
        columns = [Columns] if isinstance(Columns, str) else np.asarray(Columns).ravel(order="F").tolist()
        if flags.size != 1 and columns and flags.size != len(columns):
            raise NumericalError("Snapshot ColumnEditable must be scalar or match Columns",
                                 identifier="labkit:app:contract:InvalidValue")
        row_names = [RowNames] if isinstance(RowNames, str) else np.asarray(RowNames).ravel(order="F").tolist()
        if isinstance(value, Table):
            rows = list(zip(*value.values(), strict=True))
            columns = columns or list(value)
        elif isinstance(value, CellRows):
            rows = list(value)
        elif isinstance(value, Cell):
            rows = [list(value)] if value else []
            if value and value.shape[1] == 1:
                rows = [[item] for item in value]
        elif isinstance(value, (Real, np.ndarray)) and np.ndim(value) <= 2 and np.asarray(value).dtype.kind in "iuf":
            rows = np.atleast_2d(value).tolist() if np.size(value) else []
        else:
            raise Unsupported("Snapshot table data requires a numeric matrix, cell array, or table")
        valid = all(isinstance(item, str) for item in (*columns, *row_names))
        edit_source = clone(value) if type(value) is Table and np.any(flags) else None
        value = {"Columns": columns, "RowNames": row_names, "Data": rows, "ColumnEditable": flags.item() if flags.ndim == 0 else flags.ravel().tolist()}
        if edit_source is not None:
            value["EditSource"] = edit_source
    elif kind == "renderPlot":
        valid = (isinstance(ViewRevision, str) and strlength(ViewRevision) <= 4096
                 or isinstance(ViewRevision, Real) and not isinstance(ViewRevision, bool)
                 and np.isfinite(ViewRevision) and ViewRevision >= 0 and int(ViewRevision) == ViewRevision)
        valid = (valid and isinstance(WindowRequest, Real) and not isinstance(WindowRequest, bool)
                 and np.isfinite(WindowRequest) and WindowRequest >= 0 and int(WindowRequest) == WindowRequest)
        value = {"Model": value, "ViewRevision": ViewRevision, "WindowRequest": WindowRequest}
    else:
        raise Unsupported(f"Unlinked Snapshot operation {kind}")
    if not valid:
        raise NumericalError(f"labkit:app:contract:InvalidValue: Invalid Snapshot {kind} value.")
    return Snapshot(snapshot.operations + ({"target": target, "kind": kind, "value": value},),
                    snapshot.subtitle)
