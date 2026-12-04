"""Exercise editable cells with the source-derived Mark-10 contract."""
from copy import deepcopy
from pathlib import Path

from PySide6 import QtCore as C, QtWidgets as W

from declaration_plan import source_plan
from link_matlab import link
from matlab_subset import CallbackContext, CellRows
from snapshot_contract import Snapshot, snapshot_operation
from snapshot_runtime import prepare_snapshot
from workbench import Workbench

root = Path(__file__).resolve().parents[3] / "apps/force_gauges/mark10_monitor"
plan = source_plan(root, "synthetic")
workbench = deepcopy(plan["nodes"][0])
table = next(node for node in plan["nodes"] if node["Id"] == "strainWindows")
workbench["ChildIds"] = [table["Id"]]
workbench["Configuration"]["HeaderAction"] = ""
initial = {"analysis": {"windows": CellRows([[True, "Test window", 1.5, 5.0]]), "resultRevision": 2}}
plan.update(nodes=[workbench, table])
symbol = next(signal["Callback"]["symbol"] for signal in table["Signals"] if signal["Signal"] == "cellEdited")
code, _ = link([symbol], [root])
scope = {}
exec(code, scope)
callback = scope["ENTRIES"][symbol]
events = []
context = CallbackContext(alert=lambda *_: None, inform=lambda *_: None)

def edit(state, _, value):
    events.append(value)

    return callback(state, value, context)

def present(window, state):
    view = snapshot_operation(Snapshot(), "tableData", table["Id"], state["session"]["analysis"]["windows"],
                              Columns=table["Configuration"]["Columns"], ColumnEditable=True)
    return prepare_snapshot(window, view.operations, {})

app = W.QApplication([])
window = Workbench(plan, {symbol: edit}, initial_state={"project": {}, "session": initial}, prepare_view=present)
try:
    widget = window.findChild(W.QTableWidget, table["Id"])
    widget.item(0, 2).setText("2.125")
    assert not window.status.text(), window.status.text()
    assert events[-1]["Data"] == [[True, "Test window", 2.125, 5.0]]
    assert events[-1]["PreviousValue"] == 1.5 and events[-1]["NewValue"] == 2.125
    assert events[-1]["ColumnId"] == "From %" and events[-1]["RowIndex"] == 1
    assert window.state["session"]["analysis"]["resultRevision"] == 3
    widget.item(0, 2).setText("10")
    assert "must be less" in window.status.text(), window.status.text()
    assert widget.item(0, 2).text() == "2.125"
    assert window.state["session"]["analysis"]["resultRevision"] == 3
    widget.item(0, 0).setCheckState(C.Qt.CheckState.Unchecked)
    assert events[-1]["NewValue"] is False
    assert window.state["session"]["analysis"]["windows"][0][0] is False
    print("PASS Mark-10 compiled callback numeric/boolean edits and rollback")
finally:
    window.close()
