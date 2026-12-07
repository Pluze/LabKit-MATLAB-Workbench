"""Check native Snapshot inclusion semantics through generated code and Qt."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtWidgets as W

from build_diagnostics import TranslationError
from declaration_plan import layout_nodes
from declaration_source import DeclarationEvaluator
from declared_runtime import presenter
from link_matlab import link
from matlab_subset import Cell, NumericalError, Text, join_text_vector
from snapshot_contract import Snapshot, snapshot_operation

with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "includeProbe.m").write_text(
        """function view = includeProbe(mode)
base = labkit.app.view.Snapshot().enabled("generate", true);
fragment = labkit.app.view.Snapshot().text("status", strjoin(["one"; "two"], newline)) ...
    .tableData("results", {'first', 1; 'second', 2}, "Columns", ["Metric", "Value"]);
if mode == 1
    view = base.include(fragment.windowSubtitle("Synthetic run"));
elseif mode == 2
    view = base.include(base);
elseif mode == 3
    view = base.include(1);
elseif mode == 4
    view = fragment.windowSubtitle("").include(fragment.windowSubtitle("Duplicate"));
elseif mode == 5
    view = makeBase().limits("range", [0 3]);
elseif mode == 6
    view = makeBase().limits("range", [3 0]);
elseif mode == 7
    view = makeBase().value("empty", join(compose("%.8g", []), " ")) ...
        .value("missing", join(strings(0, 1), "|"));
else
    view = base.include(labkit.app.view.Snapshot());
end
end

function view = makeBase()
view = labkit.app.view.Snapshot();
end
"""
    )
    code, _ = link(["includeProbe"], [source])
scope = {}
exec(code, scope)
probe = scope["ENTRIES"]["includeProbe"]
combined = probe(1)
assert combined.subtitle == "Synthetic run"
assert [(item["kind"], item["target"], item["value"]) for item in combined.operations[:2]] == [
    ("enabled", "generate", True), ("text", "status", "one\ntwo"),
]
assert combined.operations[2]["value"]["Data"] == [["first", 1], ["second", 2]]
assert probe(5).operations == ({"kind": "limits", "target": "range", "value": [0, 3]},)
assert len(probe(0).operations) == 1 and probe(0).subtitle is None
for mode, identifier in ((2, "DuplicateId"), (3, "InvalidValue"), (4, "DuplicateId"), (6, "InvalidValue")):
    try:
        probe(mode)
    except NumericalError as error:
        assert error.identifier == f"labkit:app:contract:{identifier}"
    else:
        raise AssertionError(f"Invalid snapshot was accepted for mode {mode}")

for bounds in ([[0], [3]], [0, float("inf")]):
    try:
        snapshot_operation(Snapshot(), "limits", "range", bounds)
    except NumericalError as error:
        assert error.identifier == "labkit:app:contract:InvalidValue"
    else:
        raise AssertionError(f"Invalid snapshot bounds accepted: {bounds}")


assert type(join_text_vector(Cell(["a", "b"], shape=(2, 1)), "|")) is str
assert join_text_vector(Cell(["a", "b"]), "|") == "a|b"
assert type(join_text_vector(Text("a"))) is Text

app = W.QApplication([])
widget = W.QWidget()
widget.interactions = {}
widget.setWindowTitle("Fixture")
button, status = W.QPushButton(widget), W.QLabel(widget)
results = W.QTableWidget(widget)
results.setObjectName("results")
button.setObjectName("generate")
status.setObjectName("status")
empty = W.QLineEdit("stale", widget)
missing = W.QLineEdit("stale", widget)
widget.controls = {"generate": button, "status": status, "empty": empty, "missing": missing}
widget.nodes = {
    "generate": {"Id": "generate", "Kind": "button", "Capabilities": ["enabled", "text"],
                 "Configuration": {"Label": "Generate"}},
    "status": {"Id": "status", "Kind": "statusPanel", "Capabilities": ["text"],
               "Configuration": {"Text": ""}},
    "results": {"Id": "results", "Kind": "dataTable", "Capabilities": ["tableData"],
                "Configuration": {}},
    "empty": {"Id": "empty", "Kind": "field", "Capabilities": ["value"], "Configuration": {"Kind": "text", "Bind": "", "Value": "stale"}},
    "missing": {"Id": "missing", "Kind": "field", "Capabilities": ["value"], "Configuration": {"Kind": "text", "Bind": "", "Value": "stale"}},
}
prepare = presenter({"lifecycle.PresentWorkbench": lambda state: combined if state else Snapshot()},
                    None, {}, "Fixture")
apply = prepare(widget, True)
assert widget.windowTitle() == "Fixture" and status.text() == ""
apply()
assert widget.windowTitle() == "Fixture — Synthetic run" and status.text() == "one\ntwo"
assert results.item(1, 0).text() == "second" and results.item(1, 1).text() == "2"
prepare(widget, False)()
assert widget.windowTitle() == "Fixture" and status.text() == ""
prepare = presenter({"lifecycle.PresentWorkbench": lambda state: probe(7)}, None, {}, "Fixture")
apply = prepare(widget, None)
assert empty.text() == missing.text() == "stale"
apply()
assert empty.text() == missing.text() == ""
widget.close()
print("PASS generated Snapshot inclusion, conflicts and staged subtitle")

with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "invalidEditFlags.m").write_text(
        'function view = invalidEditFlags()\n'
        'view = labkit.app.view.Snapshot().tableData("results", {1}, ColumnEditable=1);\n'
        'end\n'
    )
    try:
        link(["invalidEditFlags"], [source])
    except TranslationError as error:
        assert error.phase == "semantic" and "invalidEditFlags.m:2" in error.location, str(error)
        assert error.code == "invalid-snapshot-column-editable"
    else:
        raise AssertionError("Numeric edit flag passed compilation")

for editable in ([[True], [False]], [True, False, True]):
    try:
        snapshot_operation(Snapshot(), "tableData", "results", Cell([1, 2]),
                           Columns=["First", "Second"], ColumnEditable=editable)
    except NumericalError as error:
        assert error.identifier == "labkit:app:contract:InvalidValue"
    else:
        raise AssertionError(f"Invalid column flags were accepted: {editable}")
print("PASS Snapshot positional options, source-located diagnostics and dynamic edit flags")

with TemporaryDirectory() as directory:
    source = Path(directory)
    for flags, message in (
        ("1", "logical scalar or row"),
        ("[true; false]", "logical scalar or row"),
        ("[true false true]", "scalar or match Columns"),
        ("[true false]", "must declare OnCellEdited"),
        ("[false false]", None),
    ):
        probe_source = source / "tableProbe.m"
        probe_source.write_text(
            'function node = tableProbe()\n'
            'node = labkit.app.layout.dataTable("results", Columns=["A", "B"], '
            f'ColumnEditable={flags});\nend\n'
        )
        node = DeclarationEvaluator(source).function(probe_source, "tableProbe")
        try:
            plan = layout_nodes(node)
        except TranslationError as error:
            assert message is not None and message in str(error), str(error)
            assert error.phase == "declaration" and "tableProbe.m:2" in error.location
        else:
            assert message is None and plan[0]["Configuration"]["ColumnEditable"] == [False, False]
print("PASS declaration preflight rejects invalid editable table layouts")
