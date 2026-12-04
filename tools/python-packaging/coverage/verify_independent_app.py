"""Build and drive an independently authored force impulse App."""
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
% The synthetic force trace models a 2 N peak between equally spaced samples.
forceN = applicationState.project.gain .* [0 2 0];
applicationState.session.forceN = forceN;
[applicationState.session.impulseNs, applicationState.session.timeSeconds] = ...
    force_impulse.analysisRun.measure(forceN);
end
""",
    "+force_impulse/+analysisRun/measure.m": """function [impulseNs, timeSeconds] = measure(forceN)
% Samples are spaced at half-second intervals.
timeSeconds = [0 0.5 1];
impulseNs = trapz(timeSeconds, forceN);
end
""",
    "+force_impulse/+analysisRun/draw.m": """function draw(axesById, model)
if ~isempty(model.forceN)
    plot(axesById.main, model.timeSeconds, model.forceN);
end
end
""",
}
PROBE = """
import json
from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget
from compiled_force_impulse import ENTRIES
from declared_runtime import declared_window
from workbench import Axis

app = QApplication([])
window = declared_window(json.loads(Path("force_impulse.json").read_text()), ENTRIES)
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
    assert tuple(line.y) == (0, 6, 0)
    assert tuple(line.x) == (0, expected / 6, expected / 3)
    assert not window.isVisible()
finally:
    window.close()
"""


def write_sources(root):
    for relative, source in SOURCES.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")


def build_and_check(root, app, label, expected):
    output = root / label
    subprocess.run([sys.executable, str(TOOL / "package_probe.py"), "--app-root", str(app),
                    "--output-dir", str(output)], cwd=root, check=True)
    archive, = output.glob("*.zip")
    with ZipFile(archive) as bundle:
        bundle.extractall(output)
    extracted = output / "LabKit Python FORCE-IMPULSE"
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert set(manifest["apps"]) == {"force_impulse"}
    assert str(app) not in json.dumps(manifest)
    subprocess.run([sys.executable, "-c", PROBE, str(expected)], cwd=extracted,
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
            "half-second", "one-second").replace("[0 0.5 1]", "[0 1 2]"), encoding="utf-8")
        revised = build_and_check(root, app, "revised", 6)
        assert baseline["dependencies"] == revised["dependencies"]
        changed = {name for name, digest in revised["payloadSha256"].items()
                   if baseline["payloadSha256"].get(name) != digest}
        assert changed == {"compiled_force_impulse.py"}
        assert baseline["payloadSha256"].keys() == revised["payloadSha256"].keys()
    print("PASS external Force Impulse App, Qt event, analytic oracle and source-only regeneration")
