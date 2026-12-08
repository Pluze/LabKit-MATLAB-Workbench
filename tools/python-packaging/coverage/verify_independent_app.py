"""Build and drive independently authored LabKit App workflows."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

TOOL = Path(__file__).resolve().parents[1]
SOURCES = {
    "labkit_ForceImpulse_app.m": """function varargout = labkit_ForceImpulse_app(varargin)
[varargout{1:nargout}] = force_impulse.definition().launch(varargin{:});
end
""",
    "+force_impulse/definition.m": """function app = definition()
app = labkit.app.Definition(AppId="force_impulse", AppVersion="1.0.0", ...
    Entrypoint="labkit_ForceImpulse_app", Title="Force Impulse", ...
    DisplayName="Force Impulse", Family="Mechanics", Updated="2026-12-03", ...
    Requirements=labkit.contract.requirements("biosignal", ">=3.1 <4"), ...
    CreateState=@initial, PresentWorkbench=@force_impulse.workbench.present, ...
    Workbench=force_impulse.workbench.buildLayout());
end

function state = initial(~, ~)
state = struct("project", struct("gain", 1), ...
    "session", struct("timeSeconds", [], "forceN", [], "impulseNs", [], "plotRequest", 0));
end
""",
    "+force_impulse/+workbench/buildLayout.m": """function layout = buildLayout()
input = labkit.app.layout.field("gain", Kind="numeric", Label="Gain", ...
    Limits=[0.1 10], Bind="project.gain");
run = labkit.app.layout.button("integrate", "Integrate", @force_impulse.analysisRun.integrate);
preview = labkit.app.layout.button("separatePlot", "Open plot", @openPlot);
result = labkit.app.layout.dataTable("result", Title="Impulse (N s)");
plot = labkit.app.layout.plotArea("force", @force_impulse.analysisRun.draw, ScrollZoomAxes="x");
layout = labkit.app.layout.workbench({input, run, preview, result}, ...
    Workspace=labkit.app.layout.workspace(plot));
end

function applicationState = openPlot(applicationState, ~)
applicationState.session.plotRequest = applicationState.session.plotRequest + 1;
end
""",
    "+force_impulse/+workbench/present.m": """function view = present(applicationState)
session = applicationState.session;
view = labkit.app.view.Snapshot().tableData("result", session.impulseNs, ...
    Columns="Impulse (N s)").renderPlot("force", ...
    struct("timeSeconds", session.timeSeconds, "forceN", session.forceN), ...
    WindowRequest=session.plotRequest);
end
""",
    "+force_impulse/+analysisRun/integrate.m": """function applicationState = integrate(applicationState, ~)
source = fullfile(fileparts(mfilename("fullpath")), "assets", "force.csv");
[recording, status] = labkit.biosignal.readRecording(source, ...
    struct("headerLine", 1, "hasHeader", true, "timeColumn", "Time", ...
    "timeUnit", "seconds", "resampleUniform", false));
if ~status.ok
    error("force_impulse:ReadFailed", "%s", status.message);
end
signal = recording.signals(1);
forceN = applicationState.project.gain .* signal.values;
applicationState.session.forceN = forceN;
[applicationState.session.impulseNs, applicationState.session.timeSeconds] = ...
    force_impulse.analysisRun.measure(forceN, signal.time);
end
""",
    "+force_impulse/+analysisRun/measure.m": """function [impulseNs, timeSeconds] = measure(forceN, sourceTimeSeconds)
timeSeconds = sourceTimeSeconds;
impulseNs = trapz(timeSeconds, forceN);
end
""",
    "+force_impulse/+analysisRun/assets/force.csv": "Time,Force\n0,0\n0.5,2\n1,0\n",
    "+force_impulse/+analysisRun/draw.m": """function draw(axesById, model)
if ~isempty(model.forceN)
    plot(axesById.main, model.timeSeconds, model.forceN);
end
end
""",
}
PROBE = """
import json
import sys

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget
from launcher import ROOT, decode_manifest, open_app
from workbench import Axis

