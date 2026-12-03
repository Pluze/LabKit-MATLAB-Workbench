"""Exercise a source-declared rectangle through Qt gestures and Snapshot."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtTest, QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window
from workbench import Axis


SOURCE = """function app = definition()
region = labkit.app.interaction.rectangle("region", @moved, ...
    Axis="preview", OnBackgroundPressed=@clicked);
plot = labkit.app.layout.plotArea("plot", @draw, AxisIds="preview", ...
    Interactions={region});
app = labkit.app.Definition(AppId="rectangle_fixture", ...
    Entrypoint="labkit_RectangleFixture_app", AppVersion="1.0.0", ...
    Title="Rectangle fixture", DisplayName="Rectangle fixture", Family="Test", ...
    Updated="2026-12-03", CreateState=@initial, PresentWorkbench=@present, ...
    Workbench=labkit.app.layout.workbench({}, Workspace=labkit.app.layout.workspace(plot)));
end

function state = initial(~, ~)
state = struct("project", struct(), ...
    "session", struct("position", [4 4 6 5], "click", []));
end

function view = present(state)
view = labkit.app.view.Snapshot().renderPlot("plot", state.session) ...
    .rectangle("region", state.session.position, ImageSize=[20 20]);
end

function draw(axesById, model)
ax = axesById.preview;
plot(ax, [1 20], [1 20]);
xlim(ax, [1 20]);
ylim(ax, [1 20]);
ax.YDir = "reverse";
end

function state = moved(state, position, ~)
state.session.position = position;
end

function state = clicked(state, point, ~)
state.session.click = point;
end
"""

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit rectangle ") as folder:
    root = Path(folder)
    owner = root / "+rectangle_fixture"
    owner.mkdir()
    (root / "labkit_RectangleFixture_app.m").touch()
    (owner / "definition.m").write_text(SOURCE, encoding="utf-8")
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    window = declared_window(document, scope["ENTRIES"])
    try:
        axis = window.findChild(Axis, "preview")
        axis.resize(620, 430)
        editor = window.rectangles["region"]
        area = editor.area()

        def pixel(x, y):
            return editor.map_point(area, (x, y), to_screen=True).toPoint()

        button = C.Qt.MouseButton.LeftButton
        QtTest.QTest.mousePress(axis, button, pos=pixel(6, 6))
        QtTest.QTest.mouseMove(axis, pixel(8, 9))
        QtTest.QTest.mouseRelease(axis, button, pos=pixel(8, 9))
        np.testing.assert_allclose(window.state["session"]["position"], [6, 7, 6, 5], atol=.1)
        assert window.state["session"]["click"].size == 0

        x, y, width, height = window.state["session"]["position"]
        QtTest.QTest.mousePress(axis, button, pos=pixel(x + width, y + height))
        QtTest.QTest.mouseRelease(axis, button, pos=pixel(15, 16))
        np.testing.assert_allclose(window.state["session"]["position"], [6, 7, 9, 9], atol=.1)
        QtTest.QTest.mouseClick(axis, button, pos=pixel(2, 3))
        np.testing.assert_allclose(window.state["session"]["click"], [2, 3], atol=.1)
        assert not window.status.text(), window.status.text()
    finally:
        window.close()
print("PASS compiled rectangle drag, resize, background click and reversed plot axes")
