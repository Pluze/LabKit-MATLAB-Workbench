"""Compare staged MATLAB patch stacking and check offscreen alpha blending."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_clear, graphics_find
from plot_runtime import Line, PlotSpec, PlotView, paint_order, staged_plot_spec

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

with TemporaryDirectory() as folder:
    source = Path(folder) / "barProbe.m"
    source.write_text("""function bars = barProbe(ax)
bars = barh(ax, [1 2], [3 -4], 0.5, 'FaceColor', 'flat', 'EdgeColor', 'none');
bars.CData = uint8([255 0 0; 0 0 255]);
yticks(ax, [1 2]);
yticklabels(ax, ["A" "B"]);
end
""", encoding="utf-8")
    code, _ = link(["barProbe"], [Path(folder)])
scope = {}
exec(code, scope)
axis = GraphicsAxis()
bars = scope["ENTRIES"]["barProbe"](axis)
assert list(bars.rectangles()) == [((0, 3, .75, 1.25), (1, 0, 0), None),
                                  ((0, -4, 1.75, 2.25), (0, 0, 1), None)]
bars["FaceColor"] = "none"
bars["EdgeColor"] = "flat"
assert list(bars.rectangles()) == [((0, 3, .75, 1.25), None, (1, 0, 0)),
                                  ((0, -4, 1.75, 2.25), None, (0, 0, 1))]
bars["FaceColor"] = "flat"
bars["EdgeColor"] = "none"

assert axis.y_ticks == (1, 2) and axis.y_tick_labels == ("A", "B")

with TemporaryDirectory(prefix="LabKit mixed legend ") as folder:
    root = Path(folder)
    (root / "mixedLegendProbe.m").write_text("""function result = mixedLegendProbe(ax)
trace = plot(ax,[0 1],[0 1],DisplayName="Trace");
hold(ax,"on");
band = patch(ax,[.2 .8 .8 .2],[0 0 1 1],[0 0 1], ...
    FaceAlpha=.25,EdgeColor="none",DisplayName="Window",Tag="window");
guide = xline(ax,.6,":",Color=[.7 .1 .7],DisplayName="Reference",Tag="reference");
title(ax,{"Mixed legend","Synthetic data"});
result = legend(ax,[band gobjects(0) guide trace],Location="eastoutside", ...
    Interpreter="none",FontSize=8);
end
""", encoding="utf-8")
    code, _ = link(["mixedLegendProbe"], [root])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    legend = scope["ENTRIES"]["mixedLegendProbe"](axis)
    assert legend["String"].tolist() == [["Window", "Reference", "Trace"]]
    assert legend["FontSize"] == 8
    spec = staged_plot_spec(axis)
    assert spec.legend == ("Window", "Reference", "Trace")
    assert spec.title == "Mixed legend\nSynthetic data"
    assert spec.legend_symbols == (axis.paint_order[1], axis.guides[0], None)
    assert spec.legend_symbols[0].alpha == .25 and spec.legend_symbols[1].style == ":"
    assert list(graphics_find(axis, "Tag", "window")) == [spec.legend_symbols[0]]
    assert list(graphics_find(axis, "Tag", "reference")) == [spec.legend_symbols[1]]
    assert spec.legend_font_size == 8 and spec.legend_order[-1] == 0
    view = PlotView.prepare(None, spec, 0)
    image = G.QImage(420, 260, G.QImage.Format.Format_RGB32)
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    area = view.plot_area(image.rect(), painter.fontMetrics())
    metrics = G.QFontMetricsF(view.legend_font(painter.font()))
    _, _, widths, heights = view.legend_layout(image.rect(), metrics)
    box = view.legend_box(area, image.rect(), sum(widths), sum(heights) + 2, ())
    assert box.center().y() == area.center().y()
    view.paint(painter, image.rect())
    painter.end()
    swatch = image.pixelColor(round(box.left() + 10), round(box.top() + 1 + heights[0] / 2))
    assert 190 <= swatch.red() <= 192 and swatch.green() == swatch.red() and swatch.blue() == 255
print("PASS compiled mixed legend order, alpha, line style and point size")
