"""Compare staged MATLAB patch stacking and check offscreen alpha blending."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_clear, graphics_find
from plot_runtime import Line, PlotSpec, PlotView, paint_order

with TemporaryDirectory(prefix="LabKit patch ") as folder:
    Path(folder, "patchProbe.m").write_text(
        "function p = patchProbe(ax)\n"
        "plot(ax,[0 1],[.5 .5],'k-','LineWidth',3);\n"
        "hold(ax,'on');\n"
        "p = patch(ax,[.2 .8 .8 .2],[0 0 1 1],[0 0 1],"
        " FaceAlpha=.25,EdgeColor='none',HandleVisibility='off');\n"
        "uistack(findobj(ax,'Type','patch'),'bottom');\n"
        "uistack(p,'bottom');\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["patchProbe"], [Path(folder)])
scope = {}
exec(code, scope)
axis = GraphicsAxis()
patch = scope["ENTRIES"]["patchProbe"](axis)
assert patch.alpha == .25 and patch.color == (0, 0, 1)
assert patch.x == (.2, .8, .8, .2) and patch.y == (0, 0, 1, 1)
assert not graphics_find(axis, "Type", "patch")
assert paint_order(axis) == (patch, 0)

application = W.QApplication([])
lines = tuple(Line.from_vectors(line.x, line.y, color=line.color, width=line.width)
              for line in axis.vectors)
view = PlotView(PlotSpec("", lines=lines, paint_order=paint_order(axis)), None, (0, 1, 0, 1))
image = G.QImage(320, 240, G.QImage.Format.Format_RGB32)
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    view.paint(painter, image.rect())
finally:
    painter.end()
area = view.plot_area(image.rect())
x, y = round(area.center().x()), round(area.center().y())
assert image.pixelColor(x, y) == G.QColor("black")
color = image.pixelColor(x, y + 12)
assert 190 <= color.red() <= 192 and color.green() == color.red() and color.blue() == 255
assert image.pixelColor(round(area.left()) + 4, y + 12) == G.QColor("white")
graphics_clear(axis)
assert not axis.paint_order
print("PASS linked polygon, hidden handles, bottom stacking and offscreen alpha")
