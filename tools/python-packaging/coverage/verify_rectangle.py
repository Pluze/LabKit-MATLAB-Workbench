"""Exercise source-declared regions and scale references on one plot."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtTest, QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window
from link_matlab import link
from workbench import Axis


SOURCE = """function app = definition()
region = labkit.app.interaction.rectangle("region", @moved, ...
    Axis="preview", OnBackgroundPressed=@clicked);
scale = labkit.app.interaction.scaleReference("scale", @scaleChanged, Axis="preview");
range = labkit.app.interaction.interval("range", @changedRange, Axis="preview", OnScrolled=@scrolled);
anchor = labkit.app.interaction.anchorPath("anchor", @editedAnchor, Axis="preview");
pairs = labkit.app.interaction.pairedAnchors("pairs", @editedPairs, Axes=["peer", "preview"]);
selectPairs = labkit.app.layout.button("selectPairs", "Select pairs", @startPairs);
invalidPairs = labkit.app.layout.button("invalidPairs", "Reject incomplete snapshot", @invalidPairValue);
selectAnchor = labkit.app.layout.button("selectAnchor", "Select path", @startAnchor);
mode = labkit.app.layout.button("selectScale", "Select scale", @startScale);
selectRange = labkit.app.layout.button("selectRange", "Select range", @startRange);
plot = labkit.app.layout.plotArea("plot", @draw, AxisIds=["preview", "peer"], ...
    Interactions={region, scale, range, anchor, pairs});
app = labkit.app.Definition(AppId="rectangle_fixture", ...
    Entrypoint="labkit_RectangleFixture_app", AppVersion="1.0.0", ...
    Title="Rectangle fixture", DisplayName="Rectangle fixture", Family="Test", ...
    Updated="2026-12-03", CreateState=@initial, PresentWorkbench=@present, ...
    Workbench=labkit.app.layout.workbench({mode, selectRange, selectAnchor, selectPairs, invalidPairs}, Workspace=labkit.app.layout.workspace(plot)));
end

function state = initial(~, ~)
state = struct("project", struct(), ...
    "session", struct("position", [4 4 6 5], "click", [], "editing", false, "scale", zeros(0,2), ...
        "rangeMode", false, "range", [NaN NaN], "scroll", [], ...
        "anchorMode", false, "anchors", zeros(0,2), "pairMode", false));
state.session.pairs = {zeros(0,2), zeros(0,2)};
end

function view = present(state)
view = labkit.app.view.Snapshot().renderPlot("plot", state.session) ...
    .rectangle("region", state.session.position, ImageSize=[20 20], Enabled=~state.session.editing && ~state.session.rangeMode && ~state.session.anchorMode && ~state.session.pairMode) ...
    .scaleReference("scale", state.session.scale, ImageSize=[20 20], Enabled=state.session.editing) ...
    .interval("range", state.session.range, Enabled=state.session.rangeMode) ...
    .anchorPath("anchor", state.session.anchors, ImageSize=[20 20], Enabled=state.session.anchorMode);
if state.session.pairMode
    view = view.pairedAnchors("pairs", state.session.pairs, ImageSize=[20 20]);
end
end

function draw(axesById, model)
ax = axesById.preview;
plot(ax, [1 20], [1 20]);
xlim(ax, [1 20]);
ylim(ax, [1 20]);
ax.YDir = "reverse";
peer = axesById.peer;
plot(peer, [1 20], [1 20]);
xlim(peer, [1 20]);
ylim(peer, [1 20]);
peer.YDir = "reverse";
end

function state = moved(state, position, ~)
state.session.position = position;
end

function state = clicked(state, point, ~)
state.session.click = point;
end

function state = startScale(state, ~)
state.session.editing = true;
end

function state = startRange(state, ~)
state.session.editing = false;
state.session.rangeMode = true;
end

function state = startAnchor(state, ~)
state.session.rangeMode = false;
state.session.anchorMode = true;
end

function state = startPairs(state, ~)
state.session.anchorMode = false;
state.session.pairMode = ~state.session.pairMode;
end

function state = invalidPairValue(state, ~)
state.session.pairs = {zeros(0,2)};
end

