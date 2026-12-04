"""Build and drive an independently authored force impulse App."""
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
    "session", struct("timeSeconds", [], "forceN", [], "impulseNs", []));
end
""",
    "+force_impulse/+workbench/buildLayout.m": """function layout = buildLayout()
input = labkit.app.layout.field("gain", Kind="numeric", Label="Gain", ...
    Limits=[0.1 10], Bind="project.gain");
run = labkit.app.layout.button("integrate", "Integrate", @force_impulse.analysisRun.integrate);
result = labkit.app.layout.dataTable("result", Title="Impulse (N s)");
plot = labkit.app.layout.plotArea("force", @force_impulse.analysisRun.draw);
layout = labkit.app.layout.workbench({input, run, result}, ...
    Workspace=labkit.app.layout.workspace(plot));
end
""",
    "+force_impulse/+workbench/present.m": """function view = present(applicationState)
session = applicationState.session;
view = labkit.app.view.Snapshot().tableData("result", session.impulseNs, ...
    Columns="Impulse (N s)").renderPlot("force", struct("timeSeconds", session.timeSeconds, "forceN", session.forceN));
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
import sys

from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget
from launcher import ROOT, decode_manifest, open_app
from workbench import Axis

app = QApplication([])
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
window = open_app(manifest["apps"][sys.argv[2]])
try:
    table = window.findChild(QTableWidget, "result")
    assert table.rowCount() == 0
    gain = window.controls["gain"]
    gain.setValue(3)
    gain.editingFinished.emit()
    window.findChild(QPushButton, "integrate").click()
    expected = float(sys.argv[1])
    assert window.state["project"]["gain"] == 3
    assert window.state["session"]["impulseNs"] == expected
    assert float(table.item(0, 0).text()) == expected
    axis, = window.findChildren(Axis)
    line, = axis.plot_view.spec.lines
    peak, spacing = map(float, sys.argv[3:])
    assert tuple(line.y) == (0, peak, 0)
    assert tuple(line.x) == (0, spacing, 2 * spacing)
    assert not window.isVisible()
finally:
    window.close()
"""


def write_sources(root):
    for relative, source in SOURCES.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")


def build_and_check(root, app, label, expected, *, app_id="force_impulse", peak=6, spacing=.5):
    output = root / label
    subprocess.run([sys.executable, str(TOOL / "package_labkit_app.py"), "--app-root", str(app),
                    "--output-dir", str(output)], cwd=root, check=True)
    archive, = output.glob("*.zip")
    with ZipFile(archive) as bundle:
        bundle.extractall(output)
    manifest = check_extracted(output, expected, app_id=app_id, peak=peak, spacing=spacing)
    assert str(app) not in json.dumps(manifest)
    return manifest


def check_extracted(output, expected, *, app_id="force_impulse", peak=6, spacing=.5):
    extracted, = (path for path in output.iterdir() if path.is_dir())
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert set(manifest["apps"]) == {app_id}
    assert manifest["apps"][app_id]["dependencyGroups"] == ["mat"]
    subprocess.run([sys.executable, "-c", PROBE, str(expected), app_id, str(peak), str(spacing)], cwd=extracted,
                   env={**os.environ, "PYTHONPATH": "", "QT_QPA_PLATFORM": "offscreen"}, check=True)
    return manifest


if len(sys.argv) > 1:
    write_sources(Path(sys.argv[1]))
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
        assert changed == {"compiled_force_impulse.py"}
        assert baseline["payloadSha256"].keys() == revised["payloadSha256"].keys()
        renamed = root / "Relocated independent App"
        app.rename(renamed)
        definition = renamed / "+force_impulse/definition.m"
        definition.write_text(definition.read_text().replace(
            'AppId="force_impulse"', 'AppId="Mechanics.Force-Impulse"').replace(
            'DisplayName="Force Impulse"', 'DisplayName="Calibrated Impulse"'), encoding="utf-8")
        asset = renamed / "+force_impulse/+analysisRun/assets/force.csv"
        asset.write_text(asset.read_text().replace("0.5,2", "0.5,4"), encoding="utf-8")
        third = build_and_check(root, renamed, "renamed", 12, app_id="Mechanics.Force-Impulse", peak=12, spacing=1)
        assert third["apps"]["Mechanics.Force-Impulse"]["displayName"] == "Calibrated Impulse"
        assert third["dependencies"] == baseline["dependencies"]
        assert not app.exists()
        assert check_extracted(root / "baseline", 3) == baseline
        assert check_extracted(root / "revised", 6, spacing=1) == revised
    print("PASS external Force Impulse App, public import facade, analytic oracle, asset update and regeneration")
