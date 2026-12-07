"""Compare source workspace plans and exercise staged page contexts in Qt."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from ast_probe import TranslationError
from PySide6 import QtWidgets as W

from declaration_plan import layout_nodes, source_plan
from declaration_source import DeclarationEvaluator
from declared_runtime import presenter
from snapshot_contract import Snapshot, snapshot_operation
from workbench import Workbench

repository = Path(__file__).resolve().parents[3]
references = Path(sys.argv[1])
for relative, filename in (("apps/electrochem/eis", "eis.json"),
                           ("apps/wearable/ecg_print", "ecg.json")):
    source = source_plan(repository / relative, "reference")
    native = json.loads((references / filename).read_text())

    def pages(plan):
        return [node for node in plan["nodes"] if node["Kind"] in ("workspace", "workspacePage")]

    assert pages(source) == pages(native), relative
    if filename == "eis.json":
        captures = {node["Id"]: node["Renderer"] for node in source["nodes"] if node["Kind"] == "plotArea"}
        assert set(captures) == {"plot", "nyquistOverview", "bodeOverview"}
        for node in native["nodes"]:
            if node["Id"] not in captures:
                continue
            closure = captures[node["Id"]]
            assert closure["kind"] == "nestedFactory" and closure["nestedSymbol"] == "render"
            assert closure["file"] == node["Renderer"]["file"]
            captured, = closure["arguments"]
            expected = "draw" if node["Id"] == "plot" else "drawOverview"
            assert captured["symbol"] == f"eis.overlayPlot.{expected}"

with TemporaryDirectory() as directory:
    root = Path(directory)
    fixture = root / "workspaceProbe.m"
    fixture.write_text(
        """function layout = workspaceProbe(mode)
panel = labkit.app.layout.statusPanel("one", Text="Synthetic content");
wide = labkit.app.layout.slider("wide", Limits=[0 1e12], Step=1e-4, Bind="state.value");
workspace = labkit.app.layout.workspace(Title="Synthetic workspace");
workspace = workspace.page("first", "First", {panel, wide});
workspace = workspace.page("second", "Second", ...
    labkit.app.layout.statusPanel("two"), Heading="Heading", Subtitle="Subtitle", Note="Note");
if mode
    workspace = workspace.initialPage("missing");
else
    workspace = workspace.initialPage("second");
end
layout = labkit.app.layout.workbench({}, Workspace=workspace);
end
"""
    )
    evaluator = DeclarationEvaluator(root)
    nodes = layout_nodes(evaluator.function(fixture, "workspaceProbe", (0,)))
    try:
        evaluator.function(fixture, "workspaceProbe", (1,))
    except TranslationError as error:
        assert "must refer to a declared page" in str(error)
    else:
        raise AssertionError("Undeclared initial page was accepted")

application = W.QApplication([])
document = {"schema": 1, "definition": {"Title": "Fixture"}, "nodes": nodes}
snapshot = snapshot_operation(Snapshot(), "text", "second", "Current context")
prepare = presenter({"lifecycle.PresentWorkbench": lambda state: snapshot if state.get("show") else Snapshot()},
                    None, {}, "Fixture")
window = Workbench(document, {}, initial_state={"show": True, "state": {"value": 0.0}}, prepare_view=prepare)
workspace = window.findChild(W.QTabWidget, "workspace")
assert [workspace.tabText(i) for i in range(workspace.count())] == ["First", "Second"]
assert workspace.currentIndex() == 1
assert window.controls["second"].text() == "Current context"
workspace.setCurrentIndex(0)
assert workspace.currentWidget().objectName() == "first"
apply = prepare(window, {"state": {"value": 0.0}})
assert window.controls["second"].text() == "Current context"
apply()
assert window.controls["second"].text() == ""
slider = window.controls["wide"]
assert 0 < slider.maximum() <= 2**31 - 1
slider.setValue(slider.maximum())
assert window.state["state"]["value"] == 1e12
slider.setValue(0)
assert window.state["state"]["value"] == 0
window.close()
print("PASS native EIS/ECG workspace plans, renderer capture provenance and Qt page context")
