"""Verify linked MATLAB marker and line styles through the Qt paint path."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_find
from plot_runtime import Line, PlotSpec, PlotView

with TemporaryDirectory(prefix="LabKit plot markers ") as folder:
    Path(folder, "markerProbe.m").write_text(
        "function markerProbe(ax)\n"
        "hold(ax,'on');\n"
        "plot(ax,.5,.5,'o',MarkerFaceColor=[1 0 0],MarkerEdgeColor='k',"
        " MarkerSize=6,HandleVisibility='off');\n"
        "plot(ax,[0 1],[.25 .25],'--','Color',[0 0 1]);\n"
        "plot(ax,[0 1],[.75 .75],'k-');\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["markerProbe"], [Path(folder)])
scope = {}
exec(code, scope)
axis = GraphicsAxis()
scope["ENTRIES"]["markerProbe"](axis)
marker, dashed, black = axis.vectors
assert marker.appearance.style == "none" and marker.appearance.marker == "o"
assert marker.appearance.marker_size == 6
assert marker.appearance.marker_face == (1, 0, 0) and marker.appearance.marker_edge == (0, 0, 0)
assert dashed.appearance.style == "--" and black.color == (0, 0, 0)
assert graphics_find(axis, "Type", "line") == [black, dashed]

application = W.QApplication([])
lines = tuple(Line.from_vectors(line.x, line.y, color=line.color, width=line.width,
                                appearance=line.appearance) for line in axis.vectors)
view = PlotView(PlotSpec("", lines=lines), None, (0, 1, 0, 1))
image = G.QImage(320, 240, G.QImage.Format.Format_RGB32)
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    view.paint(painter, image.rect())
finally:
    painter.end()
center = view.plot_area(image.rect()).center()
assert image.pixelColor(round(center.x()), round(center.y())) == G.QColor("red")
assert image.pixelColor(round(center.x()) + 10, round(center.y())) == G.QColor("white")
print("PASS compiled plot styles, hidden handles and offscreen marker raster")