app = QApplication([])
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
entry = manifest["apps"][sys.argv[2]]
declaration = json.loads((ROOT / entry["declaration"]).read_text(encoding="utf-8"))
window = open_app(entry)
try:
    table = window.findChild(QTableWidget, "result")
    assert table.rowCount() == 0
    gain = window.controls["gain"]
    assert gain.minimumHeight() == declaration["layoutPolicy"]["FieldHeight"]
    assert gain.value() == float(sys.argv[5])
    gain.setValue(3)
    gain.editingFinished.emit()
    window.findChild(QPushButton, "integrate").click()
    expected = float(sys.argv[1])
    assert window.state["project"]["gain"] == 3
    assert window.state["session"]["impulseNs"] == expected
    assert float(table.item(0, 0).text()) == expected
    axis, = window.findChildren(Axis)
    line, = axis.plot_view.spec.lines
    peak, spacing = map(float, sys.argv[3:5])
    if sys.argv[6] == "metrics":
        assert table.columnCount() == 2
        assert table.horizontalHeaderItem(1).text() == "Peak (N)"
        assert float(table.item(0, 1).text()) == peak
        assert window.state["session"]["peakN"] == peak
    assert tuple(line.y) == (0, peak, 0)
    assert tuple(line.x) == (0, spacing, 2 * spacing)
    # The render revision remains unchanged between empty and populated states.
    left, right, bottom, top = axis.plot_view.viewport
    assert left <= 0 and right >= 2 * spacing and bottom <= 0 and top >= peak
    center = axis.plot_view.plot_area(axis.rect(), axis.fontMetrics()).center()
    wheel = QWheelEvent(center, center, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    app.sendEvent(axis, wheel)
    zoomed = axis.plot_view.viewport
    assert wheel.isAccepted() and zoomed[:2] != (left, right) and zoomed[2:] == (bottom, top)
    window.findChild(QPushButton, "integrate").click()
    assert axis.plot_view.viewport == zoomed
    axis.restore_plot_limits()
    assert axis.plot_view.viewport == (left, right, bottom, top)
    assert axis.plot_view.spec.title == "main"
    preview = window.findChild(QPushButton, "separatePlot")
    preview.click()
    request, dialog = window.auxiliary_plots["force"]
    assert request == 1 and not dialog.isVisible()
    auxiliary_axis, = dialog.findChildren(Axis)
    assert auxiliary_axis.plot_view.spec.title == "" and auxiliary_axis.scroll_zoom == "xy"
    assert tuple(auxiliary_axis.plot_view.spec.lines[0].y) == (0, peak, 0)
    dialog.reject()
    window.findChild(QPushButton, "integrate").click()
    assert window.auxiliary_plots["force"] == (1, None)
    preview.click()
    request, reopened = window.auxiliary_plots["force"]
    assert request == 2 and reopened is not dialog and not reopened.isVisible()
    assert not window.isVisible()
finally:
    window.close()
"""


def write_sources(root):
    for relative, source in SOURCES.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")


def build_and_check(root, app, label, expected, **expected_state):
    output = root / label
    subprocess.run([sys.executable, str(TOOL / "package_labkit_app.py"), "--app-root", str(app),
                    "--output-dir", str(output)], cwd=root, check=True)
    archive, = output.glob("*.zip")
    with ZipFile(archive) as bundle:
        bundle.extractall(output)
    manifest = check_extracted(output, expected, **expected_state)
    assert str(app) not in json.dumps(manifest)
    return manifest


def check_extracted(output, expected, *, app_id="force_impulse", peak=6, spacing=.5, initial_gain=1, metrics=False):
    extracted, = (path for path in output.iterdir() if path.is_dir())
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert set(manifest["apps"]) == {app_id}
    assert manifest["apps"][app_id]["dependencyGroups"] == ["mat"]
    subprocess.run([sys.executable, "-c", PROBE, str(expected), app_id, str(peak), str(spacing),
                    str(initial_gain), "metrics" if metrics else "impulse"],
                   cwd=extracted, env={**os.environ, "PYTHONPATH": "", "QT_QPA_PLATFORM": "offscreen",
                                       "LABKIT_GUI_TEST_MODE": "hidden"}, check=True)
    return manifest


def revise_workflow(app):
    """Change the App inputs, callback, and presentation without touching the compiler."""
    package = app / "+force_impulse"
    definition = package / "definition.m"
    declaration = definition.read_text(encoding="utf-8").replace(
        'AppId="force_impulse"', 'AppId="Mechanics.Force-Impulse"').replace(
        'DisplayName="Force Impulse"', 'DisplayName="Calibrated Impulse"').replace(
        'struct("gain", 1)', 'struct("gain", 2)').replace(
        '"impulseNs", []', '"impulseNs", [], "peakN", []')
    definition.write_text(declaration, encoding="utf-8")

    analysis = package / "+analysisRun"
    asset = analysis / "assets/force.csv"
    asset.write_text(asset.read_text(encoding="utf-8").replace("0.5,2", "0.5,4"), encoding="utf-8")
    measure = analysis / "measure.m"
    measure.write_text(measure.read_text(encoding="utf-8").replace(
        "timeSeconds = sourceTimeSeconds;", "timeSeconds = 2 .* sourceTimeSeconds;"), encoding="utf-8")
    callback = analysis / "integrate.m"
    callback.write_text(callback.read_text(encoding="utf-8").replace(
        "applicationState.session.forceN = forceN;",
        "applicationState.session.forceN = forceN;\napplicationState.session.peakN = peakForce(forceN);"),
        encoding="utf-8")
    helper = analysis / "private/peakForce.m"
    helper.parent.mkdir()
    helper.write_text("function peakN = peakForce(forceN)\npeakN = max(forceN);\nend\n", encoding="utf-8")
    present = package / "+workbench/present.m"
    present.write_text(present.read_text(encoding="utf-8").replace(
        'session.impulseNs, ...\n    Columns="Impulse (N s)"',
        '[session.impulseNs session.peakN], ...\n    Columns=["Impulse (N s)", "Peak (N)"]'), encoding="utf-8")
    return helper.relative_to(app).as_posix()


def write_checklist(app, *, interactive):
    package = app / "+alignment_checklist"
    package.mkdir(parents=True, exist_ok=True)
    (app / "labkit_AlignmentChecklist_app.m").write_text(
        "function varargout = labkit_AlignmentChecklist_app(varargin)\n"
        "[varargout{1:nargout}] = alignment_checklist.definition().launch(varargin{:});\nend\n",
        encoding="utf-8")
    definition = package / "definition.m"
    source = """function app = definition()
status = labkit.app.layout.statusPanel("alignment", Title="Reference", Text="Check the reference marker.");
workbench = labkit.app.layout.workbench({status});
app = labkit.app.Definition(Entrypoint="labkit_AlignmentChecklist_app", ...
    AppId="alignment_checklist", Title="Alignment Checklist", Family="Calibration", ...
    AppVersion="1.0.0", Updated="2026-12-04", Workbench=workbench);
end
"""
    if interactive:
        source = source.replace("{status}", '''{status, ...
    labkit.app.layout.button("confirm", "Confirm reference", @confirm)}''')
        source += """
function state = confirm(state, ~)
if isfield(state, "confirmations")
    state.confirmations = state.confirmations + 1;
else
    state.confirmations = 1;
end
end
"""
    definition.write_text(source, encoding="utf-8")


def verify_checklist(root):
    app = root / "External alignment checklist"
    for mode in ("static", "interactive"):
        write_checklist(app, interactive=mode == "interactive")
        output = root / ("checklist-" + mode)
        subprocess.run([sys.executable, str(TOOL / "package_labkit_app.py"), "--app-root", str(app),
                        "--output-dir", str(output)], cwd=root, check=True)
        archive, = output.glob("*.zip")
        with ZipFile(archive) as bundle:
            bundle.extractall(output)
        extracted, = (path for path in output.iterdir() if path.is_dir())
        probe = """
import sys
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QPushButton
from launcher import ROOT, decode_manifest, open_app

qt = QApplication([])
entry = decode_manifest((ROOT / "manifest.json").read_bytes())["apps"]["alignment_checklist"]
assert entry["displayName"] == "Alignment Checklist"
assert entry["functions"] == (1 if sys.argv[1] == "interactive" else 0)
for _ in range(2):
    window = open_app(entry)
    try:
        assert window.state == {} and not window.isVisible()
        status = window.findChild(QPlainTextEdit, "alignment")
        assert status.isReadOnly() and status.toPlainText() == "Check the reference marker."
        assert window.findChild(QLabel, "alignment.heading").text() == "Reference"
        status.selectAll()
        assert status.textCursor().hasSelection()
        sample = chr(0x1f600) * 10
        status.setPlainText(sample)
        assert status.heightForWidth(120) + status.vertical_inset() == 74
        status.selectAll()
        assert status.textCursor().selectedText() == sample
        if sys.argv[1] == "interactive":
            button = window.findChild(QPushButton, "confirm")
            button.click()
            button.click()
            assert window.state == {"confirmations": 2} and not window.status.text()
    finally:
        assert window.close()
        qt.processEvents()
"""
        subprocess.run([sys.executable, "-c", probe, mode], cwd=extracted, check=True,
                       env={**os.environ, "PYTHONPATH": "", "QT_QPA_PLATFORM": "offscreen"})


if len(sys.argv) > 1:
    destination = Path(sys.argv[1])
    options = sys.argv[2:]
    if options in (["--checklist-static"], ["--checklist-interactive"]):
        write_checklist(destination, interactive=options == ["--checklist-interactive"])
    elif options in ([], ["--revised"]):
        write_sources(destination)
        if options:
            revise_workflow(destination)
    else:
        raise SystemExit("Expected --revised, --checklist-static, or --checklist-interactive after the source destination")
else:
    with TemporaryDirectory(prefix="LabKit external impulse ") as directory:
        root = Path(directory)
        app = root / "External source"
        write_sources(app)
        baseline = build_and_check(root, app, "baseline", 3)
        source = app / "+force_impulse/+analysisRun/measure.m"
        source.write_text(source.read_text().replace(
            "timeSeconds = sourceTimeSeconds;", "timeSeconds = 2 .* sourceTimeSeconds;"), encoding="utf-8")
        revised = build_and_check(root, app, "revised", 6, spacing=1)
        assert baseline["dependencies"] == revised["dependencies"]
        before = baseline["apps"]["force_impulse"]["sourceSha256"]
        after = revised["apps"]["force_impulse"]["sourceSha256"]
        source_key = source.relative_to(app).as_posix()
        assert before.keys() == after.keys()
        assert {name for name in after if after[name] != before[name]} == {source_key}
        assert after[source_key] == sha256(source.read_bytes()).hexdigest()
        changed = {name for name, digest in revised["payloadSha256"].items()
                   if baseline["payloadSha256"].get(name) != digest}
        assert changed == {"app/apps/force_impulse/compiled.py"}
        assert baseline["payloadSha256"].keys() == revised["payloadSha256"].keys()
        renamed = root / "Relocated independent App"
        app.rename(renamed)
        helper_key = revise_workflow(renamed)
        third = build_and_check(root, renamed, "renamed", 12, app_id="Mechanics.Force-Impulse",
                                peak=12, spacing=1, initial_gain=2, metrics=True)
        rebuilt = third["apps"]["Mechanics.Force-Impulse"]
        renamed_sources = rebuilt["sourceSha256"]
        assert set(renamed_sources) - set(after) == {helper_key}
        assert set(after) <= set(renamed_sources)
        assert {name for name in after if after[name] != renamed_sources[name]} == {
            "+force_impulse/definition.m",
            "+force_impulse/+analysisRun/integrate.m",
            "+force_impulse/+workbench/present.m",
        }
        assert rebuilt["displayName"] == "Calibrated Impulse"
        assert third["dependencies"] == baseline["dependencies"]
        assert not app.exists()
        assert check_extracted(root / "baseline", 3) == baseline
        assert check_extracted(root / "revised", 6, spacing=1) == revised
        verify_checklist(root)
    print("PASS independent alignment checklist with default state and App-owned fields")
    print("PASS external Force Impulse App, public import facade, analytic oracle, asset update and regeneration")
