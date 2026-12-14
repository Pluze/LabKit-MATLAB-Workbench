"""Verify transient region events, their thermal readings, and the scale raster."""
import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window
from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_image

SOURCE = """function app = definition()
region = labkit.app.interaction.regionSelection("region", @selected, ...
    OnBackgroundPressed=@point, Style=struct("pointThreshold", 2));
area = labkit.app.layout.plotArea("preview", @draw, Interactions={region});
app = labkit.app.Definition(AppId="region_fixture", Entrypoint="labkit_RegionFixture_app", ...
    AppVersion="1.0.0", Title="Regions", DisplayName="Regions", Family="Test", ...
    Updated="2026-12-03", CreateState=@initial, PresentWorkbench=@present, ...
    Workbench=labkit.app.layout.workbench({}, Workspace=labkit.app.layout.workspace(area)));
end

function state = initial(~, ~)
state = struct("project", struct(), "session", struct("point", [], "region", []));
end

function view = present(~)
view = labkit.app.view.Snapshot().renderPlot("preview", struct()) ...
    .regionSelection("region", ImageSize=[8 9], Enabled=true);
end

function draw(axesById, ~)
ax = axesById.main;
scale = repmat(linspace(0, 1, 8).', 1, 9);
image(ax, CData=repmat(scale, 1, 1, 3), XData=reshape([1 9], 2, 1), YData=reshape([1 8], 1, 2), ...
    HitTest="off", PickableParts="none");
ax.DataAspectRatioMode = "auto";
ax.PlotBoxAspectRatioMode = "auto";
ax.XLim = [.5 9.5];
ax.YLim = reshape([.5 8.5], 1, 2);
ax.YTick = [1 4 8];
ax.YTickLabel = cellstr(string(compose("%.1f", ax.YTick)));
end

function state = point(state, value, ~)
state.session.point = value;
end

function state = selected(state, value, ~)
state.session.region = value;
end
"""

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit thermal regions ") as directory:
    root = Path(directory)
    package = root / "+region_fixture"
    package.mkdir()
    (root / "labkit_RegionFixture_app.m").write_text("function varargout = labkit_RegionFixture_app(varargin)\n"
        "[varargout{1:nargout}] = region_fixture.definition().launch(varargin{:});\nend\n", encoding="utf-8")
    (package / "definition.m").write_text(SOURCE, encoding="utf-8")
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    window = declared_window(document, scope["ENTRIES"])
    try:
        editor = window.interactions["region"]
        axis = editor.axis
        axis.resize(540, 400)
        assert axis.plot_view.spec.raster_domain == (.5, 9.5, .5, 8.5)
        assert axis.plot_view.spec.y_tick_labels == ("1.0", "4.0", "8.0")

        def pointer(event, point, buttons):
            screen = editor.map_point(editor.area(), point, to_screen=True)
            left = C.Qt.MouseButton.LeftButton
            button = C.Qt.MouseButton.NoButton if event == C.QEvent.Type.MouseMove else left
            app.sendEvent(axis, G.QMouseEvent(event, screen, screen, button, buttons,
                                             C.Qt.KeyboardModifier.NoModifier))

        left = C.Qt.MouseButton.LeftButton
        no_buttons = C.Qt.MouseButton.NoButton
        pointer(C.QEvent.Type.MouseButtonPress, (2, 3), left)
        pointer(C.QEvent.Type.MouseButtonRelease, (2, 3), no_buttons)
        point = window.state["session"]["point"]
        np.testing.assert_allclose(point, [2, 3], atol=1e-12, rtol=0)
        assert window.state["session"]["region"].size == 0

        pointer(C.QEvent.Type.MouseButtonPress, (5, 4), left)
        pointer(C.QEvent.Type.MouseMove, (.25, .25), left)
        assert editor.preview is not None
        pointer(C.QEvent.Type.MouseButtonRelease, (.25, .25), no_buttons)
        region = window.state["session"]["region"]
        np.testing.assert_allclose(region, [1, 1, 4, 3], atol=1e-12, rtol=0)
        assert editor.preview is None and not window.status.text()
        assert not window.isVisible()
    finally:
        window.close()

root = Path(__file__).resolve().parents[3] / "apps" / "image_measurement" / "flir_thermal"
entries = ["flir_thermal.analysisRun.pointTemperatureReading",
           "flir_thermal.analysisRun.roiTemperatureMeanReading",
           "flir_thermal.thermalPreview.presentationData.drawTemperatureReadings"]
code, _ = link(entries, [root])
scope = {}
exec(code, scope)
point_reading, region_reading, draw_readings = (scope["ENTRIES"][entry] for entry in entries)
values = np.arange(1, 73, dtype=float).reshape(8, 9)
values[0, 0] = np.nan
manual = point_reading(values, point)
hot, cold, average = region_reading(values, region[:2], region[:2] + region[2:])
assert manual["temperatureC"] == 20
assert hot["temperatureC"] == 32 and cold["temperatureC"] == 2
assert average["pixelCount"] == 19
np.testing.assert_allclose(average["temperatureC"], np.nanmean(values[:4, :5]), atol=1e-12, rtol=0)

for next_plot in ("replace", "add"):
    axis = GraphicsAxis()
    image = graphics_image(axis, np.zeros((8, 9, 3)))
    axis["NextPlot"] = next_plot
    draw_readings(axis, {"hotSpot": hot, "coldSpot": cold, "manualPoint": manual,
                         "roiMean": average, "roiHotBox": {}, "roiColdBox": {},
                         "roiHotSpot": {}, "roiColdSpot": {}})
    assert axis["NextPlot"] == next_plot
    assert axis.raster_handle is image and len(axis.vectors) == 4
    assert len(axis.annotations) == 4
with TemporaryDirectory(prefix="LabKit thermal matrix ") as directory:
    root = Path(directory)
    (root / "writeMatrixProbe.m").write_text(
        "function writeMatrixProbe(values, path)\nwritematrix(values, path);\nend\n", encoding="utf-8")
    code, _ = link(["writeMatrixProbe"], [root])
    scope = {}
    exec(code, scope)
    destination = root / "thermal.csv"
    scope["ENTRIES"]["writeMatrixProbe"](values[:4, :5], str(destination))
    with destination.open(newline="") as stream:
        np.testing.assert_array_equal(np.array(list(csv.reader(stream)), dtype=float), values[:4, :5])
print("PASS declared thermal region gestures, positioned RGB scale, compiled readings and numeric CSV")

# Optional native oracle generated with testfixtures.thermal.writeRjpeg and
# jsonencode(labkit.thermal.readFile(fixture_path)).
if len(sys.argv) == 3:
    fixture, reference = map(Path, sys.argv[1:])
    code, _ = link(["labkit.thermal.readFile"], [Path(__file__).resolve().parents[3]])
    scope = {}
    exec(code, scope)
    record = scope["ENTRIES"]["labkit.thermal.readFile"](str(fixture))
    expected = json.loads(reference.read_text(encoding="utf-8"))
    np.testing.assert_array_equal(record["raw"], expected["raw"])
    np.testing.assert_allclose(record["temperatureC"], expected["temperatureC"], atol=1e-10, rtol=0)
    assert record["units"] == expected["units"] == "C"
    print("PASS compiled RJPEG raw pixels, temperature and units match MATLAB")
