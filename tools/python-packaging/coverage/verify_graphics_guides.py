"""Compare staged guide properties and verify an offscreen paint."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from matlab_subset import GraphicsAxis, graphics_clear, graphics_guide
from plot_runtime import PlotSpec, PlotView

axis = GraphicsAxis()
graphics_guide(axis, "y", 0.5, "--", "Guide", "Color", [1, 0, 0],
               "LineWidth", 2, "LabelHorizontalAlignment", "left",
               "LabelVerticalAlignment", "bottom")
graphics_guide(axis, "x", 0.25, ":", "HandleVisibility", "off")
horizontal, vertical = axis.guides
assert (horizontal.dimension, horizontal.value, horizontal.style, horizontal.label) == ("y", .5, "--", "Guide")
assert (horizontal.color, horizontal.width, horizontal.horizontal, horizontal.vertical) == ((1, 0, 0), 2, "left", "bottom")
assert (vertical.dimension, vertical.value, vertical.style, vertical.label) == ("x", .25, ":", "")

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
graphics_clear(axis)
assert not axis.guides
print("PASS MATLAB guide properties, dashed Qt paint and axes clear")
