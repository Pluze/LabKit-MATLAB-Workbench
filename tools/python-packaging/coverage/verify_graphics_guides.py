"""Compare staged guide properties and verify an offscreen paint."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_clear, graphics_delete, graphics_find, graphics_find_all, graphics_guide, graphics_plot, is_graphics
from plot_runtime import Line, PlotSpec, PlotView, staged_plot_spec
from workbench import Axis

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
        "h.Alpha = .25;\n"
        "h.HandleVisibility = 'off';\n"
        "name = h.DisplayName;\n"
        "setappdata(h,'GuideRole',name);\n"
        "valid = isgraphics(h,'constantline');\n"
        "end\n", encoding="utf-8")
    (root / "dualGuideProbe.m").write_text("""function dualGuideProbe(ax)
yyaxis(ax,"left");
yline(ax,2,"-","Color",[1 0 0],"LineWidth",2);
hold(ax,"on");
plot(ax,[0 1 2],[1 1.5 2.25]);
yyaxis(ax,"right");
yline(ax,70,"-","Color",[0 0 1],"LineWidth",2);
hold(ax,"on");
plot(ax,[0 1 2],[10 25 50]);
xline(ax,6,"--");
end
""", encoding="utf-8")
    (root / "rectangleProbe.m").write_text(
        "function h = rectangleProbe(ax)\n"
        "h = rectangle(ax, Position=[1 2 8 6], Curvature=[.5 .25], "
        "EdgeColor=[1 0 0], Tag='outline', HitTest='off', PickableParts='none');\n"
        "h.LineWidth = 2;\n"
        "end\n", encoding="utf-8")
    code, _ = link(["guideProbe", "dualGuideProbe", "rectangleProbe"], [root])
namespace = {}
exec(code, namespace)
handle, name, valid = namespace["ENTRIES"]["guideProbe"](axis, _m_nargout=3)
assert valid and name == "Anchor" and handle.appdata["GuideRole"] == "Anchor"
horizontal, vertical = axis.guides
assert (horizontal.dimension, horizontal.value, horizontal.style, horizontal.label) == ("y", .5, "--", "Guide")
assert (horizontal.color, horizontal.width, horizontal.horizontal, horizontal.vertical) == ((1, 0, 0), 2, "left", "bottom")
assert (vertical.dimension, vertical.value, vertical.style, vertical.label) == ("x", .25, ":", "Vertical")
assert handle is vertical and not vertical.handle_visible
assert horizontal["Alpha"] == .7 and vertical["Alpha"] == .25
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
assert any(color.red() > 250 and abs(color.green() - 76) <= 2 for color in samples)
assert any(color == G.QColor("white") for color in samples)
assert vertical["LabelOrientation"] == "horizontal"
assert horizontal["LabelOrientation"] == "aligned"


# Native pitches in logical pixels for half-point and two-point strokes.
for style, intervals, thin, thick in (("--", 1, 16, 64 / 3), (":", 1, 4, 16 / 3),
                                      ("-.", 2, 16, 64 / 3)):
    for line_width, expected in ((.5, thin), (2, thick)):
        trace_axis = GraphicsAxis()
        graphics_plot(trace_axis, [0, 1], [.35, .35], style, "Color", [1, 0, 0],
                      "LineWidth", line_width)
        guide = graphics_guide(trace_axis, "y", .7, style, "Color", [1, 0, 0], "LineWidth", line_width, "Alpha", .7)
        assert guide["Alpha"] == .7
        dash_view = PlotView(staged_plot_spec(trace_axis), None, (0, 1, 0, 1))
        widget = Axis("")
        widget.resize(400, 200)
        widget.plot_view = dash_view
        assert not widget.isVisible()
        dash_area = dash_view.plot_area(widget.rect(), widget.fontMetrics())
        for scale in (1, 1.5):
            width, height = round(widget.width() * scale), round(widget.height() * scale)
            raster = G.QImage(width, height, G.QImage.Format.Format_RGBA8888)
            raster.setDevicePixelRatio(scale)
            raster.fill(G.QColor("white"))
            widget.render(raster)
            rgb = np.frombuffer(raster.bits(), np.uint8).reshape(height, width, 4).astype(np.int16)
            for level in (.35, .7):
                row = round(scale * dash_view.point_position(dash_area, .5, level).y())
                strip = rgb[row - 2:row + 3, round(80 * scale):round(340 * scale), :3]
                ink = ((strip[:, :, 0] - strip[:, :, 1]) > 25).any(axis=0)
                starts = np.flatnonzero(np.diff(np.r_[False, ink].astype(np.int8)) > 0)[1:]
                periods = (starts[intervals:] - starts[:-intervals]) / scale
                assert len(periods) >= 8 and abs(np.median(periods) - expected) <= 1, (
                    style, line_width, scale, periods
                )
print("PASS native dash pitch in plotted lines and reference guides")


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

entry = "mark10_monitor.livePlots.draw"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
axes = {"timeSeries": GraphicsAxis(), "forceTravel": GraphicsAxis()}
scope["ENTRIES"][entry](axes, {
    "time_s": np.asarray([[0.], [1.], [2.]]),
    "force_N": np.asarray([[0.], [1.], [3.]]),
    "travel_mm": np.asarray([[0.], [.5], [.5]]),
})
axis_widget = Axis("")
axis_widget.resize(560, 400)
spec = staged_plot_spec(axes["timeSeries"])
axis_widget.plot_view = view = PlotView.prepare(None, spec, revision=1)
area = view.plot_area(axis_widget.rect(), axis_widget.fontMetrics())
point = view.point_position(area, spec.lines[0].x[1], spec.lines[0].y[1])
assert "X: 1" in view.data_tip(axis_widget.rect(), axis_widget.fontMetrics(), point)
start = area.center()
end = start + C.QPointF(area.width() / 10, area.height() / 5)
left_button = C.Qt.MouseButton.LeftButton
no_button = C.Qt.MouseButton.NoButton
for kind, point, button, held in (
    (C.QEvent.Type.MouseButtonPress, start, left_button, left_button),
    (C.QEvent.Type.MouseMove, end, no_button, left_button),
    (C.QEvent.Type.MouseButtonRelease, end, left_button, no_button),
):
    W.QApplication.sendEvent(axis_widget, G.QMouseEvent(
        kind, point, point, button, held, C.Qt.KeyboardModifier.NoModifier))
assert axis_widget.pan_origin is None
initial = PlotView.prepare(None, spec, revision=1)
x0, x1, y0, y1 = initial.viewport
np.testing.assert_allclose(view.viewport, [x0 - .1 * (x1 - x0), x1 - .1 * (x1 - x0),
                                          y0 + .2 * (y1 - y0), y1 + .2 * (y1 - y0)])
r0, r1 = initial.right_viewport
np.testing.assert_allclose(view.right_viewport, [r0 + .2 * (r1 - r0), r1 + .2 * (r1 - r0)])
axis_widget.toolbar_zoom(1)
assert view.viewport[1] - view.viewport[0] < x1 - x0
axis_widget.restore_plot_limits()
np.testing.assert_allclose(view.viewport, initial.viewport)

def wheel(widget, steps):
    center = widget.plot_view.plot_area(widget.rect(), widget.fontMetrics()).center()
    event = G.QWheelEvent(center, center, C.QPoint(), C.QPoint(0, 120 * steps), no_button,
                         C.Qt.KeyboardModifier.NoModifier, C.Qt.ScrollPhase.NoScrollPhase, False)
    W.QApplication.sendEvent(widget, event)
    assert event.isAccepted()

wheel(axis_widget, 1)
assert axis_widget.wheel_mode() == "x"
assert view.viewport[:2] != initial.viewport[:2] and view.viewport[2:] == initial.viewport[2:]
assert view.right_viewport == initial.right_viewport
axis_widget.restore_plot_limits()
menu = axis_widget.plot_menu()
wheel_menu, = [action for action in menu.actions() if action.text().startswith("Mouse wheel: ")]
assert wheel_menu.text() == "Mouse wheel: X only"
x, left, right, both = wheel_menu.menu().actions()
assert x.isChecked() and not any(action.isChecked() for action in (left, right, both))
assert right.text() == "Right Y only"
right.trigger()
assert right.isChecked() and not x.isChecked() and wheel_menu.text() == "Mouse wheel: Right Y only"
menu.deleteLater()
wheel(axis_widget, 1)
assert view.viewport == initial.viewport and view.right_viewport != initial.right_viewport
axis_widget.restore_plot_limits()
axis_widget.setStyleSheet("background: white;")
def pin_sample(sample, shift=False):
    area = view.plot_area(axis_widget.rect(), axis_widget.fontMetrics())
    trace = spec.lines[0]
    point = view.point_position(area, trace.x[sample], trace.y[sample], trace.right_axis)
    modifiers = C.Qt.KeyboardModifier.ShiftModifier if shift else C.Qt.KeyboardModifier.NoModifier
    for kind, held in ((C.QEvent.Type.MouseButtonPress, left_button),
                       (C.QEvent.Type.MouseButtonRelease, no_button)):
        W.QApplication.sendEvent(axis_widget, G.QMouseEvent(kind, point, point, left_button, held, modifiers))

assert not view.pinned_tips
pin_sample(1)
assert len(view.pinned_tips) == 1
tip = view.pinned_tips[0]
assert ("X", "1") in tip.rows
assert PlotView.prepare(view, spec, view.revision).pinned_tips == view.pinned_tips
assert not PlotView.prepare(view, spec, view.revision + 1).pinned_tips
surface = G.QImage(axis_widget.size(), G.QImage.Format.Format_RGB32)
surface.fill(G.QColor("#ffffff"))
area = view.plot_area(axis_widget.rect(), axis_widget.fontMetrics())
_, box = view.tip_layout(surface.rect(), area, tip)
with G.QPainter(surface) as painter:
    view.paint(painter, surface.rect())
assert any((color := surface.pixelColor(x, y)).blue() > color.red() + 40
           for x in range(round(box.left()), round(box.right()))
           for y in range(round(box.top()), round(box.bottom())))
pin_sample(2, shift=True)
assert len(view.pinned_tips) == 2
menu = axis_widget.plot_menu(tip)
delete, = [action for action in menu.actions() if action.text() == "Delete Data Tip"]
delete.trigger()
assert len(view.pinned_tips) == 1 and tip not in view.pinned_tips
menu.deleteLater()

single = Axis("Synthetic image", "y")
raster = G.QImage(32, 20, G.QImage.Format.Format_RGB32)
single.plot_view = image_view = PlotView.prepare(None, PlotSpec("", raster=raster,
    x_domain=(10., 42.), y_domain=(-5., 15.), raster_domain=(10., 42., -5., 15.), reverse_y=True), 0)
single.resize(560, 400)
wheel(single, 1)
assert image_view.viewport[:2] == (10., 42.) and image_view.viewport[2:] != (-5., 15.)
for _ in range(10):
    wheel(single, 1)
assert np.isclose(image_view.viewport[3] - image_view.viewport[2], 10)
for _ in range(10):
    wheel(single, -1)
np.testing.assert_allclose(image_view.viewport, (10., 42., -5., 15.))
print("PASS linked Mark-10 dual ruler navigation, data tips, reset, and bounded directional image scrolling")

# A native axes spanning a 32-by-32 image shows these labels in a 340-by-300 pane.
ruler_raster = G.QImage(32, 32, G.QImage.Format.Format_RGB32)
raster_view = PlotView.prepare(None, PlotSpec(
    "Synthetic image", raster=ruler_raster, raster_domain=(0.5, 32.5, 0.5, 32.5),
    x_domain=(0.5, 32.5), y_domain=(0.5, 32.5), equal_data_units=True,
    tick_font_size=12, pixel_fonts=True, automatic_rulers=("x", "y")), 0)
assert raster_view.display_ticks("x", C.QRectF(0, 0, 340, 300))[0] == (5, 10, 15, 20, 25, 30)

axis = GraphicsAxis()
graphics_guide(axis, "x", 6, ":")
assert tuple(axis["XLim"]) == (5, 7)
view = PlotView.prepare(None, staged_plot_spec(axis), 0)
assert view.viewport == (5, 7, 0, 1)
np.testing.assert_allclose(view.display_ticks("x", C.QRectF(0, 0, 535, 740))[0], np.linspace(5, 7, 11))
np.testing.assert_allclose(view.display_ticks("x", C.QRectF(0, 0, 385, 740))[0], np.linspace(5, 7, 5))
axis["NextPlot"] = "add"
graphics_plot(axis, [0, 1, 2], [0, 2, 1])
axis["XLim"] = [.8, 1.2]
axis["YLim"] = [.8, 1.2]
view = PlotView.prepare(None, staged_plot_spec(axis), 0)
assert view.viewport == (.8, 1.2, .8, 1.2)
view.restore_limits()
assert view.viewport == (0, 6, 0, 2)
print("PASS a guide affects automatic limits and restore fits plotted data")

axis = GraphicsAxis()
namespace["ENTRIES"]["dualGuideProbe"](axis, _m_nargout=0)
view = PlotView.prepare(None, staged_plot_spec(axis), 0)
np.testing.assert_allclose(view.viewport, (0, 6, 1, 2.4))
assert view.right_viewport == (10, 70)
view.zoom(.5, .5, 1)
view.restore_limits()
np.testing.assert_allclose(view.viewport, (0, 6, 1, 2.4))
assert view.right_viewport == (10, 70)
# Keep the right reference within the panel so the pixel probe distinguishes
# its own ruler from clipping at the upper edge of the native automatic range.
view.right_viewport = (10, 90)
rendered = paint_guides()
area = view.plot_area(image.rect())
column = round(area.left() + area.width() * .72)
for value, right, color in ((2, False, 0xffff4c4c), (70, True, 0xff4c4cff)):
    row = round(view.point_position(area, 0, value, right_axis=right).y())
    assert color in rendered[row - 1:row + 2, column], (value, right)
print("PASS dual Y guides affect and render on their own rulers")

axis = GraphicsAxis()
line = graphics_plot(axis, [.25, .75], [.5, .5], "rx", "MarkerSize", 12)
assert line.appearance.marker == "x" and line.appearance.style == "none"
spec = staged_plot_spec(axis)
view = PlotView(spec, None, (0, 1, 0, 1))
pixels = paint_guides()
area = view.plot_area(image.rect())
point = view.point_position(area, .25, .5)
x, y = round(point.x()), round(point.y())
def red_ink(values):
    red = (values >> 16) & 255
    green = (values >> 8) & 255
    blue = values & 255
    return (red > green + 32) & (red > blue + 32)


for dx, dy in ((-3, -3), (-3, 3), (3, -3), (3, 3)):
    patch = pixels[y+dy-1:y+dy+2, x+dx-1:x+dx+2]
    assert np.any(red_ink(patch))
assert not red_ink(pixels[y, round(area.center().x())])
print("PASS red cross markers without connecting line")


# A native 37-point label sits about 18 pixels below the line sample.
# For a two-line label, native glyph rows are spaced 59 pixels apart.
legend_size = 37
legend_trace = Line.from_vectors([0, 1], [0, 0], color=(1, 0, 0), width=1.5)
for legend_label in ("HHH", "HHH\nHHH"):
    legend_image = G.QImage(460, 240, G.QImage.Format.Format_RGBA8888)
    legend_image.fill(G.QColor("white"))
    legend_view = PlotView.prepare(None, PlotSpec(
        "", lines=(legend_trace,), axes_visible=False, x_domain=(0, 1), y_domain=(0, 1),
        legend=(legend_label,), legend_location="northeast", legend_box=False, legend_font_size=legend_size,
    ), 0)
    with G.QPainter(legend_image) as painter:
        legend_view.paint(painter, legend_image.rect())
    pixels = np.frombuffer(legend_image.bits(), np.uint8).reshape(240, 460, 4)[:180, :, :3]
    red, green, blue = pixels.transpose(2, 0, 1)
    symbol_rows = np.nonzero((red > 170) & (green < 80) & (blue < 80))[0]
    text_rows = np.flatnonzero(((red < 100) & (green < 100) & (blue < 100)).any(axis=1))
    symbol_center = (symbol_rows.min() + symbol_rows.max()) / 2
    lines = np.split(text_rows, np.flatnonzero(np.diff(text_rows) > 1) + 1)
    assert len(lines) == len(legend_label.splitlines())
    baseline = sum(line[-1] for line in lines) / len(lines)
    assert abs(baseline - symbol_center - legend_size / 2) <= 2
    if len(lines) == 2:
        assert abs(lines[1][-1] - lines[0][-1] - 59) <= 2
print("PASS single and multiline legend labels match the native baseline and spacing")


# Native UIAxes use the compact title's own line box above a fitted recording.
for title_size, count, native_inset in ((8, 2, 21.33), (9, 2, 23.58), (10, 3, 37.83), (12, 3, 46.33)):
    compact_title = "\n".join(("Recording",) * count)
    title_view = PlotView.prepare(None, PlotSpec(
        compact_title, pixel_fonts=True, tick_font_size=12, label_sizes={"title": title_size},
    ), 0)
    area = title_view.plot_area(C.QRectF(0, 0, 300, 258))
    assert abs(area.top() - native_inset) < 1, (title_size, count, area.top())
print("PASS compact multiline titles reserve the native plot inset")
