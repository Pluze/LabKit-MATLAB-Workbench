"""Compare staged guide properties and verify an offscreen paint."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_clear, graphics_delete, graphics_find, graphics_find_all, graphics_guide, is_graphics
from plot_runtime import PlotSpec, PlotView, staged_plot_spec

axis = GraphicsAxis()
graphics_guide(axis, "y", 0.5, "--", "Guide", "Color", [1, 0, 0],
               "LineWidth", 2, "LabelHorizontalAlignment", "left",
               "LabelVerticalAlignment", "bottom")
with TemporaryDirectory(prefix="LabKit guides ") as folder:
    root = Path(folder)
    (root / "guideProbe.m").write_text(
        "function [h, name, valid] = guideProbe(ax)\n"
        "h = xline(ax,.25,':',DisplayName=\"Anchor\",LabelOrientation=\"horizontal\");\n"
        "h.Label = 'Vertical';\n"
        "h.HandleVisibility = 'off';\n"
        "name = h.DisplayName;\n"
        "setappdata(h,'GuideRole',name);\n"
        "valid = isgraphics(h,'constantline');\n"
        "end\n", encoding="utf-8")
    (root / "rectangleProbe.m").write_text(
        "function h = rectangleProbe(ax)\n"
        "h = rectangle(ax, Position=[1 2 8 6], Curvature=[.5 .25], "
        "EdgeColor=[1 0 0], Tag='outline', HitTest='off', PickableParts='none');\n"
        "h.LineWidth = 2;\n"
        "end\n", encoding="utf-8")
    code, _ = link(["guideProbe", "rectangleProbe"], [root])
namespace = {}
exec(code, namespace)
handle, name, valid = namespace["ENTRIES"]["guideProbe"](axis, _m_nargout=3)
assert valid and name == "Anchor" and handle.appdata["GuideRole"] == "Anchor"
horizontal, vertical = axis.guides
assert (horizontal.dimension, horizontal.value, horizontal.style, horizontal.label) == ("y", .5, "--", "Guide")
assert (horizontal.color, horizontal.width, horizontal.horizontal, horizontal.vertical) == ((1, 0, 0), 2, "left", "bottom")
assert (vertical.dimension, vertical.value, vertical.style, vertical.label) == ("x", .25, ":", "Vertical")
assert handle is vertical and not vertical.handle_visible
assert list(graphics_find(axis, "Type", "constantline")) == [horizontal]
assert list(graphics_find_all(axis, "Type", "constantline")) == [vertical, horizontal]

application = W.QApplication([])
spec = PlotSpec("", guides=tuple(axis.guides))
view = PlotView(spec, None, (0, 1, 0, 1))
image = G.QImage(320, 240, G.QImage.Format.Format_RGB32)
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    view.paint(painter, image.rect())
finally:
    painter.end()
area = view.plot_area(image.rect())
samples = [image.pixelColor(x, round(area.center().y())) for x in range(100, 260)]
assert any(color.red() > 200 and color.green() < 30 for color in samples)
assert any(color == G.QColor("white") for color in samples)
assert vertical["LabelOrientation"] == "horizontal"
assert horizontal["LabelOrientation"] == "aligned"


def paint_guides():
    rendered = G.QImage(320, 240, G.QImage.Format.Format_RGB32)
    rendered.fill(G.QColor("white"))
    brush = G.QPainter(rendered)
    try:
        view.paint(brush, rendered.rect())
    finally:
        brush.end()
    return np.frombuffer(rendered.constBits(), dtype=np.uint32).copy().reshape(240, 320)


horizontal_label = paint_guides()
vertical["LabelOrientation"] = "aligned"
vertical_label = paint_guides()
vertical["Label"] = ""
baseline = paint_guides()
horizontal_rows, horizontal_columns = np.nonzero(horizontal_label != baseline)
vertical_rows, vertical_columns = np.nonzero(vertical_label != baseline)
assert np.ptp(horizontal_columns) > np.ptp(horizontal_rows)
assert np.ptp(vertical_rows) > np.ptp(vertical_columns)

graphics_delete(vertical)
assert not is_graphics(vertical) and vertical not in axis.paint_order
graphics_clear(axis)
assert not axis.guides and not is_graphics(horizontal)
print("PASS MATLAB guide properties, dashed Qt paint and axes clear")

rectangle = namespace["ENTRIES"]["rectangleProbe"](axis)
assert is_graphics(rectangle, "rectangle") and rectangle.width == 2
assert list(graphics_find(axis, "Type", "rectangle", "Tag", "outline")) == [rectangle]
np.testing.assert_allclose([min(rectangle.x), min(rectangle.y), max(rectangle.x), max(rectangle.y)], [1, 2, 9, 8])
np.testing.assert_allclose((rectangle.x[0], rectangle.y[0]), (9, 7.25))
assert (rectangle.x[0], rectangle.y[0]) == (rectangle.x[-1], rectangle.y[-1])
rectangle_spec = staged_plot_spec(axis)
assert len(rectangle_spec.lines) == 1
graphics_delete(rectangle)
assert not is_graphics(rectangle) and not axis.paint_order
print("PASS compiled rounded rectangle geometry, style and handle lifecycle")

root = Path(__file__).resolve().parents[3] / "apps" / "force_gauges" / "mark10_monitor"
entry = "mark10_monitor.analysis.drawDiagnostics"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
axes = {"contactTime": GraphicsAxis(), "contact": GraphicsAxis()}
scope["ENTRIES"][entry](axes, {
    "estimate": np.empty((0, 0)),
    "contactReview": {"time_s": np.asarray([0, .4, .8]), "force_N": np.asarray([0, 1, 3])},
    "contactTime_s": .4,
    "lengthFailure": "",
})
guide, = staged_plot_spec(axes["contactTime"]).guides
assert (guide.orientation, guide.value, guide.label) == ("horizontal", .4, "Your approximate contact")
note, = staged_plot_spec(axes["contact"]).annotations
assert note.message.splitlines() == [
    "Enter one approximate contact time, then",
    "estimate. The recording must contain an unloaded",
    "approach and clear initial loading.",
]
print("PASS linked Mark-10 diagnostic guide and multiline contact instructions")
