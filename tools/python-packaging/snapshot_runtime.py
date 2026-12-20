"""Validate and reconcile a bounded subset of LabKit Snapshot operations in Qt."""
from collections import Counter
from contextlib import ExitStack
from math import isfinite
from pathlib import Path

import numpy as np

from PySide6 import QtCore as C, QtWidgets as W

from matlab_datetime import datetime_string, is_datetime
from sdk_links import list_selection
from workbench import RangeInput, ReadonlyField, TableValueDelegate, Unsupported, readonly_text


def _list_of_text(value):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Unsupported("Expected a normalized text row")
    return value


def _file_labels(paths, statuses):
    files = [Path(path) for path in paths]
    counts = Counter(path.name for path in files)
    width = max(2, len(str(len(files))))
    labels = []
    for index, (path, status) in enumerate(zip(files, statuses, strict=True), 1):
        parent = f" ({path.parent.name})" if counts[path.name] > 1 and path.parent.name else ""
        suffix = f" [{status}]" if status else ""
        labels.append(f"{index:0{width}d} {path.name}{parent}{suffix}")
    return labels


def _set_file_status(field, value, compact):
    if compact:
        field.setPlainText(Path(value).name if value else "")
        field.setToolTip(value)
    else:
        field.setPlainText(value)
        field.setVisible(bool(value))


def _resize_file_collection(wrapper, target, policy):
    listing = wrapper.findChild(W.QListWidget)
    status = wrapper.findChild(ReadonlyField, target + "_status")
    base = policy.get("EmptyFileListHeight", 194) if not listing.count() else policy.get("FileListNoStatusHeight", 310)
    set_height = wrapper.setMinimumHeight if wrapper.property("fillsTab") else wrapper.setFixedHeight
    set_height(base + (0 if status.isHidden() else 64))


def _display_number(value):
    if type(value) is int:
        return str(value)
    if not isfinite(value):
        return "NaN" if value != value else "Inf" if value > 0 else "-Inf"
    if value == 0 or 1e-4 <= abs(value) < 1e6:
        return str(int(value)) if value.is_integer() else f"{value:.4f}"
    return f"{value:.4e}"


