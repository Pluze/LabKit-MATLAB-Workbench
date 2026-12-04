"""Run a source-derived renderer factory through the hidden Qt plot adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from declaration_plan import _constructor, layout_nodes
from declaration_source import DeclarationEvaluator
from declared_runtime import declared_window
from link_matlab import link_declaration
from matlab_source import resolve_source
from matlab_subset import NumericalError
from snapshot_contract import Snapshot, snapshot_operation
from plot_runtime import renderer_for_callback
from workbench import Axis


with TemporaryDirectory() as directory:
    root = Path(directory).resolve()
    (root / "decorate.m").write_text("""function renderer = decorate(draw)
count = 0;
renderer = @render;
    function render(axesById, model)
        count = count + 1;
        draw(axesById, model + count);
    end
end
""")
    (root / "drawData.m").write_text("""function drawData(axesById, value)
plot(axesById.main, [0.0, 1.0], [0.0, value]);
xlabel(axesById.main, ["Time"; "Seconds"]);
ylabel(axesById.main, {"Force", "Newtons"});
end
""")
    declaration = root / "renderer.m"
    declaration.write_text("""function result = renderer()
result = decorate(@drawData);
end
""")
    factory = DeclarationEvaluator(root).function(declaration, "renderer", ())
    code, closure = link_declaration([{**factory, "owner": "renderer.plot"}], root, [root])
    assert set(closure) == {("decorate", "decorate"), ("drawData", "drawData")}
    scope = {}
    exec(code, scope)

app = QApplication([])
entries = scope["ENTRIES"]
assert set(entries) == {"renderer.plot"}
node = {"AxisIds": ["main"], "Configuration": {}}
first = renderer_for_callback(entries["renderer.plot"], node)
second = renderer_for_callback(entries["renderer.plot"], node)
parent = QWidget()
axis = Axis("")
axis.setObjectName("main")
axis.setParent(parent)
for renderer, expected in ((first, 11), (first, 12), (second, 11), (first, 13)):
    renderer(parent, 10, expected)()
    assert axis.plot_view.spec.lines[0].y == (0, expected)
    assert axis.plot_view.spec.x_label == "Time\nSeconds"
    assert axis.plot_view.spec.y_label == "Force\nNewtons"
parent.close()
print("PASS compiled renderer factory, captured handle and independent Qt renderer instances")

repository = Path(__file__).resolve().parents[3]
consumers = (
    ("apps/image_measurement/image_match", "image_match.imagePreview.changeMode", ["Matched", "Original", "Before | After"]),
    ("apps/neurophysiology/nerve_response_analysis", "nerve_response_analysis.analysisRun.changePreviewMode", ["Counts", "Issues"]),
)
for path, handler, modes in consumers:
    app_root = repository / path
    source = resolve_source(handler, [app_root]).relative_to(app_root)
    role = "event.preview.valueChanged"
    reference = {"kind": "simple", "symbol": handler, "file": str(source), "owner": role}
    code, _ = link_declaration([reference], app_root, [app_root])
    namespace = {}
    exec(code, namespace)
    update = namespace["ENTRIES"][role]
    plot = _constructor("plotArea", ["preview", {"symbol": "renderer.preview"}],
                        {"ViewModes": [*modes, "Rejected"], "OnValueChanged": {"symbol": "event.preview.valueChanged"}})
    document = {"schema": 1, "definition": {"Title": "View modes"},
                "nodes": layout_nodes(_constructor("workbench", [[]],
                                                   {"Workspace": _constructor("workspace", [plot])}))}

    def change(state, value, context):
        if value == "Rejected":
            raise NumericalError("Synthetic rejection")
        return update(state, value, context)

    def present(state):
        mode = state["session"]["view"]["previewMode"]
        snapshot = snapshot_operation(Snapshot(), "value", "preview", mode)
        return snapshot_operation(snapshot, "text", "preview", f"Preview: {mode}")

    window = declared_window(document, {
        "lifecycle.CreateState": lambda *_: {"project": {}, "session": {"view": {"previewMode": modes[0]}}},
        "lifecycle.PresentWorkbench": present,
        "event.preview.valueChanged": change,
        "renderer.preview": lambda *_: None,
    })
    try:
        commits = QSignalSpy(window.committed)
        selector = window.controls["preview"]
        title = window.findChild(QLabel, "preview_title")
        assert title.text() == f"Preview: {modes[0]}"
        assert selector.currentText() == modes[0]
        selector.setCurrentText(modes[1])
        selector.textActivated.emit(modes[1])
        assert window.state["session"]["view"]["previewMode"] == modes[1]
        assert selector.currentText() == modes[1] and commits.count() == 1
        selector.setCurrentText("Rejected")
        selector.textActivated.emit("Rejected")
        assert selector.currentText() == modes[1] and commits.count() == 1
        assert title.text() == f"Preview: {modes[1]}"
        assert window.status.text() == "Synthetic rejection"
    finally:
        window.close()
print("PASS compiled plot mode callbacks from Image Match and Nerve Response Analysis with Qt rollback")
