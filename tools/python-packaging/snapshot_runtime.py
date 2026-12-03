"""Validate and reconcile a bounded subset of LabKit Snapshot operations in Qt."""
from contextlib import ExitStack
from math import isfinite
from pathlib import Path

import numpy as np

from PySide6 import QtCore as C, QtWidgets as W

from sdk_links import list_selection
from workbench import Unsupported


def _list_of_text(value):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Unsupported("Expected a normalized text row")
    return value


def prepare_snapshot(workbench, operations, renderers):
    """Build widget changes without mutating the current view or project."""
    planned = []
    seen = set()
    choices = {}
    file_rows = {}
    active_editors = set()
    table_shapes = {op["target"]: (len(op["value"]["Data"]),
                                  len(op["value"]["Data"][0]) if op["value"]["Data"] else 0)
                    for op in operations if op["kind"] == "tableData"}
    for operation in operations:
        key = (operation["target"], operation["kind"])
        if key in seen:
            raise Unsupported(f"Duplicate Snapshot operation {key}")
        seen.add(key)
        if key[1] == "choices":
            choices[key[0]] = _list_of_text(operation["value"])
        if key[1] == "filePaths":
            file_rows[key[0]] = _list_of_text(operation["value"])

    for op in operations:
        target, kind, value = (op[key] for key in ("target", "kind", "value"))
        if kind in ("rectangle", "scaleReference"):
            editor = workbench.interactions.get(target)
            if editor is None or editor.kind != kind:
                raise Unsupported(f"Unknown interaction target or kind: {target}/{kind}")
            if value["Enabled"]:
                if editor.axis in active_editors:
                    raise Unsupported("Only one managed interaction can be active on each axes")
                active_editors.add(editor.axis)
            planned.append((3, editor.axis, lambda editor=editor, value=value: editor.update(value)))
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
            if isinstance(widget, W.QComboBox):
                allowed = choices.get(target, [widget.itemText(i) for i in range(widget.count())])
                if value not in allowed:
                    raise Unsupported(f"Snapshot choice value is unavailable: {target}/{value}")
                if node["Kind"] == "plotArea":
                    apply = lambda value, target=target: workbench.set_plot_mode(target, value)
                else:
                    apply = widget.setCurrentText
            elif isinstance(widget, W.QCheckBox) and type(value) is bool:
                apply = widget.setChecked
            elif isinstance(widget, (W.QLineEdit, W.QLabel)) and isinstance(value, str):
                apply = widget.setText
            elif isinstance(widget, W.QSlider) and target in workbench.sliders and type(value) in (float, int) and isfinite(value):
                apply = workbench.sliders[target][1]
            elif isinstance(widget, W.QDoubleSpinBox) and type(value) in (float, int) and isfinite(value):
                if not widget.minimum() <= value <= widget.maximum():
                    raise Unsupported(f"Snapshot numeric value out of range: {target}")
                apply = widget.setValue
            else:
                raise Unsupported(f"Unsupported Snapshot value for {target}")
            planned.append((1, widget, lambda apply=apply, value=value: apply(value)))
        elif kind == "limits" and target in workbench.sliders:
            if not isinstance(value, list) or len(value) != 2 or not all(
                    type(bound) in (float, int) and isfinite(bound) for bound in value) or value[0] >= value[1]:
                raise Unsupported(f"Expected finite ordered slider limits for {target}")
            apply = workbench.sliders[target][0]
            planned.append((0, widget, lambda apply=apply, value=value: apply(value)))
        elif kind == "text" and isinstance(value, str):
            if node["Kind"] == "fileList":
                label = wrapper.findChild(W.QLabel, target + "_status")
            elif isinstance(widget, W.QSlider):
                label = wrapper.findChild(W.QLabel, target + "_label")
            else:
                label = widget
            if not isinstance(label, (W.QLabel, W.QPushButton)):
                raise Unsupported(f"Unsupported Snapshot text target: {target}")
            planned.append((1, label, lambda label=label, value=value: label.setText(value)))
        elif kind == "enabled" and wrapper is not None and type(value) is bool:
            planned.append((1, wrapper, lambda wrapper=wrapper, value=value: wrapper.setEnabled(value)))
        elif kind == "filePaths" and wrapper is not None:
            listing = wrapper.findChild(W.QListWidget)
            paths = _list_of_text(value)
            if listing is None:
                raise Unsupported(f"Snapshot file paths require a file list: {target}")

            def list_paths(listing=listing, paths=paths):
                current = [listing.item(i).data(C.Qt.ItemDataRole.UserRole) for i in range(listing.count())]
                if current == paths:
                    return
                listing.clear()
                for path in paths:
                    item = W.QListWidgetItem(Path(path).name)
                    item.setData(C.Qt.ItemDataRole.UserRole, path)
                    listing.addItem(item)

            planned.append((0, listing, list_paths))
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

            planned.append((1, listing, select))
        elif kind == "tableData" and isinstance(widget, W.QTableWidget):
            columns = _list_of_text(value["Columns"])
            row_names = _list_of_text(value["RowNames"])
            rows = value["Data"]
            if not columns:
                width = len(rows[0]) if rows else widget.columnCount()
                columns = [
                    item.text() if (item := widget.horizontalHeaderItem(index)) is not None else str(index + 1)
                    for index in range(width)
                ]
            if not row_names and len(rows) == widget.rowCount():
                previous = [widget.verticalHeaderItem(index) for index in range(widget.rowCount())]
                if previous and all(item is not None for item in previous):
                    row_names = [item.text() for item in previous]
            editable = value["ColumnEditable"]
            flags = [editable] * len(columns) if isinstance(editable, bool) else editable
            if len(flags) != len(columns) or any(len(row) != len(columns) for row in rows):
                raise Unsupported(f"Unsupported Snapshot table shape/editability: {target}")
            has_edits = any(flags)
            if has_edits and not any(signal["Signal"] == "cellEdited" for signal in node["Signals"]):
                raise Unsupported(f"Editable Snapshot table requires an edit callback: {target}")
            if row_names and len(row_names) != len(rows):
                raise Unsupported(f"Snapshot row names do not match table: {target}")
            items = []
            for row in rows:
                widgets = []
                for cell, can_edit in zip(row, flags, strict=True):
                    if isinstance(cell, np.generic):
                        cell = cell.item()
                    if has_edits and isinstance(cell, np.ndarray) and not cell.size:
                        cell = ""
                    if has_edits and cell is not None and not isinstance(cell, (str, bool, int, float)):
                        raise Unsupported(f"Editable table requires scalar display cells: {target}")
                    if cell is None:
                        cell = ""
                    item = W.QTableWidgetItem(str(cell))
                    if has_edits:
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

            def populate(widget=widget, columns=columns, rows=items, row_names=row_names):
                widget.clear()
                widget.setColumnCount(len(columns))
                widget.setHorizontalHeaderLabels(columns)
                widget.setRowCount(len(rows))
                if row_names:
                    widget.setVerticalHeaderLabels(row_names)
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
            if handler is None or reference.get("unlinked") or value["WindowRequest"] != 0:
                raise Unsupported(f"Unlinked Snapshot renderer or auxiliary window: {target}")
            apply = handler(wrapper, value["Model"], value["ViewRevision"])
            if not callable(apply):
                raise Unsupported(f"Snapshot renderer did not prepare an update: {target}")
            planned.append((2, wrapper, apply))
        else:
            raise Unsupported(f"Snapshot operation is outside the supported subset: {target}/{kind}")

    for target, editor in workbench.interactions.items():
        if (target, editor.kind) not in seen:
            planned.append((3, editor.axis, lambda editor=editor: editor.update({"Enabled": False})))

    def commit():
        with ExitStack() as stack:
            for widget in {widget for _, widget, _ in planned}:
                stack.enter_context(C.QSignalBlocker(widget))
            for _, _, apply in sorted(planned, key=lambda item: item[0]):
                apply()

    return commit
