"""Exercise the source-linked startup hook between initial and committed views."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ast_probe import TranslationError
from PySide6 import QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window
from matlab_subset import NumericalError
from snapshot_runtime import prepare_snapshot
from workbench import Unsupported


SOURCE = """function app = definition()
app = labkit.app.Definition(AppId="startup_fixture", ...
    Entrypoint="labkit_StartupFixture_app", AppVersion="1.0.0", ...
    Title="Startup fixture", DisplayName="Startup fixture", Family="Test", ...
    Updated="2026-12-03", CreateState=@create, OnStart=@start, ...
    PresentWorkbench=@present, ...
    Workbench=labkit.app.layout.workbench({labkit.app.layout.statusPanel("status"), ...
        labkit.app.layout.field("target", Kind="choice"), ...
        labkit.app.layout.field("frame", Kind="numeric", Value=1, Limits=[0 2])}));
end

function state = create(~, ~)
state = struct("project", struct("count", 0), "session", struct());
end

function state = start(state, context)
context.setResource("startup-marker", getenv("LABKIT_TEST_CLEANUP_DESTINATION"), @(path) clean(path));
state.project.count = state.project.count + 1;
context.inform("Startup ran", "Startup fixture");
end

function state = failingStart(state, context)
context.setResource("startup-marker", getenv("LABKIT_TEST_CLEANUP_DESTINATION"), @clean);
state.project.count = 99;
error("fixture:RejectedStartup", "Startup rejected");
end

function clean(path)
file = fopen(path, "w");
fprintf(file, "cleaned");
fclose(file);
end

function state = wrongArity(state)
state.project.count = 1;
end

function view = present(state)
view = labkit.app.view.Snapshot().text("status", string(state.project.count));
if state.project.count > 0
    view = view.choices("target", ["First","Second"]).value("target", "Second") ...
        .value("frame", 8).limits("frame", [3 12]);
end
end
"""


def compile_fixture(root):
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    return document, scope["ENTRIES"]


app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit startup ") as folder:
    root = Path(folder)
    marker = root / "cleanup.txt"
    os.environ["LABKIT_TEST_CLEANUP_DESTINATION"] = str(marker)
    owner = root / "+startup_fixture"
    owner.mkdir()
    (root / "labkit_StartupFixture_app.m").write_text("function varargout = labkit_StartupFixture_app(varargin)\n"
        "[varargout{1:nargout}] = startup_fixture.definition().launch(varargin{:});\nend\n", encoding="utf-8")
    definition = owner / "definition.m"
    definition.write_text(SOURCE, encoding="utf-8")
    document, entries = compile_fixture(root)
    original = entries["lifecycle.PresentWorkbench"]
    order = []

    def present(state):
        order.append(("present", state["project"]["count"]))
        return original(state)

    entries["lifecycle.PresentWorkbench"] = present
    for _ in range(2):
        window = declared_window(document, entries, notice=lambda *args: order.append(args))
        try:
            assert window.project["count"] == 1
            assert window.findChild(W.QPlainTextEdit, "status").toPlainText() == "1"
            assert window.controls["target"].count() == 2
            assert window.controls["target"].currentText() == "Second"
            frame = window.controls["frame"]
            assert (frame.minimum(), frame.maximum(), frame.value()) == (3, 12, 8)
            operations = [{"target": "frame", "kind": "limits", "value": [4, 10]},
                          {"target": "frame", "kind": "value", "value": 11}]
            try:
                prepare_snapshot(window, operations, {})
            except Unsupported as error:
                assert "out of range" in str(error)
            else:
                raise AssertionError("Accepted a value outside the proposed limits")
            assert (frame.minimum(), frame.maximum(), frame.value()) == (3, 12, 8)
            window.request_close()
            prompt = window.close_prompt
            assert not prompt.isHidden() and not window.isVisible() and not marker.exists()
            assert prompt.size().width() == 430 and prompt.size().height() == 156
            buttons = {button.text(): button for button in prompt.findChildren(W.QPushButton)}
            buttons["Cancel"].click()
            assert window.close_prompt is None and not marker.exists() and window.project["count"] == 1
            window.request_close()
            close = next(button for button in window.close_prompt.findChildren(W.QPushButton)
                         if button.text() == "Close app")
            close.click()
            assert marker.read_text() == "cleaned"
        finally:
            window.close()
        assert marker.read_text() == "cleaned"
        marker.unlink()
    assert order == [("present", 0), ("inform", "Startup ran", "Startup fixture"), ("present", 1)] * 2

    definition.write_text(SOURCE.replace("OnStart=@start", "OnStart=@failingStart"), encoding="utf-8")
    document, entries = compile_fixture(root)
    failure_views = []
    original = entries["lifecycle.PresentWorkbench"]

    def before_failure(state):
        failure_views.append(state["project"]["count"])
        return original(state)

    entries["lifecycle.PresentWorkbench"] = before_failure
    try:
        declared_window(document, entries)
    except NumericalError as error:
        assert error.identifier == "fixture:RejectedStartup"
        assert marker.read_text() == "cleaned"
    else:
        raise AssertionError("Rejected startup returned a window")
    assert failure_views == [0]

    definition.write_text(SOURCE.replace("OnStart=@start", "OnStart=@wrongArity"), encoding="utf-8")
    try:
        compile_fixture(root)
    except TranslationError as error:
        assert "OnStart requires state and context inputs" in str(error)
    else:
        raise AssertionError("Invalid startup callback arity linked")

    definition.write_text(SOURCE.replace("OnStart=@start", "OnStart=@post") + """
function state = post(state, context)
context.setResource("posted-value", 7, []);
context.postEvent("stream.refresh", @obsolete);
context.postEvent("stream.refresh", @latest);
context.postEvent("dashboard.refresh", @dashboard);
context.postEvent("failure.refresh", @reject);
context.inform("still starting", "Posted event fixture");
state.project.count = 5;
end

function state = obsolete(state, ~)
error("fixture:MustCoalesce", "The removed update must never execute");
end

function state = latest(state, context)
state.project.count = context.getResource("posted-value");
end

function state = dashboard(state, ~)
state.project.count = 3*state.project.count;
end

function state = reject(state, ~)
state.project.count = 99;
error("fixture:RejectedEvent", "Do not publish this update");
end
""", encoding="utf-8")
    document, entries = compile_fixture(root)
    original = entries["lifecycle.PresentWorkbench"]
    updates = []

    def record_posted_view(state):
        updates.append(state["project"]["count"])
        return original(state)

    entries["lifecycle.PresentWorkbench"] = record_posted_view
    with patch("workbench.logging.getLogger") as logger:
        window = declared_window(document, entries, notice=lambda *_: app.processEvents())
        assert window.project["count"] == 5 and updates == [0, 5]
        app.processEvents()
        assert window.project["count"] == 21 and updates == [0, 5, 7, 21], updates
        logger.return_value.exception.assert_called_once_with(
            "Posted application event failed: %s", "failure.refresh")
        window.close()

    updates.clear()
    window = declared_window(document, entries, notice=lambda *_: app.processEvents())
    window.close()
    app.processEvents()
    assert window.project["count"] == 5 and updates == [0, 5]
    window.deleteLater()
    print("PASS posted event deferral, coalescing, failure isolation and close cancellation")

print("PASS compiled OnStart order, fresh sessions, failed startup, resource cleanup and callback arity")
