"""Exercise editable cells with the source-derived Mark-10 contract."""
from copy import deepcopy
from pathlib import Path

import numpy as np
from PySide6 import QtCore as C, QtWidgets as W

from declaration_plan import source_plan
from link_matlab import link
from matlab_subset import CallbackContext, CellRows, pairwise
from matlab_table import Table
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

original = Table({
    "Temperature": np.array([10, -20]),
    "Factor": np.array([2, 3], dtype=np.float32),
    "Label": np.array(["A", "B"]),
    "Enabled": np.array([True, True]),
    "Counter": np.array([1, 2], dtype=np.uint64),
})
named_events = []


def edit_named(state, _, event):
    named_events.append(event)
    if event["NewValue"] == "reject":
        raise ValueError("Rejected table label")
    state["project"]["values"] = event["Data"]
    return state


def present_named(window, state):
    view = snapshot_operation(Snapshot(), "tableData", table["Id"], state["project"]["values"],
                              Columns=["Temperature (K)", "Factor", "Label", "Enabled", "Counter"],
                              ColumnEditable=True)
    return prepare_snapshot(window, view.operations, {})


table["Configuration"]["RowNames"] = ["first", "second", "spare"]
with_state = {"project": {"values": original}, "session": {}}
window = Workbench(plan, {symbol: edit_named}, initial_state=with_state, prepare_view=present_named)
try:
    widget = window.findChild(W.QTableWidget, table["Id"])
    widget.item(1, 0).setText("8.25")
    event = named_events[-1]
    assert event["PreviousValue"] == -20 and event["NewValue"] == 8.25
    assert event["RowId"] == "second" and event["ColumnId"] == "Temperature (K)"
    assert type(event["Data"]) is Table and list(event["Data"]) == list(original)
    np.testing.assert_array_equal(event["Data"]["Temperature"], [10, 8.25])
    np.testing.assert_array_equal(original["Temperature"], [10, -20])
    widget.item(0, 1).setText("2.125")
    assert named_events[-1]["Data"]["Factor"].dtype == np.float32
    widget.item(1, 2).setText("Longer label")
    assert named_events[-1]["Data"]["Label"].tolist() == ["A", "Longer label"]
    widget.item(1, 2).setText("reject")
    assert widget.item(1, 2).text() == "Longer label"
    assert window.state["project"]["values"]["Label"].tolist() == ["A", "Longer label"]
    widget.item(1, 3).setCheckState(C.Qt.CheckState.Unchecked)
    assert named_events[-1]["NewValue"] is False
    assert named_events[-1]["Data"]["Enabled"].tolist() == [True, False]
    assert original["Enabled"].tolist() == [True, True]
    widget.item(0, 4).setText("18446744073709551614")
    assert int(named_events[-1]["NewValue"]) == 18446744073709551614
    assert named_events[-1]["Data"]["Counter"].dtype == np.uint64
    widget.item(0, 4).setText("invalid")
    assert widget.item(0, 4).text() == "18446744073709551614"
    assert window.status.text() == "Enter a numeric table value."
    values = Table({name: np.append(column, column[-1]) for name, column in original.items()})
    present_named(window, {"project": {"values": values}})()
    assert widget.verticalHeaderItem(2).text() == "spare"
    override = snapshot_operation(Snapshot(), "tableData", table["Id"], original, RowNames=["override"])
    prepare_snapshot(window, override.operations, {})()
    assert widget.verticalHeaderItem(0).text() == "override"
    present_named(window, {"project": {"values": values}})()
    assert widget.verticalHeaderItem(0).text() == "override"
    assert widget.verticalHeaderItem(2) is None
    print("PASS editable named tables retain proposed data, types, labels and rollback")
finally:
    window.close()

# Table variables preserve column orientation in elementwise operations.
scaled = np.array([[10], [20]])
temperature = original["Temperature"]
np.testing.assert_array_equal(pairwise("multiply", scaled, temperature), [[100], [-400]])
np.testing.assert_array_equal(pairwise("multiply", temperature, scaled), [[100], [-400]])
np.testing.assert_array_equal(pairwise("multiply", temperature, np.array([10, 20])),
                              [[100, 200], [-200, -400]])
np.testing.assert_array_equal(pairwise("add", temperature, 1), [[11], [-19]])
