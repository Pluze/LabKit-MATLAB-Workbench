"""Drive source-linked Mark-10 replay callbacks in a hidden Qt workbench."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6 import QtCore as C, QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window
from link_matlab import link, runtime_requirements
from matlab_subset import Choice
from snapshot_contract import Snapshot, snapshot_operation
from matlab_values import Text

app = W.QApplication([])
source = Path(__file__).resolve().parents[3] / "apps/force_gauges/mark10_monitor"
owner = source / "+mark10_monitor"
entries = {"create": (owner / "definition.m", "createInitialState")}
entries.update({name: (owner / "+playback" / f"{name}.m", name) for name in ("open", "play", "pause")})
targets = set()
code, _ = link(entries, [source], declared_sources=entries,
               context_roles={"create": 0, "open": 1, "play": 1, "pause": 1},
               target_references=targets)
assert "timer_runtime.py" in runtime_requirements(targets)[0]
scope = {}
exec(code, scope)
replay = scope["ENTRIES"]


def pump(milliseconds):
    loop = C.QEventLoop()
    C.QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def wait_for(predicate):
    deadline = monotonic() + 3
    while not predicate() and monotonic() < deadline:
        pump(5)
    assert predicate(), "Replay did not reach the expected state"


with TemporaryDirectory(prefix="LabKit Qt replay ") as directory:
    root = Path(directory)
    (root / "labkit_ReplayFixture_app.m").write_text("function varargout = labkit_ReplayFixture_app(varargin)\n"
        "[varargout{1:nargout}] = replay_fixture.definition().launch(varargin{:});\nend\n", encoding="utf-8")
    owner = root / "+replay_fixture"
    owner.mkdir()
    (owner / "definition.m").write_text("""function app = definition()
app = labkit.app.Definition(AppId="replay_fixture", Entrypoint="labkit_ReplayFixture_app", ...
    AppVersion="1.0.0", Title="Replay fixture", DisplayName="Replay fixture", Family="Test", ...
    Updated="2026-12-04", CreateState=@create, Workbench=labkit.app.layout.workbench({ ...
    labkit.app.layout.button("openReplay","Open",@action), ...
    labkit.app.layout.button("playReplay","Play",@action), ...
    labkit.app.layout.button("pauseReplay","Pause",@action), ...
    labkit.app.layout.statusPanel("replayStatus")}));
end
function state = create(~, ~)
state = struct("project", struct(), "session", struct());
end
function state = action(state, ~)
end
""", encoding="utf-8")
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    callbacks = scope["ENTRIES"]
    callbacks["lifecycle.CreateState"] = replay["create"]
    callbacks["lifecycle.PresentWorkbench"] = lambda state: snapshot_operation(
        Snapshot(), "text", "replayStatus", state["session"]["playback"]["status"])
    for name in ("open", "play", "pause"):
        callbacks[f"event.{name}Replay.pressed"] = replay[name]
    recording = root / "synthetic.csv"
    recording.write_text("Time_s,Force_N,Travel_mm\n0,1,4\n1,2,3\n2,3,2\n3,4,1\n", encoding="utf-8")
    window = declared_window(document, callbacks, dialog=lambda *_: Choice(Text(str(recording))))
    playback = lambda: window.state["session"]["playback"]
    try:
        window.findChild(W.QPushButton, "openReplay").click()
        assert playback()["loaded"] and playback()["cursor"] == 4, window.status.text()
        window.findChild(W.QPushButton, "playReplay").click()
        assert playback()["playing"] and playback()["cursor"] == 0, window.status.text()
        wait_for(lambda: playback()["cursor"] > 0)
        window.findChild(W.QPushButton, "pauseReplay").click()
        paused = playback()["cursor"]
        assert 0 < paused < 4 and not playback()["playing"], window.status.text()
        pump(250)
        assert playback()["cursor"] == paused
        window.findChild(W.QPushButton, "pauseReplay").click()
        wait_for(lambda: playback()["cursor"] == 4)
        assert not playback()["playing"]
        assert window.findChild(W.QPlainTextEdit, "replayStatus").toPlainText() == "Replay complete: 4 samples."
        window.findChild(W.QPushButton, "playReplay").click()
        assert playback()["cursor"] == 0
    finally:
        window.close()
    pump(250)
    assert playback()["cursor"] == 0

print("PASS source-linked Mark-10 open, playback, pause, resume, completion and close")
