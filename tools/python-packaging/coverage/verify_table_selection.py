"""Verify typed table selection against a real source-derived layout."""
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from declaration_plan import source_plan
from matlab_datetime import DateTimeValue
from matlab_subset import NumericalError, not_a_time
from snapshot_contract import Snapshot, snapshot_operation
from matlab_values import CellRows
from workbench import Workbench, WorkbenchTable
from snapshot_runtime import prepare_snapshot
from sdk_links import table_cell_selection

root_path = Path(__file__).resolve().parents[3]
plan = source_plan(root_path / "apps/gait/gait_analysis", "synthetic")
root = deepcopy(plan['nodes'][0])
table = next(node for node in plan['nodes'] if node['Id'] == 'stepTable')
file_panel = next(node for node in plan['nodes'] if node['Id'] == 'poseFile')
root['ChildIds'] = ['stepTable', 'poseFile']
root['Configuration']['HeaderAction'] = ''
plan.update(nodes=[root, table, file_panel])
callback = table['Signals'][0]['Callback']['symbol']
assert table['Signals'][0]['PayloadClass'] == 'labkit.app.event.TableCellSelection'
app = W.QApplication([])
observed = []

def handler(state, node, event):
    assert event['type'] == 'TableCellSelection'
    assert event['CellIndices'].shape[1] == 2
    observed.append(event['CellIndices'].tolist())
    state['session']['cells'] = observed[-1]
    return state

instant = datetime(2025, 2, 3, 4, 5, 6, tzinfo=UTC)

def present(window, state):
    data = CellRows([[DateTimeValue(instant, "yyyyMMdd_HHmmss"),
                      not_a_time(1, TimeZone="UTC"), 2, 3],
                     [4, 5, 6, 7]], shape=(2, 4))
    view = snapshot_operation(Snapshot(), 'tableData', 'stepTable', data)
    view = snapshot_operation(view, 'tableCellSelection', 'stepTable',
        table_cell_selection(np.array(state['session']['cells']).reshape(-1, 2)))
    view = snapshot_operation(view, "text", "poseFile", "No pose file loaded")
    return prepare_snapshot(window, view.operations, {})

window = Workbench(plan, {callback: handler}, initial_state={"project": {}, "session": {"cells": []}}, prepare_view=present)
try:
    widget = window.findChild(W.QTableWidget, 'stepTable')
    assert widget.rowCount() == 2 and not observed
    assert widget.item(0, 0).text() == instant.strftime("%Y%m%d_%H%M%S")
    assert widget.item(0, 1).text() == "NaT"
    assert window.findChild(W.QPlainTextEdit, 'poseFile_status').toPlainText() == 'No pose file loaded'
    widget.item(1, 2).setSelected(True)
    assert observed == [[[2.0, 3.0]]]
    assert window.state['session']['cells'] == [[2.0, 3.0]]
    assert [(i.row(), i.column()) for i in widget.selectedIndexes()] == [(1, 2)]
    widget.clearSelection()
    assert observed[-1] == []
    assert len(observed) == 2
    for invalid in ([[0, 2]], [[1, 2], [1, 2]], [[1, 1.5]]):
        try:
            table_cell_selection(invalid)
        except NumericalError:
            continue
        raise AssertionError(invalid)
    widget.setRowCount(30)
    window.resize(1100, 720)
    window.layout().setGeometry(window.rect())
    window.render(G.QPixmap(window.size()))
    bar = widget.verticalScrollBar()
    assert bar.maximum() > 0
    options = W.QStyleOptionSlider()
    bar.initStyleOption(options)
    thumb = bar.style().subControlRect(W.QStyle.ComplexControl.CC_ScrollBar, options,
                                      W.QStyle.SubControl.SC_ScrollBarSlider, bar)
    assert thumb.top() == widget.horizontalHeader().height(), thumb
finally:
    window.close()
print("PASS actual Gait dataTable declaration, typed Qt event, snapshot restoration and scrollbar below headings")

table = WorkbenchTable()
names = ["Short", "Long scientific measurement", "Value"]
table.setColumnCount(len(names))
table.setHorizontalHeaderLabels(names)
table.resize(210, 120)
table.render(G.QPixmap(table.size()))
assert not table.isVisible()
assert table.columnWidth(0) == table.horizontalHeader().minimumSectionSize()
assert table.columnWidth(1) > 2 * table.columnWidth(0)
assert table.horizontalScrollBar().maximum() > 0
table.resize(820, 120)
table.render(G.QPixmap(table.size()))
assert sum(table.columnWidth(column) for column in range(table.columnCount())) == table.viewport().width()
assert table.horizontalScrollBar().maximum() == 0
for rows in (25, 1):
    table.setRowCount(rows)
    table.render(G.QPixmap(table.size()))
    assert bool(table.verticalScrollBar().maximum()) == (rows == 25)
    assert sum(table.columnWidth(column) for column in range(table.columnCount())) == table.viewport().width()
    assert table.horizontalScrollBar().maximum() == 0
# Resizing and refreshing a populated table preserve the cumulative native
# row geometry without changing which cells receive a selection.
for rows in (25, 3, 30):
    table.setRowCount(rows)
    for row in range(rows):
        assert table.rowViewportPosition(row) == round(row * 70 / 3)
table.close()
print("PASS narrow data tables keep long headings readable and wider tables fill the viewport")