def prepare_snapshot(workbench, operations, renderers):
    """Build widget changes without mutating the current view or project."""
    planned = []
    seen = set()
    choices = {}
    range_limits = {}
    file_rows = {}
    file_statuses = {}
    prepared_lists = set()
    active_editors = set()
    table_shapes = {op["target"]: (len(op["value"]["Data"]),
                                  len(op["value"]["Data"][0]) if op["value"]["Data"] else 0)
                    for op in operations if op["kind"] == "tableData"}
    for operation in operations:
        key = (operation["target"], operation["kind"])
        if key in seen:
            raise Unsupported(f"Duplicate Snapshot operation {key}")
        seen.add(key)
        if key[1] == "limits":
            bounds = operation["value"]
            if not isinstance(bounds, list) or len(bounds) != 2 or not all(
                    type(bound) in (float, int) and isfinite(bound) for bound in bounds) or bounds[0] >= bounds[1]:
                raise Unsupported(f"Expected finite ordered limits for {key[0]}")
            range_limits[key[0]] = bounds
        if key[1] == "choices":
            choices[key[0]] = _list_of_text(operation["value"])
        if key[1] == "filePaths":
            file_rows[key[0]] = _list_of_text(operation["value"])
        if key[1] == "fileItemStatuses":
            file_statuses[key[0]] = _list_of_text(operation["value"])

    for op in operations:
        target, kind, value = (op[key] for key in ("target", "kind", "value"))
        if kind in ("rectangle", "scaleReference", "interval", "anchorPath", "pairedAnchors", "pointSlots", "regionSelection"):
            editor = workbench.interactions.get(target)
            if editor is None or editor.kind != kind:
                raise Unsupported(f"Unknown interaction target or kind: {target}/{kind}")
            for item, model in editor.updates(value):
                if model["Enabled"]:
                    if item.axis in active_editors:
                        raise Unsupported("Only one managed interaction can be active on each axes")
                    active_editors.add(item.axis)
                planned.append((3, item.axis, lambda item=item, model=model: item.update(model)))
            continue
        node = workbench.nodes.get(target)
        if not node or kind not in node["Capabilities"]:
            raise Unsupported(f"Invalid Snapshot target/capability: {target}/{kind}")
        wrapper = workbench.findChild(W.QWidget, target)
        widget = workbench.controls.get(target, wrapper)
        if kind == "choices":
            if not isinstance(widget, W.QComboBox):
                raise Unsupported(f"Choices require a selector: {target}")

            def replace(widget=widget, value=value):
                current = widget.currentText()
                widget.clear()
                widget.addItems(value)
                if current in value:
                    widget.setCurrentText(current)

            planned.append((0, widget, replace))
        elif kind == "value":
            if node["Kind"] == "plotArea":
                if not isinstance(value, str) or value not in getattr(widget, "buttons", {}):
                    raise Unsupported(f"Snapshot plot view is unavailable: {target}/{value}")
                apply = widget.select
            elif isinstance(widget, W.QComboBox) and isinstance(value, str):
                allowed = choices.get(target, [widget.itemText(i) for i in range(widget.count())])
                empty_selection = node["Kind"] == "field" and not allowed and value == ""
                if not empty_selection and value not in allowed:
                    raise Unsupported(f"Snapshot choice value is unavailable: {target}/{value}")
                apply = widget.setCurrentText
            elif isinstance(widget, W.QCheckBox) and type(value) is bool:
                apply = widget.setChecked
            elif isinstance(widget, ReadonlyField):
                if value is None or isinstance(value, np.ndarray) and value.dtype.kind == "U" and not value.size:
                    value = ""
                value = readonly_text(value)
                apply = widget.setPlainText
            elif isinstance(widget, (W.QLineEdit, W.QLabel)):
                if value is None or isinstance(value, np.ndarray) and value.dtype.kind == "U" and not value.size:
                    value = ""
                if not isinstance(value, str):
                    raise Unsupported(f"Expected text for Snapshot value: {target}")
                apply = widget.setText
            elif isinstance(widget, W.QSlider) and target in workbench.sliders and type(value) in (float, int) and isfinite(value):
                apply = workbench.sliders[target][1]
            elif isinstance(widget, RangeInput):
                lower, upper = range_limits.get(target, widget.limits())
                if (not isinstance(value, list) or len(value) != 2
                        or not all(type(item) in (float, int) and isfinite(item) and lower <= item <= upper
                                   for item in value)):
                    raise Unsupported(f"Expected a finite range value within limits: {target}")
                apply = widget.set_value
            elif isinstance(widget, W.QDoubleSpinBox) and type(value) in (float, int) and isfinite(value):
                lower, upper = range_limits.get(target, (widget.minimum(), widget.maximum()))
                if not lower <= value <= upper:
                    raise Unsupported(f"Snapshot numeric value out of range: {target}")
                apply = widget.setValue
            else:
                raise Unsupported(f"Unsupported Snapshot value for {target}")
            planned.append((1, widget, lambda apply=apply, value=value: apply(value)))
        elif kind == "limits" and isinstance(widget, W.QDoubleSpinBox):
            planned.append((0, widget, lambda widget=widget, value=value: widget.setRange(*value)))
        elif kind == "limits" and (target in workbench.sliders or isinstance(widget, RangeInput)):
            apply = widget.set_limits if isinstance(widget, RangeInput) else workbench.sliders[target][0]
            planned.append((0, widget, lambda apply=apply, value=value: apply(value)))
        elif kind == "text" and isinstance(value, str):
            if node["Kind"] == "fileList":
                label = wrapper.findChild(ReadonlyField, target + "_status")
                config = node["Configuration"]
                compact = config["SelectionMode"] == "single" and config["MaxFiles"] == 1
                def update_status(label=label, value=value, compact=compact, wrapper=wrapper, target=target):
                    _set_file_status(label, value, compact)
                    if not compact:
                        _resize_file_collection(wrapper, target, workbench.layout_policy)

                planned.append((1, label, update_status))
                continue
            elif node["Kind"] == "plotArea":
                label = wrapper.findChild(W.QLabel, target + "_title")
            elif isinstance(widget, W.QSlider):
                label = wrapper.findChild(W.QLabel, target + "_label")
            else:
                label = widget
            if isinstance(label, W.QPlainTextEdit):
                if label.toPlainText() != value:
                    planned.append((1, label, lambda label=label, value=value: label.setPlainText(value)))
                continue
            if not isinstance(label, (W.QLabel, W.QAbstractButton)):
                raise Unsupported(f"Unsupported Snapshot text target: {target}")
            if isinstance(label, W.QAbstractButton):
                value = value.replace("&", "&&")
            config = node["Configuration"]
            collapsible_slider_label = node["Kind"] == "slider" and not config["ShowValue"] and config["LabelPosition"] == "left"
            if node["Kind"] == "plotArea" or collapsible_slider_label:
                planned.append((1, label, lambda label=label, value=value: label.setVisible(bool(value))))
            planned.append((1, label, lambda label=label, value=value: label.setText(value)))
        elif kind == "enabled" and wrapper is not None and type(value) is bool:
            control = widget if node["Kind"] == "dataTable" else wrapper
            planned.append((1, control, lambda control=control, value=value: control.setEnabled(value)))
        elif kind in ("filePaths", "fileItemStatuses") and wrapper is not None:
            listing = wrapper.findChild(W.QListWidget)
            if listing is None:
                raise Unsupported(f"Snapshot file operations require a file list: {target}")
            if target in prepared_lists:
                continue
            prepared_lists.add(target)
            path_role = C.Qt.ItemDataRole.UserRole
            status_role = path_role + 1
            items = [listing.item(i) for i in range(listing.count())]
            current = [item.data(path_role) for item in items]
            paths = file_rows.get(target, current)
            prior = [item.data(status_role) or "" for item in items] if len(paths) == len(current) else []
            statuses = file_statuses.get(target, prior)
            if statuses and len(statuses) != len(paths):
                raise Unsupported(f"File item statuses must be empty or match file paths: {target}")
            statuses = statuses or [""] * len(paths)
            labels = _file_labels(paths, statuses)

            def update_files(listing=listing, paths=paths, statuses=statuses, labels=labels, current=current,
                             wrapper=wrapper, target=target, configuration=node["Configuration"]):
                if current != paths:
                    listing.clear()
                    for path in paths:
                        item = W.QListWidgetItem()
                        item.setData(path_role, path)
                        listing.addItem(item)
                for index, (label, status) in enumerate(zip(labels, statuses, strict=True)):
                    item = listing.item(index)
                    item.setText(label)
                    item.setData(status_role, status)
                if configuration["SelectionMode"] == "single" and configuration["MaxFiles"] == 1:
                    label = wrapper.findChild(ReadonlyField, target + "_status")
                    _set_file_status(label, paths[0] if paths else configuration["EmptyText"], compact=True)
                else:
                    wrapper.findChild(W.QLabel, target + "_empty").setVisible(not paths)
                    wrapper.findChild(W.QWidget, target + "_selectionActions").setVisible(bool(paths))
                    count = wrapper.findChild(W.QLabel, target + "_count")
                    if count is not None:
                        count.setText("1 file" if len(paths) == 1 else f"{len(paths)} files")
                    _resize_file_collection(wrapper, target, workbench.layout_policy)

                listing.refresh_preview()

            planned.append((0, listing, update_files))
        elif kind == "listSelection" and wrapper is not None:
            listing = wrapper.findChild(W.QListWidget)
            if listing is None or not isinstance(value, dict) or value.get("type") != "ListSelection":
                raise Unsupported(f"Expected ListSelection for file list: {target}")
            selection = list_selection(Ids=value["Ids"], Indices=value["Indices"])
            indices = selection["Indices"]
            count = len(file_rows[target]) if target in file_rows else listing.count()
            if (selection["Ids"] and workbench.file_panels is None) or any(i > count for i in indices):
                raise Unsupported(f"Unsupported selection indices for {target}")
            if node["Configuration"]["SelectionMode"] == "single" and len(indices) > 1:
                raise Unsupported(f"Expected a single selected row for {target}")

            def select(listing=listing, indices=frozenset(indices)):
                for row in range(listing.count()):
                    listing.item(row).setSelected(row + 1 in indices)
                if hasattr(listing, "refresh_preview"):
                    listing.refresh_preview()

            planned.append((1, listing, select))
        elif kind == "tableData" and isinstance(widget, W.QTableWidget):
            columns = _list_of_text(value["Columns"])
            row_names = _list_of_text(value["RowNames"])
            rows = value["Data"]
            edit_source = value.get("EditSource")
            if not columns:
                width = len(rows[0]) if rows else widget.columnCount()
                columns = [
                    item.text() if (item := widget.horizontalHeaderItem(index)) is not None else str(index + 1)
                    for index in range(width)
                ]
            if not row_names:
                row_names = getattr(widget, "labkit_table_row_names", [])
            editable = value["ColumnEditable"]
            flags = [editable] * len(columns) if isinstance(editable, bool) else editable
            if len(flags) != len(columns) or any(len(row) != len(columns) for row in rows):
                raise Unsupported(f"Unsupported Snapshot table shape/editability: {target}")
            has_edits = any(flags)
            if has_edits and not any(signal["Signal"] == "cellEdited" for signal in node["Signals"]):
                raise Unsupported(f"Editable Snapshot table requires an edit callback: {target}")
            if edit_source is not None:
                for column, can_edit in zip(edit_source.values(), flags, strict=True):
                    if can_edit and isinstance(column, np.ndarray) and column.dtype.kind not in "biufU":
                        raise Unsupported(f"Editable table column requires real numeric, logical or string values: {target}")
            items = []
            for row in rows:
                widgets = []
                for cell, can_edit in zip(row, flags, strict=True):
                    if isinstance(cell, np.generic):
                        cell = cell.item()
                    capture_edit = can_edit or has_edits and edit_source is None
                    if capture_edit and isinstance(cell, np.ndarray) and not cell.size:
                        cell = ""
                    if capture_edit and cell is not None and not isinstance(cell, (str, bool, int, float)):
                        raise Unsupported(f"Editable table requires scalar display cells: {target}")
                    if cell is None:
                        cell = ""
                    if is_datetime(cell):
                        display = datetime_string(cell)
                        if isinstance(display, np.ndarray):
                            raise Unsupported(f"Table requires scalar datetime cells: {target}")
                        text = "NaT" if display is None else display
                    else:
                        text = str(cell)
                    item = W.QTableWidgetItem(text)
                    if type(cell) in (int, float):
                        item.setData(TableValueDelegate.NUMBER_DISPLAY, _display_number(cell))
                        item.setTextAlignment(C.Qt.AlignmentFlag.AlignRight | C.Qt.AlignmentFlag.AlignVCenter)
                    if capture_edit and edit_source is None:
                        item.setData(C.Qt.ItemDataRole.UserRole, cell)
                    item.setFlags(item.flags() & ~(C.Qt.ItemFlag.ItemIsEditable | C.Qt.ItemFlag.ItemIsUserCheckable))
                    if can_edit and isinstance(cell, bool):
                        item.setText("")
                        item.setFlags(item.flags() | C.Qt.ItemFlag.ItemIsUserCheckable)
                        item.setCheckState(C.Qt.CheckState.Checked if cell else C.Qt.CheckState.Unchecked)
                    elif can_edit:
                        item.setFlags(item.flags() | C.Qt.ItemFlag.ItemIsEditable)
                    widgets.append(item)
                items.append(widgets)

            def populate(widget=widget, columns=columns, rows=items, row_names=row_names, edit_source=edit_source):
                widget.clear()
                widget.labkit_table_edit_source = edit_source
                widget.labkit_table_row_names = row_names
                widget.setColumnCount(len(columns))
                widget.setHorizontalHeaderLabels(columns)
                widget.setRowCount(len(rows))
                widget.verticalHeader().setVisible(bool(row_names))
                if row_names:
                    widget.setVerticalHeaderLabels(row_names[:len(rows)])
                for r, row in enumerate(rows):
                    for c, item in enumerate(row):
                        widget.setItem(r, c, item)

            planned.append((1, widget, populate))
        elif kind == "tableCellSelection" and isinstance(widget, W.QTableWidget):
            if not isinstance(value, dict) or value.get("type") != "TableCellSelection":
                raise Unsupported(f"Expected TableCellSelection for {target}")
            cells = [(int(row), int(column)) for row, column in value["CellIndices"]]
            height, width = table_shapes.get(target, (widget.rowCount(), widget.columnCount()))
            if any(not (1 <= row <= height and 1 <= col <= width) for row, col in cells):
                raise Unsupported(f"Selection lies outside table: {target}")

            def select_cells(widget=widget, cells=cells):
                widget.clearSelection()
                for row, column in cells:
                    widget.item(row - 1, column - 1).setSelected(True)

            planned.append((2, widget, select_cells))
        elif kind == "renderPlot" and wrapper is not None:
            reference = node["Renderer"]
            handler = renderers.get(reference.get("symbol")) if isinstance(reference, dict) else None
            if handler is None or reference.get("unlinked"):
                raise Unsupported(f"Unlinked Snapshot renderer: {target}")
            apply = handler(wrapper, value["Model"], value["ViewRevision"])
            if not callable(apply):
                raise Unsupported(f"Snapshot renderer did not prepare an update: {target}")
            planned.append((2, wrapper, apply))
            if value["WindowRequest"] or target in workbench.auxiliary_plots:
                apply_window = workbench.prepare_auxiliary_plot(node, wrapper, handler, value)
                planned.append((2, wrapper, apply_window))
        else:
            raise Unsupported(f"Snapshot operation is outside the supported subset: {target}/{kind}")

    for target, editor in workbench.interactions.items():
        if (target, editor.kind) not in seen:
            for item, model in editor.updates({"Enabled": False}):
                planned.append((3, item.axis, lambda item=item, model=model: item.update(model)))

    def commit():
        with ExitStack() as stack:
            for widget in {widget for _, widget, _ in planned}:
                stack.enter_context(C.QSignalBlocker(widget))
            for _, _, apply in sorted(planned, key=lambda item: item[0]):
                apply()

    return commit