function state = editedPairs(state, points, ~)
state.session.pairs = points;
end

function state = editedAnchor(state, points, ~)
state.session.anchors = points;
end

function state = changedRange(state, range, ~)
state.session.range = range;
end

function state = scrolled(state,event,~)
arguments
    state (1,1) struct
    event (1,1) labkit.app.event.IntervalScroll
    ~
end
state.session.scroll = [event.Anchor event.Count];
end

function state = scaleChanged(state, points, ~)
state.session.scale = points;
end
"""

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit rectangle ") as folder:
    root = Path(folder)
    (root / "anchorProbe.m").write_text(
        """function [open, owner, loop, closedOwner] = anchorProbe(points, imageSize)
[open, owner] = labkit.app.interaction.interpolateAnchorPath(points, imageSize);
[loop, closedOwner] = labkit.app.interaction.interpolateAnchorPath( ...
    points, imageSize, Style="Straight lines", Closed=true);
end
""", encoding="utf-8",
    )
    anchor_code, _ = link(["anchorProbe"], [root])
    anchor_scope = {}
    exec(anchor_code, anchor_scope)
    points = np.array([[4, 7], [25, 30], [50, 8]])
    curve, owners, loop, closed_owners = anchor_scope["ENTRIES"]["anchorProbe"](points, [40, 60])
    np.testing.assert_array_equal(curve[[0, 120, 240]], points)
    np.testing.assert_array_equal(owners.ravel(), np.repeat([1, 2], 120))
    np.testing.assert_array_equal(loop, points[[0, 1, 2, 0]])
    np.testing.assert_array_equal(closed_owners.ravel(), [1, 2, 3])
    owner = root / "+rectangle_fixture"
    owner.mkdir()
    (root / "labkit_RectangleFixture_app.m").write_text("function varargout = labkit_RectangleFixture_app(varargin)\n"
        "[varargout{1:nargout}] = rectangle_fixture.definition().launch(varargin{:});\nend\n", encoding="utf-8")
    (owner / "definition.m").write_text(SOURCE, encoding="utf-8")
    _, document, code, _ = compile_declared(source_plan(root, "fixture"), root)
    scope = {}
    exec(code, scope)
    window = declared_window(document, scope["ENTRIES"])
    try:
        axis = window.findChild(Axis, "preview")
        axis.resize(620, 430)
        editor = window.interactions["region"]
        assert not axis.plot_view.instruction

        def pixel(x, y):
            area = axis.plot_view.plot_area(axis.rect(), axis.fontMetrics())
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
        window.findChild(W.QPushButton, "selectScale").click()
        assert editor.model is None
        scale = window.interactions["scale"]
        assert axis.active_editor() is scale
        assert axis.plot_view.instruction == "Double-click two reference endpoints; drag either endpoint to refine."
        QtTest.QTest.mouseDClick(axis, button, pos=pixel(3, 4))
        QtTest.QTest.mouseDClick(axis, button, pos=pixel(12, 10))
        np.testing.assert_allclose(window.state["session"]["scale"], [[3, 4], [12, 10]], atol=.1)
        QtTest.QTest.mousePress(axis, button, pos=pixel(12, 10))
        QtTest.QTest.mouseRelease(axis, button, pos=pixel(14, 12))
        np.testing.assert_allclose(window.state["session"]["scale"], [[3, 4], [14, 12]], atol=.1)
        QtTest.QTest.mouseDClick(axis, button, pos=pixel(16, 15))
        np.testing.assert_allclose(window.state["session"]["scale"], [[3, 4], [16, 15]], atol=.1)
        QtTest.QTest.mouseDClick(axis, button, pos=pixel(3, 4))
        np.testing.assert_allclose(window.state["session"]["scale"], [[16, 15]], atol=.1)
        np.testing.assert_allclose(window.state["session"]["position"], [6, 7, 9, 9], atol=.1)
        window.findChild(W.QPushButton, "selectRange").click()
        interval = window.interactions["range"]
        assert axis.active_editor() is interval and interval.model["Range"] == []
        QtTest.QTest.mouseClick(axis, button, pos=pixel(4, 12))
        assert interval.model["Range"] == []
        QtTest.QTest.mousePress(axis, button, pos=pixel(14, 8))
        QtTest.QTest.mouseMove(axis, pixel(4, 12))
        QtTest.QTest.mouseRelease(axis, button, pos=pixel(4, 12))
        np.testing.assert_allclose(window.state["session"]["range"], [4, 14], atol=.1)
        point = C.QPointF(pixel(8, 8))
        wheel = G.QWheelEvent(point, point, C.QPoint(), C.QPoint(0, 120),
                              C.Qt.MouseButton.NoButton, C.Qt.KeyboardModifier.NoModifier,
                              C.Qt.ScrollPhase.NoScrollPhase, False)
        W.QApplication.sendEvent(axis, wheel)
        np.testing.assert_allclose(window.state["session"]["scroll"], [8, -1], atol=.1)
        window.findChild(W.QPushButton, "selectAnchor").click()
        anchor = window.interactions["anchor"]
        assert axis.active_editor() is anchor

        def anchor_pixel(x, y):
            return anchor.map_point(anchor.area(), (x, y), to_screen=True).toPoint()

        for x, y in ((5, 7), (15, 7), (2, 7), (8, 9)):
            QtTest.QTest.mouseDClick(axis, button, pos=anchor_pixel(x, y))
        np.testing.assert_allclose(window.state["session"]["anchors"],
                                   [[2, 7], [5, 7], [8, 9], [15, 7]], atol=.1)
        canvas = G.QPixmap(axis.size())
        axis.render(canvas)
        assert not canvas.isNull()
        assert len(anchor._cached_curve) > 4
        QtTest.QTest.mousePress(axis, button, pos=anchor_pixel(8, 9))
        QtTest.QTest.mouseRelease(axis, button, pos=anchor_pixel(9, 10))
        np.testing.assert_allclose(window.state["session"]["anchors"][2], [9, 10], atol=.1)
        QtTest.QTest.mouseDClick(axis, button, pos=anchor_pixel(5, 7))
        np.testing.assert_allclose(window.state["session"]["anchors"],
                                   [[2, 7], [9, 10], [15, 7]], atol=.1)
        window.findChild(W.QPushButton, "selectPairs").click()
        peer = window.findChild(Axis, "peer")
        peer.resize(610, 410)
        assert anchor.model is None, window.status.text()
        first, second = window.interactions["pairs"].editors
        assert first.axis is peer and second.axis is axis
        assert peer.active_editor() is first and axis.active_editor() is second

        def pair_pixel(editor, point):
            return editor.map_point(editor.area(), point, to_screen=True).toPoint()

        QtTest.QTest.mouseClick(axis, button, pos=pair_pixel(second, (6, 8)))
        QtTest.QTest.mouseClick(peer, button, pos=pair_pixel(first, (10, 12)))
        left, right = window.state["session"]["pairs"]
        np.testing.assert_allclose(left, [[10, 12]], atol=.1)
        np.testing.assert_allclose(right, [[6, 8]], atol=.1)
        QtTest.QTest.mousePress(peer, button, pos=pair_pixel(first, (10, 12)))
        QtTest.QTest.mouseRelease(peer, button, pos=pair_pixel(first, (11, 14)))
        QtTest.QTest.mouseDClick(axis, button, pos=pair_pixel(second, (6, 8)))
        left, right = window.state["session"]["pairs"]
        np.testing.assert_allclose(left, [[11, 14]], atol=.1)
        np.testing.assert_allclose(right, [[6, 8]], atol=.1)
        window.findChild(W.QPushButton, "invalidPairs").click()
        assert "one point set per axis" in window.status.text()
        np.testing.assert_array_equal(first.endpoints(), left)
        np.testing.assert_array_equal(second.endpoints(), right)
        window.findChild(W.QPushButton, "selectPairs").click()
        assert first.model is None and second.model is None
        assert not window.status.text(), window.status.text()
    finally:
        window.close()
print("PASS compiled rectangle, scale reference, interval, anchor path and paired point gestures on shared reversed axes")
