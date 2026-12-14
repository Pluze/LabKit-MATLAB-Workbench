"""Exercise point slot gestures from a source declaration through Qt transactions."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtTest, QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window

SOURCE = """function app = definition()
slots = labkit.app.interaction.pointSlots("slots", @changed, ...
    OnSelectionChanged=@selected, OnBackgroundPressed=@background);
plotArea = labkit.app.layout.plotArea("preview", @draw, Interactions={slots});
mark = labkit.app.layout.button("new", "New slot", @newSlot);
app = labkit.app.Definition(AppId="slot_fixture", ...
    Entrypoint="labkit_SlotFixture_app", AppVersion="1.0.0", ...
    Title="Slots", DisplayName="Slots", Family="Test", Updated="2026-12-03", ...
    CreateState=@initial, PresentWorkbench=@present, ...
    Workbench=labkit.app.layout.workbench({mark}, Workspace=labkit.app.layout.workspace(plotArea)));
end

function state = initial(~, ~)
state = struct("project", struct(), ...
    "session", struct("points", [4 4; 8 7; 12 9], "selected", [], "background", []));
end

function view = present(state)
bounds = [state.session.points-1, ones(3,2)*2];
slots = struct("points", state.session.points, "selectedIndex", 3, ...
    "selectedIndices", state.session.selected, "hitBounds", bounds, ...
    "hitEllipse", [true; false; false]);
view = labkit.app.view.Snapshot().renderPlot("preview", struct()) ...
    .pointSlots("slots", slots, ImageSize=[20 20]);
end

function draw(axesById, ~)
ax = axesById.main;
plot(ax, [1 20], [1 20]);
xlim(ax, [1 20]);
ylim(ax, [1 20]);
ax.YDir = "reverse";
end

function state = changed(state, points, ~)
state.session.points = points;
end

function state = selected(state, indices, ~)
state.session.selected = indices;
end

function state = background(state, point, ~)
state.session.background = point;
end

function state = newSlot(state, ~)
state.session.points(3, :) = [NaN NaN];
end
"""

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit Point Slots ") as folder:
    root = Path(folder)
    package = root / "+slot_fixture"
    package.mkdir()
    (root / "labkit_SlotFixture_app.m").write_text("function varargout = labkit_SlotFixture_app(varargin)\n"
        "[varargout{1:nargout}] = slot_fixture.definition().launch(varargin{:});\nend\n", encoding="utf-8")
    (package / "definition.m").write_text(SOURCE, encoding="utf-8")
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    window = declared_window(document, scope["ENTRIES"])
    try:
        editor = window.interactions["slots"]
        axis = editor.axis
        axis.resize(620, 430)

        def pixel(x, y):
            return editor.map_point(editor.area(), (x, y), to_screen=True).toPoint()

        def drag(start, end):
            button = C.Qt.MouseButton.LeftButton
            QtTest.QTest.mousePress(axis, button, pos=pixel(*start))
            QtTest.QTest.mouseMove(axis, pixel(*end))
            QtTest.QTest.mouseRelease(axis, button, pos=pixel(*end))
            assert not window.status.text(), window.status.text()
            return window.state["session"]

        # A marquee includes the first two points and keeps source order.
        state = drag((2.5, 2.5), (8.5, 7.5))
        np.testing.assert_array_equal(state["selected"], [1, 2])
        state = drag((4, 4), (7, 6))
        np.testing.assert_allclose(state["points"], [[7, 6], [11, 9], [12, 9]], atol=.1)
        state = drag((15, 13), (15, 13))
        np.testing.assert_allclose(state["background"], [15, 13], atol=.1)
        window.findChild(W.QPushButton, "new").click()
        state = drag((16, 15), (16, 15))
        np.testing.assert_allclose(state["points"][2], [16, 15], atol=.1)
        assert not window.isVisible()
    finally:
        window.close()
print("PASS source-declared point slot marquee, group drag, background click and placement")
