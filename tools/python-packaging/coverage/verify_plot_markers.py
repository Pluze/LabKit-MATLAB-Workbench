"""Verify linked MATLAB marker and line styles through the Qt paint path."""
from math import log10
from pathlib import Path
from sys import float_info
from tempfile import TemporaryDirectory
from unittest import mock
from weakref import ref

import numpy as np

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from ast_probe import TranslationError
from declaration_plan import PALETTE
from interaction_runtime import Interval
from link_matlab import link, runtime_requirements
from graphics_colors import GRAPHICS_PALETTE
from matlab_subset import GraphicsAxis, GraphicsPatch, copy_graphics_object, graphics_delete, GraphicsHandles, LineAppearance, NumericalError, StructVector, Table, Text, for_columns, get_graphics_appdata, graphics_find, graphics_legend, graphics_plot, graphics_scatter
from plot_runtime import Line, PlotSpec, PlotView, plot_geometry, renderer_for_callback, staged_plot_spec
from workbench import Axis, Unsupported, add_layout_column, plot_image, workbench_font

with TemporaryDirectory(prefix="LabKit plot markers ") as folder:
    Path(folder, "markerProbe.m").write_text(
        "function [found,combined,allLines,hidden] = markerProbe(ax)\n"
        "hold(ax,'on');\n"
        "plot(ax,.5,.5,'o',MarkerFaceColor=[1 0 0],MarkerEdgeColor='k',"
        " MarkerSize=6,HandleVisibility='off');\n"
        "dashed = plot(ax,[0 1],[.25 .25],'--','Color',[0 0 1]);\n"
        "black = plot(ax,[0 1],[.75 .75],'k-');\n"
        "set(dashed,XData=[0 .8],YData=[.3 .3],Color=[0 1 0],Marker='none');\n"
        "handles = gobjects(1,2);\n"
        "handles(1) = dashed; handles(2) = black;\n"
        "set(handles,'LineWidth',2,'MarkerSize',4);\n"
        "targets = struct2cell(struct('first',ax,'second',black));\n"
        "found = findobj(targets{1}.Children,'-depth',0,'Type','line','-or','Type','errorbar');\n"
        "combined = vertcat(found(:),targets{2});\n"
        "allLines = findall(ax,'Type','line');\n"
        "hidden = findall(ax,'Type','line','HandleVisibility','off');\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "scaleProbe.m").write_text(
        "function limits = scaleProbe(axes, reset)\n"
        "ax = axes.main;\n"
        "ax.XScale = 'log';\n"
        "ax.YScale = 'log';\n"
        "labkit.app.plot.clearAxes(ax,ResetScale=reset);\n"
        "plot(ax,[1 10 0 100 1000],[10 100 1 1000 10000]);\n"
        "limits = labkit.app.plot.fitAxesToGraphics(ax,Padding=.1);\n"
        "limits.xScale = ax.XScale;\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "flipRowsProbe.m").write_text(
        "function [children,row,column,matrix,linear] = flipRowsProbe(ax,values)\n"
        "children = flipud(ax.Children(:));\n"
        "handles = gobjects(1,2);\n"
        "handles(1) = children(1); handles(2) = children(2);\n"
        "row = flipud(handles); column = flipud(handles(:));\n"
        "matrix = flipud(values); linear = flipud(values(:));\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "errorProbe.m").write_text(
        "function errorProbe(axes,~)\n"
        "ax = axes.main; hold(ax,'on');\n"
        "h = errorbar(ax,[1 10],[2 20],[NaN 2],[.5 3],[2 4],[1 5], ...\n"
        "    CapSize=8, LineStyle='none', Color=[1 0 0], LineWidth=1.25);\n"
        "if ~isgraphics(h,'errorbar'), error('probe:Type','Expected an errorbar'); end\n"
        "plot(ax,[1 20],[1 30],'Visible','off','HandleVisibility','off');\n"
        "ax.XScale = 'log';\n"
        "labkit.app.plot.fitAxesToGraphics(ax,Padding=0);\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "legendProbe.m").write_text(
        "function legendProbe(axes,reverseOrder)\n"
        "ax = axes.main; hold(ax,'on');\n"
        "first = plot(ax,[0 1],[1 0],Color=[0 0 1],LineWidth=1.25);\n"
        "second = plot(ax,[0 1],[0 1],Color=[1 0 0],LineWidth=1.25);\n"
        "assertLabels = [\"Series\", \"Blue\"];\n"
        "i = 0;\n"
        "while i < numel(assertLabels)\n"
        "    i = i + 1;\n"
        "    if i == 2, continue; end\n"
        "    assertLabels(i) = \"Red\" + newline + assertLabels(i);\n"
        "end\n"
        "lgd = legend(ax,[second first],assertLabels,Interpreter=\"none\",Location=\"eastoutside\",Box=\"off\",AutoUpdate=\"off\");\n"
        "assert(isgraphics(lgd,'legend') && isprop(lgd,'Direction'));\n"
        "lgd.Direction = 'reverse';\n"
        "lgd.Visible = 'off';\n"
        "legend(ax,'show');\n"
        "assert(isequal(lgd.Visible, string('on')));\n"
        "if ~reverseOrder, lgd.Direction = 'normal'; end\n"
        "if isempty(ax.Legend) || ~isequal(ax.Legend.String,assertLabels)\n"
        "    error('probe:Legend','Legend labels not preserved');\n"
        "end\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "cornerLegendProbe.m").write_text(
        "function cornerLegendProbe(ax,location)\n"
        "trace = plot(ax,[0 1],[0 1],Color=[1 0 0]);\n"
        "lgd = legend(ax,trace,\"Force (N)\",Location=\"northwestoutside\",Interpreter=\"none\");\n"
        "lgd.Location = location;\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "cleanupProbe.m").write_text(
        "function busy = cleanupProbe(ax, mode)\n"
        "key = 'syntheticBusy';\n"
        "busy = false;\n"
        "if isappdata(ax,key) && getappdata(ax,key), return; end\n"
        "setappdata(ax,key,true);\n"
        "guard = onCleanup(@() setappdata(ax,key,false));\n"
        "if mode == 1, busy = getappdata(ax,key); return; end\n"
        "if mode == 2, error('probe:ResizeFailure','Synthetic resize failure'); end\n"
        "clear guard\n"
        "busy = getappdata(ax,key);\n"
        "setappdata(ax,key,true);\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["markerProbe", "scaleProbe", "flipRowsProbe", "errorProbe", "legendProbe", "cornerLegendProbe", "cleanupProbe"],
                   [Path(folder)])
scope = {}
exec(code, scope)
scale_probe = scope["ENTRIES"]["scaleProbe"]
error_probe = scope["ENTRIES"]["errorProbe"]
legend_probe = scope["ENTRIES"]["legendProbe"]
corner_legend_probe = scope["ENTRIES"]["cornerLegendProbe"]
cleanup_probe = scope["ENTRIES"]["cleanupProbe"]
axis = GraphicsAxis()
key = "syntheticBusy"
assert cleanup_probe(axis, 1) and not get_graphics_appdata(axis, key)
try:
    cleanup_probe(axis, 2)
except NumericalError as error:
    assert error.identifier == "probe:ResizeFailure"
else:
    raise AssertionError("Expected the synthetic resize failure")
assert not get_graphics_appdata(axis, key)
assert not cleanup_probe(axis, 0) and get_graphics_appdata(axis, key)
assert not cleanup_probe(axis, 1) and get_graphics_appdata(axis, key)
axis = GraphicsAxis()
found, combined, all_lines, hidden = scope["ENTRIES"]["markerProbe"](axis, _m_nargout=4)
marker, dashed, black = axis.vectors
assert marker.appearance.style == "none" and marker.appearance.marker == "o"
assert marker.appearance.marker_size == 6
assert marker.appearance.marker_face == (1, 0, 0) and marker.appearance.marker_edge == (0, 0, 0)
assert dashed.appearance.style == "--" and black.color == (0, 0, 0)
assert found == graphics_find(axis, "Type", "line") == [black, dashed]
assert combined == [black, dashed, black]
assert all_lines == [black, dashed, marker] and hidden == [marker]
assert graphics_find(axis, "Type", "line", "Tag", "missing") == []
assert dashed.x == [0, .8] and dashed.y == [.3, .3] and dashed.color == (0, 1, 0)
assert all(line.width == 2 and line.appearance.marker_size == 4 for line in (dashed, black))

with TemporaryDirectory(prefix="LabKit property query ") as folder:
    root = Path(folder)
    (root / "propertyProbe.m").write_text("""function [allMatches, visible, rootOnly, kind, width] = propertyProbe(ax)
allMatches = findall(ax, '-property', 'LineWidth');
visible = findobj(ax, '-property', 'linewidth');
rootOnly = findall(ax, '-depth', 0, '-property', 'LineWidth');
kind = allMatches(2).Type;
width = allMatches(2).LineWidth;
end
""", encoding="utf-8")
    code, _ = link(["propertyProbe"], [root])
property_scope = {}
exec(code, property_scope)
all_matches, visible_matches, root_only, kind, width = property_scope["ENTRIES"]["propertyProbe"](axis, _m_nargout=5)
assert all_matches == [axis, black, dashed, marker] and all_matches.shape == (4, 1)
assert visible_matches == [axis, black, dashed] and root_only == [axis]
assert kind == "line" and width == 2

with TemporaryDirectory(prefix="LabKit graphics classes ") as folder:
    root = Path(folder)
    (root / "classProbe.m").write_text("""function out = classProbe(ax)
hold(ax,"on");
a = plot(ax,[0 1],[2 3]);
b = line(ax,[0 1],[2 3]);
c = scatter(ax,[0 1],[2 3]);
d = errorbar(ax,[0 1],[2 3],[1 1]);
assert(isa(ax,"matlab.graphics.axis.Axes") && isa(ax,"handle") && isa(a,"matlab.graphics.Graphics"));
assert(~isa(ax,"double") && ~isa(1,"matlab.ui.control.UIAxes"));
out = [string(class(a)), string(class(b)), string(class(c)), string(class(d)), ...
       string(class(ax.YAxis)), string(class(1))];
assert(a.Parent == ax && b.Parent == ax);
end
""", encoding="utf-8")
    code, _ = link(["classProbe"], [root])
class_scope = {}
exec(code, class_scope)
assert class_scope["ENTRIES"]["classProbe"](GraphicsAxis()).ravel().tolist() == [
    "matlab.graphics.chart.primitive.Line", "matlab.graphics.primitive.Line",
    "matlab.graphics.chart.primitive.Scatter", "matlab.graphics.chart.primitive.ErrorBar",
    "matlab.graphics.axis.decorator.NumericRuler", "double",
]
print("PASS compiled graphics class names distinguish plotting and primitive lines")

with TemporaryDirectory(prefix="LabKit graphics membership ") as folder:
    root = Path(folder)
    (root / "memberProbe.m").write_text("""function [match, loc, keep, first] = memberProbe(ax)
a = plot(ax,[0 1],[2 3]);
labels = [ax.Title; ax.XLabel; ax.YLabel; ax.ZLabel];
[match, loc] = ismember([a; ax.Title; a], labels);
keep = allchild(ax);
keep = keep(:);
keep(ismember(keep,labels)) = [];
[~, first] = ismember(a,[a;a]);
end
""", encoding="utf-8")
    code, _ = link(["memberProbe"], [root])
member_scope = {}
exec(code, member_scope)
member_axis = GraphicsAxis()
match, loc, kept, first = member_scope["ENTRIES"]["memberProbe"](member_axis, _m_nargout=4)
np.testing.assert_array_equal(match, [[False], [True], [False]])
np.testing.assert_array_equal(loc, [[0], [1], [0]])
assert first == 1 and kept == member_axis.vectors and kept.shape == (1, 1)
print("PASS graphics membership preserves orientation and matches the first identical handle")

row_handles = GraphicsHandles((member_axis, GraphicsAxis()), column=False)
column_handles = GraphicsHandles(row_handles, column=True)
assert tuple(for_columns(row_handles)) == tuple(row_handles)
column_iteration, = for_columns(column_handles)
assert column_iteration is not column_handles and column_iteration.shape == (2, 1)
assert tuple(column_iteration) == tuple(row_handles)
assert not tuple(for_columns(GraphicsHandles(column=False)))
assert not tuple(for_columns(GraphicsHandles(empty_square=True)))
empty_iteration, = for_columns(GraphicsHandles())
assert empty_iteration.shape == (0, 1)
print("PASS row, column and empty graphics handle iteration preserves shape and identity")

application = W.QApplication([])


def verify_stacked_axes_layout():
    with TemporaryDirectory(prefix="LabKit axes layout ") as folder:
        Path(folder, "rowProbe.m").write_text(
            """function rowProbe(axes,mode)
    axes.first.Layout.Row = 1;
    axes.first.Toolbar.Visible = 'off';
    if mode > 0
        axes.first.Layout.Row = [1 2];
    end
    if mode == 1
        axes.second.Visible = 'off';
        axes.first.Toolbar.Visible = 'on';
        linkaxes([axes.first axes.third],'x');
    end
    end
    """, encoding="utf-8",
        )
        code, _ = link(["rowProbe"], [Path(folder)])
        scope = {}
        exec(code, scope)
        wrapper = W.QWidget()
        stack = W.QVBoxLayout(wrapper)
        for name in ("first", "second", "third"):
            axis = Axis("")
            axis.setObjectName(name)
            stack.addWidget(axis)
        render = renderer_for_callback(scope["ENTRIES"]["rowProbe"], {
            "Configuration": {"Layout": "stack"}, "AxisIds": ["first", "second", "third"],
        })
        first, second, third = wrapper.findChildren(Axis)
        commit = render(wrapper, 1, 1)
        assert not second.isHidden()
        commit()
        assert second.isHidden() and not third.isHidden() and stack.stretch(0) == 2
        stack.setGeometry(C.QRect(0, 0, 300, 720))
        assert first.height() > third.height()
        assert not first.toolbar.isHidden() and first.toolbar.parent() is first
        initial_bounds = first.plot_view.viewport
        actions = first.toolbar.menu().actions()
        assert [action.text() for action in actions] == [
            "Zoom in", "Zoom out", "Restore view", "Pan", "Data tips", "Export plot…"]
        zoom_in, zoom_out, reset = actions[:3]
        zoom_in.trigger()
        assert first.plot_view.viewport != initial_bounds
        assert first.plot_view.viewport[:2] == third.plot_view.viewport[:2]
        zoom_out.trigger()
        np.testing.assert_allclose(first.plot_view.viewport, initial_bounds)
        zoom_in.trigger()
        reset.trigger()
        np.testing.assert_allclose(first.plot_view.viewport, initial_bounds)
        np.testing.assert_allclose(third.plot_view.viewport[:2], initial_bounds[:2])
        try:
            render(wrapper, 2, 2)
        except Unsupported as error:
            assert "covered axis" in str(error)
        else:
            raise AssertionError("Overlapping visible axes were accepted")
        assert second.isHidden() and stack.stretch(0) == 2
        render(wrapper, 0, 3)()
        assert not second.isHidden() and stack.stretch(0) == 0
        assert first.toolbar.isHidden()
        assert not second.toolbar.isHidden() and not third.toolbar.isHidden()
        stack.setGeometry(C.QRect(0, 0, 300, 720))
        assert abs(first.height() - third.height()) <= 1
        wrapper.close()
    print("PASS compiled stacked axes row span, linked toolbar zoom and reset, invalid overlap and layout restoration")


verify_stacked_axes_layout()


panel = W.QWidget()
horizontal = W.QHBoxLayout(panel)
flexible, scale = Axis(""), Axis("")
add_layout_column(horizontal, flexible, "1x")
add_layout_column(horizontal, scale, 70)
horizontal.setGeometry(C.QRect(0, 0, 800, 400))
assert scale.width() == 70 and flexible.width() > 600
scale_spec = PlotSpec("", y_label="deg C", y_ticks=(27, 30, 32),
                     y_tick_labels=("27.0", "30.0", "32.0"))
scale_view = PlotView.prepare(None, scale_spec, None)
assert scale_view.plot_area(scale.rect(), scale.fontMetrics()).width() >= 12
panel.close()
print("PASS Qt flexible and fixed plot columns preserve room for a narrow temperature scale")
with TemporaryDirectory(prefix="LabKit nested axis geometry ") as folder:
    root = Path(folder)
    (root / "pixelProbe.m").write_text("""function [local, recursive] = pixelProbe(ax)
assert(isa(ax,"matlab.ui.control.UIAxes") && isa(ax,"matlab.graphics.axis.Axes"));
local = getpixelposition(ax,false);
recursive = getpixelposition(ax,true);
end
""", encoding="utf-8")
    code, _ = link(["pixelProbe"], [root])
geometry_scope = {}
exec(code, geometry_scope)
window = W.QWidget()
window.resize(500, 400)
panel = W.QWidget(window)
panel.setGeometry(30, 40, 420, 310)
axis_widget = Axis("")
axis_widget.setParent(panel)
axis_widget.setMinimumSize(0, 0)
axis_widget.setGeometry(16, 187, 200, 100)
staged_axis = GraphicsAxis(geometry=plot_geometry(ref(axis_widget)))
local, recursive = geometry_scope["ENTRIES"]["pixelProbe"](staged_axis, _m_nargout=2)
np.testing.assert_array_equal(local, [17, 24, 200, 100])
np.testing.assert_array_equal(recursive, [47, 74, 200, 100])
panel.move(42, 57)
next_local, next_recursive = geometry_scope["ENTRIES"]["pixelProbe"](staged_axis, _m_nargout=2)
np.testing.assert_array_equal(next_local, local)
np.testing.assert_array_equal(next_recursive, [59, 57, 200, 100])
window.close()
print("PASS nested graphics pixel positions use live parent and window coordinates")


with TemporaryDirectory(prefix="LabKit graphics root ") as folder:
    root = Path(folder)
    probe = root / "rootProbe.m"
    probe.write_text(
        "function [visibility,dpi,fonts,fontsWithParens] = rootProbe()\n"
        "visibility = get(groot,'defaultFigureVisible');\n"
        'dpi = get(groot,"ScreenPixelsPerInch");\n'
        'fonts = listfonts;\nfontsWithParens = listfonts();\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["rootProbe"], [root])
    root_scope = {}
    exec(code, root_scope)
    visibility, dpi, fonts, explicit_fonts = root_scope["ENTRIES"]["rootProbe"](_m_nargout=4)
    assert visibility == ("off" if application.platformName() in ("offscreen", "minimal") else "on")
    assert np.isfinite(dpi) and dpi > 0 and dpi == application.primaryScreen().logicalDotsPerInch()
    assert fonts == explicit_fonts and fonts.shape == (len(fonts), 1)
    assert fonts and set(fonts) == set(G.QFontDatabase.families())
    probe.write_text(
        "function out = rootProbe()\nout = listfonts;\nend\n"
        "function out = listfonts()\nout = 7;\nend\n", encoding="utf-8")
    code, _ = link(["rootProbe"], [root])
    root_scope = {}
    exec(code, root_scope)
    assert root_scope["ENTRIES"]["rootProbe"]() == 7
    probe.write_text("function value = rootProbe(name)\nvalue = get(groot,name);\nend\n", encoding="utf-8")
    try:
        link(["rootProbe"], [root])
    except TranslationError as error:
        assert "rootProbe.m:2: semantic:" in str(error)
    else:
        raise AssertionError("Accepted a dynamic graphics root property")
print("PASS compiled graphics root properties, Qt font discovery and local function precedence")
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
repository = Path(__file__).resolve().parents[3]
entry = "emg_review.analysisRun.drawSpectrum"
spectrogram = "emg_review.analysisRun.drawTimeFrequency"
code, _ = link([entry, spectrogram], [repository / "apps/wearable/emg_review"])
exec(code, scope)
wrapper = W.QWidget()
spectrum = Axis("")
spectrum.setObjectName("main")
spectrum.setParent(wrapper)
prepare = renderer_for_callback(scope["ENTRIES"][entry], {"Configuration": {}, "AxisIds": ["main"]})
model = {"unit": "mV", "frequencyLimits": [10, 75],
         "result": {"frequency": [[0], [25], [50], [100]],
                    "density": [[9, 9], [0, 1], [.01, 100], [9, 9]]}}
prepare(wrapper, model, 1)()
spec = spectrum.plot_view.spec
assert spec.legend == ("Baseline", "Activity") and spec.legend_order == (0, 1)
assert spec.x_domain == (10, 75) and spec.y_label == "PSD (dB re 1 mV²/Hz)"
assert [line.x for line in spec.lines] == [(25, 50), (25, 50)]
np.testing.assert_allclose([line.y for line in spec.lines], [[10 * log10(float_info.min), -20], [0, 20]],
                           rtol=4 * np.finfo(float).eps, atol=0)
prepare = renderer_for_callback(scope["ENTRIES"][spectrogram], {"Configuration": {}, "AxisIds": ["main"]})
model["frequencyLimits"] = [0, 30]
for times, density, bounds in (
        ([2, 4], [[1, 2], [0, 100], [1e8, .001]], (1, 5)),
        (4, [[1], [100], [1e8]], (2, 6))):
    model["result"] = {"spectrogram": {"density": density, "time": times,
                                       "frequency": [[0], [25], [50]], "windowSeconds": 2}}
    prepare(wrapper, model, 2)()
    spec = spectrum.plot_view.spec
    assert spec.x_domain == bounds and spec.y_domain == (0, 30)
    assert spec.raster_domain == (*bounds, -12.5, 62.5) and not spec.reverse_y
    assert spec.colorbar.limits == (-40, 20) and (spec.raster.width(), spec.raster.height()) == (2, 3)
    assert spec.title.splitlines() == ["EMG spectrogram · 2 s Hann window", "Color shows PSD (dB re 1 mV²/Hz)"]
    assert spec.raster.pixelColor(1, 1) == G.QColor("white")
    if isinstance(times, int):
        assert all(spec.raster.pixelColor(0, row) == spec.raster.pixelColor(1, row) for row in range(3))
limits = scale_probe({"main": GraphicsAxis()}, False)
assert limits["xScale"] == "log"
np.testing.assert_allclose(limits["x"], [10**-.3, 10**3.3], rtol=1e-14, atol=0)
np.testing.assert_allclose(limits["y"], [10**-.4, 10**4.4], rtol=1e-14, atol=0)
assert scale_probe({"main": GraphicsAxis()}, True)["xScale"] == "linear"
prepare = renderer_for_callback(scale_probe, {"Configuration": {}, "AxisIds": ["main"]})
prepare(wrapper, False, 3)()
view = spectrum.plot_view
assert view.spec.log_x and view.spec.log_y
np.testing.assert_allclose(view.viewport, [-.3, 3.3, -.4, 4.4], rtol=0, atol=1e-14)
assert list(view.spec.segments(view.spec.lines[0])) == [[(0, 1), (1, 2)], [(2, 3), (3, 4)]]
prepare = renderer_for_callback(error_probe, {"Configuration": {}, "AxisIds": ["main"]})
prepare(wrapper, False, 4)()
view = spectrum.plot_view
errors, hidden = view.spec.lines
assert errors.cap_size == 8 and errors.appearance.style == "none"
assert not hidden.visible and len(errors.bars) == 7 and len(list(view.spec.bars(errors))) == 6
assert view.viewport == (0, log10(20), 1, 30)
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    view.paint(painter, image.rect())
finally:
    painter.end()
area = view.plot_area(image.rect())
x = round(area.left() + area.width() / log10(20))
y = round(area.bottom() - area.height() * 22 / 29)
assert any(image.pixelColor(x + 2, row) == G.QColor("red") for row in range(y - 1, y + 2))
prepare = renderer_for_callback(legend_probe, {"Configuration": {}, "AxisIds": ["main"]})
prepare(wrapper, False, 5)()
view = spectrum.plot_view
assert view.spec.legend == ("Red\nSeries", "Blue") and view.spec.legend_order == (1, 0)
assert view.spec.legend_location == "eastoutside" and not view.spec.legend_box
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    area = view.plot_area(image.rect(), painter.fontMetrics())
    view.paint(painter, image.rect())
finally:
    painter.end()
column = round(area.right() + 20)
pixels = [image.pixelColor(column, row) for row in range(round(area.top()), round(area.bottom()))]
assert G.QColor("red") in pixels and G.QColor("blue") in pixels
assert pixels.index(G.QColor("red")) < pixels.index(G.QColor("blue"))
legend_axis = GraphicsAxis()
legend_probe({"main": legend_axis}, True)
reversed_legend = staged_plot_spec(legend_axis)
assert reversed_legend.legend == ("Blue", "Red\nSeries") and reversed_legend.legend_order == (0, 1)
handle = legend_axis["Legend"]
handle["Visible"] = "off"
assert not staged_plot_spec(legend_axis).legend
graphics_delete(handle)
assert not legend_axis.legend and not legend_axis["Legend"].size

for location in ("northwestoutside", "southwestoutside", "northeastoutside", "southeastoutside"):
    corner_axis = GraphicsAxis()
    corner_legend_probe(corner_axis, location)
    corner_view = PlotView.prepare(None, staged_plot_spec(corner_axis), 1)
    assert corner_view.spec.legend_location == location and corner_view.spec.legend == ("Force (N)",)
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    try:
        area = corner_view.plot_area(image.rect(), painter.fontMetrics())
        with mock.patch.object(corner_view, "legend_box", wraps=corner_view.legend_box) as placement:
            corner_view.paint(painter, image.rect())
        box = corner_view.legend_box(*placement.call_args.args)
    finally:
        painter.end()
    if location.endswith("westoutside"):
        ruler_width = corner_view.y_tick_width(G.QFontMetricsF(G.QGuiApplication.font()),
                                               corner_view.display_ticks("y", image.rect())[1], 0)
        assert box.left() >= 0 and box.right() + ruler_width < area.left()
    else:
        assert area.right() < box.left() < box.right() <= image.width()
    if location.startswith("north"):
        assert box.top() == area.top()
    else:
        assert box.bottom() == area.bottom()
    samples = (image.pixelColor(x, y) for x in range(round(box.left()) + 5, round(box.left()) + 30)
               for y in range(round(box.top()), round(box.bottom())))
    assert any(color.red() > 200 and color.green() < 100 for color in samples), (location, box)
print("PASS translated outside corner legends reserve space and paint in the corresponding corner")

entry = "eis.overlayPlot.plotOverlay"
nyquist_fit = "eis.overlayPlot.fitNyquistViewport"
code, _ = link([entry, nyquist_fit], [repository / "apps/electrochem/eis"])
exec(code, scope)
axis = GraphicsAxis()
item = dict(name=Text("Synthetic dual axis impedance trace"), freq_Hz=np.array([[10.], [100.]]),
            Zreal_ohm=np.array([[1.], [10.]]), negZimag_ohm=np.array([[2.], [5.]]))
token = GRAPHICS_PALETTE.set(np.array([[1., 0., 0.]]))
try:
    scope["ENTRIES"][entry](axis, item, dict(overviewTitle=Text("Nyquist")))
finally:
    GRAPHICS_PALETTE.reset(token)
assert axis.legend == ("Synthetic dual axis \nimpedance trace",)
assert axis.legend_handles == tuple(axis.vectors) and axis.legend_location == "eastoutside" and not axis.legend_box
def nyquist_renderer(axes, model):
    axis = axes["main"]
    scope["ENTRIES"][entry](axis, model, dict(overviewTitle=Text("Nyquist"), impedanceUnit=Text("Ω")))
    scope["ENTRIES"][nyquist_fit](axis, _m_nargout=0)


prepare = renderer_for_callback(nyquist_renderer, {"Configuration": {}, "AxisIds": ["main"]}, [[1, 0, 0]])
spectrum.resize(600, 250)
prepare(wrapper, item, 6)()
view = spectrum.plot_view
assert view.size_changed is not None
for width, height in ((600, 250), (360, 500), (680, 300)):
    old_size = spectrum.size()
    spectrum.resize(width, height)
    C.QCoreApplication.sendEvent(spectrum, G.QResizeEvent(spectrum.size(), old_size))
    area = view.available_area(spectrum.rect(), spectrum.fontMetrics())
    left, right, bottom, top = view.viewport
    assert left <= 1 < 10 <= right and bottom <= 2 < 5 <= top, (view.viewport, view.spec.lines)
    np.testing.assert_allclose((right-left)/(top-bottom), area.width()/area.height(), rtol=.002, atol=0)
print("PASS compiled plot styles, logarithmic limits, capped error bars, outside legend, scoped graphics cleanup, Nyquist resize, marker paint, EMG spectrum and EMG spectrogram")


def color_order_probe(axes, _model):
    axis = axes["main"]
    axis.held = True
    graphics_plot(axis, [0, 1], [0, 1], "Color", [.4, .4, .4])
    graphics_plot(axis, [0, 1], [1, 2])
    graphics_plot(axis, [0, 1], [2, 3])


palette = [[.1, .2, .3], [.5, .6, .7]]
prepare = renderer_for_callback(color_order_probe, {"Configuration": {}, "AxisIds": ["main"]}, palette)
prepare(wrapper, None, 7)()
assert [line.color for line in spectrum.plot_view.spec.lines] == [(.4, .4, .4), (.5, .6, .7), (.1, .2, .3)]
print("PASS rendered lines use the declared color order and keep explicitly selected colors")


with TemporaryDirectory(prefix="LabKit axis resize callback ") as folder:
    root = Path(folder)
    (root / "resizeProbe.m").write_text("""function resizeProbe(axesById, enabled)
a = axesById.main;
plot(a,[0 1],[1 2]);
if enabled
    a.SizeChangedFcn = @(src, ~) resizeTitle(src);
else
    a.SizeChangedFcn = [];
end
end

function resizeTitle(a)
p = getpixelposition(a,true);
assert(a.XLimMode == "manual");
a.Title.String = string(p(3));
end
""", encoding="utf-8")
    code, _ = link(["resizeProbe"], [root])
resize_scope = {}
exec(code, resize_scope)
prepare = renderer_for_callback(resize_scope["ENTRIES"]["resizeProbe"],
                                {"Configuration": {}, "AxisIds": ["main"]})
prepare(wrapper, True, 7)()
view = spectrum.plot_view
view.viewport = (.2, .8, 1.1, 1.9)
old_size = spectrum.size()
spectrum.resize(510, 360)
C.QCoreApplication.sendEvent(spectrum, G.QResizeEvent(spectrum.size(), old_size))
assert view.spec.title == "510" and view.viewport == (.2, .8, 1.1, 1.9)
prepare(wrapper, False, 8)()
assert spectrum.plot_view.size_changed is None
print("PASS axis resize callback receives its live source, retains zoom and clears on replacement")


entry = "nerve_response_analysis.analysisRun.drawPreview"
code, _ = link([entry], [repository / "apps/neurophysiology/nerve_response_analysis"])
exec(code, scope)
prepare = renderer_for_callback(scope["ENTRIES"][entry], {"Configuration": {}, "AxisIds": ["main"]})
analysis = {"events": Table(sampleIndex=np.array([1, 2])),
            "issues": Table(severity=np.array(["warning", "error", "warning"]))}
for mode, labels, counts in (("Counts", ("Events", "Trains", "Metrics", "Issues"), (2, 0, 0, 3)),
                              ("Issues", ("warning", "error"), (2, 1))):
    prepare(wrapper, {"analysis": analysis, "previewMode": Text(mode)}, mode)()
    view = spectrum.plot_view
    bars, = view.spec.paint_order
    assert view.spec.x_tick_labels == labels and bars.y == counts
    # Native MATLAB leaves category margins around the outer bars and starts the numeric ruler at zero.
    np.testing.assert_allclose(view.viewport, [-.2, len(counts) + 1.2, 0, max(counts)])
    rectangles = list(bars.rectangles())
    assert [bounds for bounds, _, _ in rectangles] == [
        (index - .4, index + .4, 0, count) for index, count in enumerate(counts, start=1)
    ]
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    try:
        view.paint(painter, image.rect())
    finally:
        painter.end()
    area = view.plot_area(image.rect())
    left, right, bottom, top = view.viewport
    x = round(area.left() + area.width() * (1 - left) / (right - left))
    y = round(area.bottom() - area.height() * (1 - bottom) / (top - bottom))
    _, first_color, _ = rectangles[0]
    assert image.pixelColor(x, y).rgba() == G.QColor.fromRgbF(*first_color).rgba()
wrapper.close()
print("PASS actual compiled Nerve Response Analysis counts and issues bars")

with TemporaryDirectory(prefix="LabKit staged children ") as folder:
    source = Path(folder, "childProbe.m")
    source.write_text("""function found = childProbe(ax)
hold(ax,'on');
plot(ax,[0 1],[0 1],'HandleVisibility','off');
text(ax,.5,.5,'synthetic');
children = allchild(ax);
plot(ax,[0 1],[1 0],'.-','DisplayName','visible');
legend(ax,'Location','best');
found = numel(children);
for k=1:found
    if isprop(children(k),'HitTest')
        children(k).HitTest = 'off';
        children(k).PickableParts = 'none';
    end
end
end
""", encoding="utf-8")
    code, _ = link(["childProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    assert scope["ENTRIES"]["childProbe"](axis) == 2
    assert len(axis.vectors) == 2 and len(axis.annotations) == 1
    assert axis.vectors[-1].appearance.marker == "." and axis.vectors[-1].appearance.style == "-"
    assert axis.legend == ("visible",) and axis.legend_handles == (axis.vectors[-1],)

with TemporaryDirectory(prefix="LabKit scatter ") as folder:
    source = Path(folder, "scatterProbe.m")
    source.write_text("""function h = scatterProbe(ax)
hold(ax,'on');
bar(ax,[.25 .75],[.75 .75],.5,FaceColor=[1 1 1]);
scatter(ax,[.25 .75],[.5 .5],36,[1 0 0],'filled', ...
    MarkerFaceAlpha=.5,MarkerEdgeColor=[0 0 0],MarkerEdgeAlpha=.75,LineWidth=.6,HitTest='off');
h = scatter(ax,[.25 .75],[.25 .25],DisplayName='Reference');
end
""", encoding="utf-8")
    code, _ = link(["scatterProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    outline = scope["ENTRIES"]["scatterProbe"](axis)
    scatter, = axis.vectors[:-1]
    assert axis.paint_order[-2] is scatter and outline is axis.vectors[-1]
    assert outline.kind == "scatter" and outline.display_name == "Reference"
    assert outline.appearance.marker_face is None and outline.appearance.marker_size == 6
    assert outline.appearance.marker_edge == (*outline.color, 1)
    assert graphics_find(axis, "Type", "scatter") == [outline, scatter]
    assert scatter.x == [.25, .75] and scatter.y == [.5, .5]
    assert scatter.width == .6 and scatter.appearance.marker_size == 6
    assert scatter.appearance.marker_face == (1, 0, 0, .5)
    assert scatter.appearance.marker_edge == (0, 0, 0, .75)
    assert scatter.appearance.style == "none"
    line = Line.from_vectors(scatter.x, scatter.y, color=scatter.color,
                             width=scatter.width, appearance=scatter.appearance)
    view = PlotView(PlotSpec("", lines=(line,)), None, (0, 1, 0, 1))
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    try:
        view.paint(painter, image.rect())
    finally:
        painter.end()
    area = view.plot_area(image.rect())
    center = image.pixelColor(round(area.left() + .25 * area.width()), round(area.center().y()))
    assert center.red() == 255 and 126 <= center.green() == center.blue() <= 129
print("PASS compiled scatter coordinates, marker alpha, paint and draw order")

with TemporaryDirectory(prefix="LabKit axis labels ") as folder:
    source = Path(folder, "labelProbe.m")
    source.write_text("""function labelProbe(ax, size)
ylabel(ax,'Response','FontSize',size);
xlabel(ax,'Time',Interpreter='none',FontSize=size);
title(ax,'Measurement',FontSize=size);
end
""", encoding="utf-8")
    code, _ = link(["labelProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axes = [GraphicsAxis(), GraphicsAxis()]
    for axis, size in zip(axes, (12, 24), strict=True):
        scope["ENTRIES"]["labelProbe"](axis, size)
    ink_counts = []
    areas = []
    for axis in axes:
        spec = staged_plot_spec(axis)
        view = PlotView(spec, None, (0, 1, 0, 1))
        image.fill(G.QColor("white"))
        with G.QPainter(image) as painter:
            areas.append(view.plot_area(image.rect(), painter.fontMetrics()))
            view.paint(painter, image.rect())
        ink_counts.append(sum(image.pixelColor(x, y) != G.QColor("white")
                              for x in range(5, 45) for y in range(60, 180)))
    assert areas[1].left() > areas[0].left() and areas[1].bottom() < areas[0].bottom()
    assert areas[1].top() > areas[0].top()
    assert ink_counts[1] > ink_counts[0] > 0
print("PASS compiled axes label FontSize changes rendered label ink and plot margins")

with TemporaryDirectory(prefix="LabKit boxchart ") as folder:
    source = Path(folder, "boxProbe.m")
    source.write_text("""function h = boxProbe(ax, marker)
h = boxchart(ax,ones(1,11),[0:8 50 NaN],BoxWidth=.4,BoxFaceColor=[0 0 1], ...
    BoxFaceAlpha=.6,BoxMedianLineColor=[1 0 0],MarkerStyle=marker,HitTest='off',DisplayName='Samples');
end
""", encoding="utf-8")
    code, _ = link(["boxProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    draw_box = scope["ENTRIES"]["boxProbe"]
    chart = draw_box(axis, "o")
    assert axis["Children"] == [chart] and chart["DisplayName"] == "Samples"
    assert graphics_find(axis, "Type", "boxchart") == [chart]
    patch, border, median, whiskers, outlier = chart.parts
    assert patch.alpha == .6 and patch.color == (0, 0, 1)
    assert border.y == [2, 2, 7, 7, 2] and median.y == [4.5, 4.5]
    assert min(whiskers.y) == 0 and max(whiskers.y) == 8
    assert outlier.y == [50] and outlier.appearance.marker == "o"
    chart = draw_box(axis, "none")
    assert len(chart.parts) == 4
    view = PlotView(staged_plot_spec(axis), None, (.5, 1.5, 0, 9))
    image.fill(G.QColor("white"))
    with G.QPainter(image) as painter:
        view.paint(painter, image.rect())
    area = view.plot_area(image.rect())
    pixel = image.pixelColor(round(area.center().x()), round(area.bottom() - 3 * area.height() / 9))
    assert pixel.blue() == 255 and pixel.red() == pixel.green() < 200
    destination = GraphicsAxis()
    replica = copy_graphics_object(chart, destination)
    assert destination["Children"] == [replica] and len(destination.vectors) == 3
    graphics_delete(chart)
    assert not axis["Children"] and not axis.vectors and destination["Children"] == [replica]
print("PASS boxchart quartiles, median, whiskers, optional outliers and painted fill")

with TemporaryDirectory(prefix="LabKit axes listeners ") as folder:
    source = Path(folder, "listenerProbe.m")
    source.write_text("""function listenerProbe(axesById, enabled)
ax = axesById.main;
ax.YLim = [0 10];
listener = addlistener(ax,"YLim","PostSet",@(~,event) enforce(event.AffectedObject));
setappdata(ax,"fixtureListener",listener);
if ~enabled
    delete(getappdata(ax,"fixtureListener"));
    rmappdata(ax,"fixtureListener");
    assert(~isvalid(listener) && ~isappdata(ax,"fixtureListener"));
end
ax.YLim = [-2 10];
end

function enforce(ax)
bounds = ax.YLim;
if bounds(1) ~= 0
    ax.YLim = [0 max(bounds(2), eps)];
end
end
""", encoding="utf-8")
    code, _ = link(["listenerProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    prepare = renderer_for_callback(scope["ENTRIES"]["listenerProbe"], {"Configuration": {}, "AxisIds": ["main"]})
    wrapper = W.QWidget()
    axis = Axis("")
    axis.setObjectName("main")
    axis.setParent(wrapper)
    prepare(wrapper, True, 1)()
    assert axis.plot_view.viewport[2:] == (0, 10)
    axis.plot_view.zoom(.5, .5, 2)
    assert axis.plot_view.viewport[2] == 0 and axis.plot_view.viewport[3] < 10
    prepare(wrapper, False, 2)()
    assert axis.plot_view.viewport[2:] == (-2, 10)
    axis.plot_view.zoom(.5, .5, 2)
    assert axis.plot_view.viewport[2] > -2 and axis.plot_view.viewport[2] != 0
    wrapper.close()
print("PASS axis limit PostSet, Qt zoom, listener deletion and app data cleanup")

with TemporaryDirectory(prefix="LabKit bracket ") as folder:
    source = Path(folder, "bracketProbe.m")
    source.write_text("""function bracketProbe(ax)
plot(ax,[1 2],[1 2]);
line(ax,[1 1 2 2],[3 4 4 3],'Color','black','LineWidth',1.2, ...
    'HandleVisibility','off','HitTest','off');
text(ax,1.5,4.1,'*',HorizontalAlignment='center',VerticalAlignment='bottom',FontSize=16,FontWeight='bold');
end
""", encoding="utf-8")
    code, _ = link(["bracketProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    scope["ENTRIES"]["bracketProbe"](axis)
    original, bracket, label = axis.paint_order
    assert original.y == [1, 2] and bracket.x == [1, 1, 2, 2] and bracket.y == [3, 4, 4, 3]
    assert not axis.held and axis.line_width == original.width and not bracket.handle_visible
    assert label.message == "*" and label.font_size == 16 and label.bold
    view = PlotView(staged_plot_spec(axis), None, (0, 3, 0, 5))
    area = view.plot_area(image.rect())
    center = round(area.center().x())
    for phase in (0., .25, .5, .75):
        image.fill(G.QColor("white"))
        with G.QPainter(image) as painter:
            painter.translate(0, phase)
            view.paint(painter, image.rect())
        bracket_y = round(area.bottom() - .8 * area.height() + phase)
        # A 1.2 pt stroke can cover several pixels without any of them
        # becoming entirely black. Count ink at the expected stroke.
        beam = [image.pixelColor(center, row) for row in range(bracket_y - 1, bracket_y + 2)]
        assert all(pixel.red() == pixel.green() == pixel.blue() for pixel in beam)
        assert sum(1 - pixel.redF() for pixel in beam) >= 1., (phase, beam)
        assert any(image.pixelColor(x, y) != G.QColor("white")
                   for x in range(center - 5, center + 6) for y in range(bracket_y - 25, bracket_y - 6))
    axis["Visible"] = "off"
    assert not staged_plot_spec(axis).axes_visible
    axis["Visible"] = "on"
    assert staged_plot_spec(axis).axes_visible
print("PASS line overlays preserve existing plots and paint bold sized bracket labels")
with TemporaryDirectory(prefix="LabKit annotation ") as folder:
    root = Path(folder)
    (root / "annotationProbe.m").write_text("""function annotationProbe(ax, family)
    ax.FontName = family;
    ax.FontSize = 17;
    text(ax,.5,.5,'Rotated',Units="normalized",HorizontalAlignment="center", ...
        Rotation=90,FontName=ax.FontName,FontSize=ax.FontSize,Color=[1 0 0]);
    text(ax,-.02,.5,'Visible',Units="normalized",HorizontalAlignment="right", ...
        Clipping="off",Color=[1 0 1]);
    text(ax,-.02,.5,'Clipped',Units="normalized",HorizontalAlignment="right", ...
        Clipping="on",Color=[0 1 0]);
end
""", encoding="utf-8")
    code, _ = link(["annotationProbe"], [root])
scope = {}
exec(code, scope)
axis = GraphicsAxis()
scope["ENTRIES"]["annotationProbe"](axis, fonts[0])
note = axis.annotations[0]
assert (note.font_name, note.font_size, note.rotation) == (fonts[0], 17, 90)
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
image = G.QImage(360, 240, G.QImage.Format.Format_RGB32)
image.fill(G.QColor("white"))
painter = G.QPainter(image)
try:
    view.paint(painter, image.rect())
finally:
    painter.end()
area = view.plot_area(image.rect())
red = []
magenta = []
green = []
for y in range(round(area.center().y()) - 45, round(area.center().y()) + 46):
    for x in range(round(area.center().x()) + 20):
        color = image.pixelColor(x, y)
        if color.red() > 220 and color.green() < 40:
            (magenta if color.blue() > 200 else red).append((x, y))
        elif color.green() > 220 and color.red() < 40 and color.blue() < 40:
            green.append((x, y))
xs, ys = zip(*red, strict=True)
assert max(ys) - min(ys) > 2 * (max(xs) - min(xs))
assert magenta and all(x < area.left() for x, _ in magenta) and not green
print("PASS compiled rotated text, axes font properties and per-label clipping")

axis["Title"]["FontName"] = fonts[0]
axis["Title"]["FontWeight"] = "bold"
axis["Title"]["FontSize"] = 19
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
painter = G.QPainter(image)
try:
    view.label_font(painter, "title")
    assert painter.font().family() == fonts[0]
    assert painter.font().bold() and painter.font().pixelSize() == 19
finally:
    painter.end()
print("PASS staged title font family and weight reach the Qt painter")


def verify_named_title_style():
    with TemporaryDirectory(prefix="LabKit title style ") as folder:
        source = Path(folder, "titleProbe.m")
        source.write_text(
            """function titleProbe(ax,alignment,position)
    title(ax,"Signal chain",FontWeight="bold",FontSize=16,HorizontalAlignment=alignment);
    if nargin == 3
        ax.Title.Units = "normalized";
        ax.Title.Position = position;
    end
    end
    """, encoding="utf-8",
        )
        code, _ = link(["titleProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    target = GraphicsAxis()
    def ink_bounds():
        view = PlotView(staged_plot_spec(target), None, (0, 1, 0, 1))
        image = G.QImage(420, 240, G.QImage.Format.Format_RGB32)
        image.fill(G.QColor("white"))
        painter = G.QPainter(image)
        try:
            plot_area = view.plot_area(image.rect(), painter.fontMetrics())
            view.paint(painter, image.rect())
        finally:
            painter.end()
        ink = [(x, y) for y in range(int(plot_area.top()) - 1)
               for x in range(int(plot_area.left()), image.width())
               if image.pixelColor(x, y).red() < 128]
        assert ink
        return min(x for x, _ in ink), max(y for _, y in ink)

    coordinates = []
    for alignment in ("left", "center", "right"):
        scope["ENTRIES"]["titleProbe"](target, alignment)
        label = target["Title"]
        assert label["HorizontalAlignment"] == alignment
        assert label["FontWeight"] == "bold" and label["FontSize"] == 16
        coordinates.append(ink_bounds()[0])
    assert coordinates[0] < coordinates[1] < coordinates[2]

    position = np.array([.25, 1.02, 0])
    scope["ENTRIES"]["titleProbe"](target, "left", position)
    assert target["Title"]["Units"] == "normalized"
    np.testing.assert_array_equal(target["Title"]["Position"], position)
    shifted_x, shifted_y = ink_bounds()
    assert shifted_x > coordinates[0]
    target["Title"]["Position"] = [.25, 1.08, 0]
    assert ink_bounds()[1] < shifted_y
    try:
        target["Title"]["Position"] = [0, 1, 1]
    except NumericalError as error:
        assert "2-D label position" in str(error)
    else:
        raise AssertionError("Accepted a 3-D normalized title position")
    print("PASS compiled title style, horizontal alignment and normalized placement in Qt")


verify_named_title_style()


with TemporaryDirectory(prefix="LabKit tick label mode ") as folder:
    source = Path(folder, "ticksProbe.m")
    source.write_text(
        """function ticksProbe(ax,automatic)
    xlim(ax,[0 2]);
    ax.XTick = [0 1 2];
    ax.XTickLabel = [];
    if automatic
        ax.XTickLabelMode = "auto";
    end
    end
    """, encoding="utf-8",
    )
    tick_code, _ = link(["ticksProbe"], [source.parent])
tick_scope = {}
exec(tick_code, tick_scope)
tick_axis = GraphicsAxis()
tick_scope["ENTRIES"]["ticksProbe"](tick_axis, False)
assert tick_axis["XTickLabelMode"] == "manual"
assert staged_plot_spec(tick_axis).x_ticks == (0, 1, 2)
assert not staged_plot_spec(tick_axis).x_tick_labels
tick_scope["ENTRIES"]["ticksProbe"](tick_axis, True)
assert tick_axis["XTickLabelMode"] == "auto"
assert staged_plot_spec(tick_axis).x_ticks == (0, 1, 2)
assert staged_plot_spec(tick_axis).x_tick_labels == ("0", "1", "2")
print("PASS compiled tick labels clear and restore independently of tick positions")

with TemporaryDirectory(prefix="LabKit empty axes ") as folder:
    source = Path(folder, "emptyAxesProbe.m")
    source.write_text(
        """function emptyAxesProbe(ax)
    labkit.app.plot.showMessage(ax, "No recording", Title="Preview");
    end
    """, encoding="utf-8",
    )
    message_code, _ = link(["emptyAxesProbe"], [source.parent])
message_scope = {}
exec(message_code, message_scope)
empty_axis = GraphicsAxis()
assert staged_plot_spec(empty_axis).x_ticks and staged_plot_spec(empty_axis).y_ticks
message_scope["ENTRIES"]["emptyAxesProbe"](empty_axis)
message_plot = staged_plot_spec(empty_axis)
assert message_plot.title == "Preview"
assert not message_plot.x_ticks and not message_plot.y_ticks
empty_axis["XTickMode"] = "auto"
empty_axis["YTickMode"] = "auto"
assert staged_plot_spec(empty_axis).x_ticks and staged_plot_spec(empty_axis).y_ticks
print("PASS compiled empty-state message clears automatic ticks and supports restoring them")

auto_axis = GraphicsAxis(x_bounds=(0, 10), y_bounds=(-2, 3))
auto_spec = staged_plot_spec(auto_axis)
view = PlotView.prepare(None, auto_spec, 1)
before_x, before_y = view.display_ticks("x"), view.display_ticks("y")
compact = C.QRect(0, 0, 1100, 155)
expanded = C.QRect(0, 0, 1100, 450)
assert len(view.display_ticks("y", compact)[0]) < len(view.display_ticks("y", expanded)[0])
assert view.display_ticks("x", compact) == view.display_ticks("x", expanded)
assert before_x[1] == tuple(str(value) for value in range(11))
assert before_y[1] == ("-2", "-1", "0", "1", "2", "3")
view.zoom(.5, .5, 2)
left, right, bottom, top = view.viewport
for name, limits, original in (("x", (left, right), before_x), ("y", (bottom, top), before_y)):
    ticks, labels = view.display_ticks(name)
    assert len(ticks) > 1 and ticks != original[0]
    assert all(limits[0] <= tick <= limits[1] for tick in ticks)
    assert len(set(labels)) == len(ticks)
auto_axis["XTick"] = [0, 5, 10]
auto_axis["YTick"] = []
manual_view = PlotView.prepare(view, staged_plot_spec(auto_axis), 1)
assert manual_view.display_ticks("x")[0] == (0, 5, 10)
assert manual_view.display_ticks("y") == ((), ())
logarithmic_axis = GraphicsAxis()
logarithmic_axis["XScale"] = "log"
logarithmic_view = PlotView.prepare(None, staged_plot_spec(logarithmic_axis), None)
assert logarithmic_view.viewport[:2] == (-1, 0)
assert logarithmic_view.display_ticks("x") == ((-1, 0), ("10⁻¹", "10⁰"))
logarithmic_axis["XLim"] = [.01, 100]
logarithmic_view = PlotView.prepare(None, staged_plot_spec(logarithmic_axis), None)
assert logarithmic_view.display_ticks("x")[0] == (-2, -1, 0, 1, 2)
logarithmic_view.zoom(.5, .5, 2)
assert logarithmic_view.display_ticks("x")[0] == (-1, 0, 1)
logarithmic_axis["XTick"] = [.01, .1, 1, 10, 100]
logarithmic_axis["XTickLabel"] = np.array(["a", "b", "c", "d", "e"])
manual_log = PlotView.prepare(None, staged_plot_spec(logarithmic_axis), None)
assert manual_log.display_ticks("x") == ((-2, -1, 0, 1, 2), ("a", "b", "c", "d", "e"))
print("PASS linear and logarithmic ticks follow zoom while manual and hidden ticks retain App settings")




root = Path(__file__).resolve().parents[3] / "apps" / "wearable" / "ecg_print"
entry = "ecg_print.analysisRun.drawResults"
link_entry = "ecg_print.analysisRun.linkTimeAxes"
code, _ = link([entry, link_entry], [root])
scope = {}
exec(code, scope)
first, second = GraphicsAxis(x_bounds=(1, 3)), GraphicsAxis(x_bounds=(2, 4))
group = GraphicsHandles([first, second], column=False)
link_time = scope["ENTRIES"][link_entry]
link_time(group, True)
assert first.x_bounds == second.x_bounds == (1, 4)
first["XLim"] = [2, 3]
assert second.x_bounds == (2, 3)
link_time(group, False)
first["XLim"] = [1, 2]
assert second.x_bounds == (2, 3)
names = ("wave", "noise", "peak", "ratio")
wrapper = W.QWidget()
axes = {name: Axis("") for name in names}
for name, axis in axes.items():
    axis.setObjectName(name)
    axis.setParent(wrapper)
prepare = renderer_for_callback(scope["ENTRIES"][entry], {"Configuration": {}, "AxisIds": names})
time = np.array([1., 2., 3.])
amplitude = np.array([-1., 2., -.5])
model = {"showRecording": False, "time": time, "ecg": amplitude, "peakTime": time[1:2],
         "peakValues": amplitude[1:2], "unit": "mV", "beats": np.empty(0)}
prepare(wrapper, model, 1)()
views = {name: axis.plot_view for name, axis in axes.items()}
assert {view.viewport[:2] for view in views.values()} == {(1, 3)}
assert views["wave"].viewport[2:] == (-1.15, 2.15)
original_y = {name: view.viewport[2:] for name, view in views.items()}
views["wave"].zoom(.5, .5, 1)
assert views["wave"].viewport[:2] != (1, 3)
assert len({view.viewport[:2] for view in views.values()}) == 1
assert all(view.viewport[2:] == original_y[name] for name, view in views.items() if name != "wave")
prepare(wrapper, model, 1)()
assert all(axis.plot_view.viewport[:2] == views["wave"].viewport[:2] for axis in axes.values())
model["showRecording"] = True
model["recording"] = {"time": time, "values": amplitude, "range": np.array([1, 3]), "unit": "mV"}
prepare(wrapper, model, 2)()
noise_bounds = axes["noise"].plot_view.viewport
axes["wave"].plot_view.zoom(.5, .5, 1)
assert axes["noise"].plot_view.viewport == noise_bounds
wrapper.close()
print("PASS compiled ECG time axes link, zoom together, keep independent y bounds and unlink on recording view")


with TemporaryDirectory(prefix="LabKit linked plot dimensions ") as folder:
    source = Path(folder, "linkedDimensionsProbe.m")
    source.write_text(
        """function linkedDimensionsProbe(axes, mode)
a = axes.first; b = axes.second;
plot(a,[0 2],[-2 2]); plot(b,[1 4],[-4 3]);
a.XLim = [0 2]; b.XLim = [1 4];
a.YLim = [-2 2]; b.YLim = [-4 3];
linkaxes([a b],mode);
end
""", encoding="utf-8")
    code, _ = link(["linkedDimensionsProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    callback = scope["ENTRIES"]["linkedDimensionsProbe"]
    wrapper = W.QWidget()
    first, second = (Axis("") for _ in range(2))
    first.setParent(wrapper)
    second.setParent(wrapper)
    first.setObjectName("first")
    second.setObjectName("second")
    prepare = renderer_for_callback(callback, {"Configuration": {}, "AxisIds": ["first", "second"]})
    try:
        for revision, mode in enumerate(("y", "xy", "off"), 1):
            prepare(wrapper, mode, revision)()
            first_view, second_view = first.plot_view, second.plot_view
            assert (first_view.viewport[:2] == second_view.viewport[:2]) == (mode == "xy")
            assert (first_view.viewport[2:] == second_view.viewport[2:]) == (mode != "off")
            first_view.zoom(.5, .5, 1)
            assert (first_view.viewport[:2] == second_view.viewport[:2]) == (mode == "xy")
            assert (first_view.viewport[2:] == second_view.viewport[2:]) == (mode != "off")
    finally:
        wrapper.close()
print("PASS compiled Y and XY linking, independent X zoom and unlinking")


entry = "ecg_print.analysisRun.drawMorphology"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
names = ("selected", "noise", "all")
wrapper = W.QWidget()
axes = {name: Axis("") for name in names}
for name, axis in axes.items():
    axis.setObjectName(name)
    axis.setParent(wrapper)
    axis.resize(500, 300)
prepare = renderer_for_callback(scope["ENTRIES"][entry], {"Configuration": {}, "AxisIds": names}, PALETTE)
time = np.array([-.1, 0, .1])
beat = np.array([-1., 2., 1.])
model = {"unit": "mV", "time": time, "beats": beat.reshape(1, 3), "beatNumbers": np.array([7]),
         "template": beat * .75, "window": 2, "windowCount": 2,
         "noiseBeats": StructVector([{"time": time, "values": beat, "beat": 7, "sourceWindow": 5}]),
         "templates": StructVector([{"time": time, "values": beat, "window": 2}])}
prepare(wrapper, model, 1)()
for name, labels in {"selected": ["Beat: 7"], "noise": ["Beat: 7", "SNR window: 5"],
                     "all": ["Window: 2"]}.items():
    axis = axes[name]
    view = axis.plot_view
    area = view.plot_area(axis.rect(), axis.fontMetrics())
    pixel = view.point_position(area, 0, 2).toPoint()
    event = G.QHelpEvent(C.QEvent.Type.ToolTip, pixel, pixel)
    with mock.patch.object(W.QToolTip, "showText") as tooltip:
        application.sendEvent(axis, event)
        tooltip.assert_called_once_with(pixel, "<qt>" + "<br>".join(["X: 0", "Y: 2", *labels]) + "</qt>", axis)
    assert not view.data_tip(axis.rect(), axis.fontMetrics(), C.QPointF(1, 1))

with TemporaryDirectory(prefix="LabKit axes interactions ") as folder:
    probe_root = Path(folder)
    (probe_root / "disableProbe.m").write_text(
        "function disableProbe(ax)\n"
        "ax.Toolbar.Visible = 'off';\n"
        "disableDefaultInteractivity(ax);\nend\n",
        encoding="utf-8",
    )
    code, _ = link(["disableProbe"], [probe_root])
    disabled_scope = {}
    exec(code, disabled_scope)
    disable = disabled_scope["ENTRIES"]["disableProbe"]

    def render_and_disable(staging, data):
        scope["ENTRIES"][entry](staging, data)
        disable(staging["selected"])

    prepare = renderer_for_callback(render_and_disable, {"Configuration": {}, "AxisIds": names}, PALETTE)
    prepare(wrapper, model, 2)()
    axis = axes["selected"]
    view = axis.plot_view
    assert not view.spec.default_interactivity and axes["noise"].plot_view.spec.default_interactivity
    area = view.plot_area(axis.rect(), axis.fontMetrics())
    pixel = view.point_position(area, 0, 2).toPoint()
    with mock.patch.object(W.QToolTip, "showText") as tooltip:
        application.sendEvent(axis, G.QHelpEvent(C.QEvent.Type.ToolTip, pixel, pixel))
        tooltip.assert_not_called()
    point = area.center()

    def wheel_event():
        return G.QWheelEvent(point, point, C.QPoint(), C.QPoint(0, 120), C.Qt.MouseButton.NoButton,
                             C.Qt.KeyboardModifier.NoModifier, C.Qt.ScrollPhase.NoScrollPhase, False)

    bounds = view.viewport
    application.sendEvent(axis, wheel_event())
    assert view.viewport == bounds
    editor = mock.Mock(spec=Interval)
    editor.scroll.return_value = True
    with mock.patch.object(axis, "active_editor", return_value=editor):
        wheel = wheel_event()
        application.sendEvent(axis, wheel)
    editor.scroll.assert_called_once_with(point, -1)
    assert wheel.isAccepted() and view.viewport == bounds
    print("PASS compiled axes interactivity disables default wheel and tooltip while retaining declared scrolling")
wrapper.close()
print("PASS compiled ECG morphology tooltips retain beat, window and sample coordinates")

with TemporaryDirectory(prefix="LabKit numeric ruler ") as directory:
    root = Path(directory)
    (root / "rulerProbe.m").write_text("""function [scale, dir, limits, ticks, labels, color, identity] = rulerProbe(ax)
r = ax.YAxis;
v = r(1);
scale = v.Scale;
dir = v.Direction;
limits = v.Limits;
ticks = v.TickValues;
labels = string(v.TickLabels);
color = v.Color;
identity = v == r && v.Label == ax.YLabel;
end
""", encoding="utf-8")
    code, _ = link(["rulerProbe"], [root])
ruler_scope = {}
exec(code, ruler_scope)
ruler_axis = GraphicsAxis()
ruler_axis["YLim"] = [2, 4]
ruler_axis["YTick"] = [2, 3, 4]
ruler_axis["YTickLabel"] = np.array(["two", "three", "four"])
scale, direction, limits, ticks, labels, color, identity = ruler_scope["ENTRIES"]["rulerProbe"](ruler_axis, _m_nargout=7)
assert (scale, direction, identity) == ("linear", "normal", True)
np.testing.assert_array_equal(limits, [2, 4])
np.testing.assert_array_equal(ticks, [2, 3, 4])
assert labels.ravel().tolist() == ["two", "three", "four"]
np.testing.assert_array_equal(color, [33 / 255] * 3)
with TemporaryDirectory(prefix="LabKit graphics handle equality ") as directory:
    root = Path(directory)
    (root / "equalityProbe.m").write_text("""
function matches = equalityProbe(a,b)
matches = [isequal(a,a), isequal(a,b), isequal(struct("main",a),struct("main",b)), ...
    isequal([a b],[a b]), isequal([a b],[b a]), isequal([a b],[a;b]), ...
    isequal(gobjects(1,2),gobjects(1,2))];
end
""", encoding="utf-8")
    code, _ = link(["equalityProbe"], [root])
    scope = {}
    exec(code, scope)
    matches = scope["ENTRIES"]["equalityProbe"](GraphicsAxis(), GraphicsAxis())
    np.testing.assert_array_equal(np.ravel(matches), [True, False, False, True, False, False, True])
print("PASS scalar numeric ruler indexing, graphics handle identity, ordering and shape")

with TemporaryDirectory(prefix="LabKit dual y rulers ") as directory:
    root = Path(directory)
    (root / "dualProbe.m").write_text(
        'function defaultColor = dualProbe(ax,~)\n'
        'yyaxis(ax,"left");\nplot(ax,[0 1],[0 10],Color=[1 0 0]);\n'
        'ylim(ax,[0 10]); ylabel(ax,"Voltage"); ax.YTickLabelRotation = -35;\n'
        'yyaxis(ax,"right"); defaultColor = ax.YAxis(2).Color;\n'
        'plot(ax,[0 1],[1000 100],Color=[0 0 1]);\n'
        'ax.YScale = "log"; ax.YAxis(2).Color = [0 0 1];\n'
        'ylim(ax,[100 1000]); ylabel(ax,"Counts"); ax.YTickLabelRotation = 70;\n'
        'xlim(ax,[0 1]); yyaxis(ax,"left");\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["dualProbe"], [root])
    scope = {}
    exec(code, scope)
    stage = GraphicsAxis()
    default_right_color = scope["ENTRIES"]["dualProbe"](stage, None)
    np.testing.assert_array_equal(default_right_color, [221 / 255, 84 / 255, 0])
    assert [line.y_side for line in stage.vectors] == ["left", "right"]
    assert len(stage["Children"]) == 1 and len(stage["YAxis"]) == 2
    left_ruler, right_ruler = stage["YAxis"]
    np.testing.assert_array_equal(left_ruler["Color"], [17 / 255, 113 / 255, 190 / 255])
    assert left_ruler["Scale"] == "linear" and right_ruler["Scale"] == "log"
    np.testing.assert_array_equal(right_ruler["Limits"], [100, 1000])
    assert right_ruler["Label"]["String"] == "Counts"
    np.testing.assert_array_equal(stage["YLim"], [0, 10])
    assert stage["YTickLabelRotation"] == -35 and staged_plot_spec(stage).right_y.tick_rotation == 70
    stage["YTickLabelRotation"] = 0
    stage.right_y.y_tick_rotation = 0
    view = PlotView.prepare(None, staged_plot_spec(stage), 1)
    assert view.viewport == (0, 1, 0, 10)
    assert view.spec.right_y.limits == (2, 3) and view.spec.right_y.title == "Counts"
    assert view.spec.right_y.color == (0, 0, 1)
    canvas = G.QImage(520, 340, G.QImage.Format.Format_RGB32)
    canvas.fill(G.QColor("white"))
    painter = G.QPainter(canvas)
    try:
        area = view.plot_area(canvas.rect(), painter.fontMetrics())
        view.paint(painter, canvas.rect())
    finally:
        painter.end()
    for position, channel in ((view.point_position(area, .25, 2.5), 0),
                              (view.point_position(area, .25, 2.75, True), 2)):
        point = position.toPoint()
        nearby = [canvas.pixelColor(point.x() + dx, point.y() + dy).getRgb()
                  for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        assert any(pixel[channel] > pixel[1] + 32 for pixel in nearby)
    view.zoom(.5, .5, 1)
    assert 0 < view.viewport[2] < view.viewport[3] < 10
    assert 2 < view.right_viewport[0] < view.right_viewport[1] < 3
    assert PlotView.prepare(view, view.spec, 1).right_viewport == view.right_viewport
    assert PlotView.prepare(view, view.spec, 2).right_viewport == (2, 3)
    stage.active_y_side = "right"
    stage["YTick"] = []
    assert not staged_plot_spec(stage).right_y.ticks
    stage["YTickMode"] = "auto"
    assert staged_plot_spec(stage).right_y.ticks
print("PASS compiled dual Y line plot retains separate limits, labels, rulers and scales")

axis = GraphicsAxis()
axis["YTick"] = [.5]
axis["YTickLabel"] = Text("Rotated label")
axis["YTickLabelRotation"] = 90
axis.y_color = (1., 0., 0.)
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
canvas = G.QImage(300, 240, G.QImage.Format.Format_RGB32)
canvas.fill(G.QColor("white"))
painter = G.QPainter(canvas)
try:
    view.paint(painter, canvas.rect())
finally:
    painter.end()
ink = [(x, y) for x in range(45) for y in range(240)
       if (color := canvas.pixelColor(x, y)).red() > 220 and color.green() < 40 and color.blue() < 40]
xs, ys = zip(*ink, strict=True)
assert max(ys) - min(ys) > 2 * (max(xs) - min(xs))
print("PASS rotated Y tick label Qt pixels")

axis = GraphicsAxis()
axis["XAxisLocation"] = "top"
axis["YAxisLocation"] = "right"
axis["XTick"] = [.5]
axis["XTickLabel"] = Text("Top label")
axis["XColor"] = [0., 0., 1.]
axis["YTick"] = [.5]
axis["YTickLabel"] = Text("Right label")
axis.y_color = (1., 0., 0.)
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
canvas.fill(G.QColor("white"))
painter = G.QPainter(canvas)
try:
    area = view.plot_area(canvas.rect(), painter.fontMetrics())
    view.paint(painter, canvas.rect())
finally:
    painter.end()
assert any((color := canvas.pixelColor(x, y)).blue() > 220 and color.red() < 40 and color.green() < 40
           for x in range(round(area.center().x()) - 30, round(area.center().x()) + 30)
           for y in range(round(area.top()) - 22, round(area.top()) - 4))
assert any((color := canvas.pixelColor(x, y)).red() > 220 and color.green() < 40 and color.blue() < 40
           for x in range(round(area.right()) + 6, canvas.width())
           for y in range(round(area.center().y()) - 10, round(area.center().y()) + 10))
print("PASS top and right axis labels painted outside their plot edges")

axis.x_label = "Elapsed time"
axis.y_label = "Amplitude"
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
metrics = G.QFontMetrics(W.QApplication.font())
x_label = view.axis_label_position(area, metrics, "x_label")
y_label = view.axis_label_position(area, metrics, "y_label")
assert x_label[0] == area.center().x() and y_label[1] == area.center().y()
width = view.y_tick_width(metrics, view.spec.y_tick_labels, view.spec.y_tick_rotation)
assert y_label[0] > area.right() + width + 6
for role in ("x_label", "y_label"):
    ((point, label),) = view.axis_label_lines(role, metrics)
    assert point.x() + metrics.horizontalAdvance(label) / 2 == 0
print("PASS axis titles are centered on their plot edges")

frame = C.QRectF(0, 0, 400, 300)
raster = G.QImage(8, 8, G.QImage.Format.Format_RGB32)
raster.fill(G.QColor("white"))
grid_ink = {}
for layer, width in (("bottom", 3.), ("top", .5), ("top", 3.)):
    grid_spec = PlotSpec("", raster=raster, raster_domain=(0, 1, 0, 1),
                         x_grid=True, x_ticks=(.5,), x_tick_labels=("0.5",),
                         grid_alpha=1., axes_layer=layer, axis_stroke_width=width)
    grid_view = PlotView(grid_spec, None, (0, 1, 0, 1))
    canvas = G.QImage(frame.size().toSize(), G.QImage.Format.Format_RGB32)
    canvas.fill(G.QColor("white"))
    painter = G.QPainter(canvas)
    area = grid_view.plot_area(frame, painter.fontMetrics())
    grid_view.paint(painter, frame)
    painter.end()
    x, y = round(area.center().x()), round(area.center().y())
    grid_ink[layer, width] = sum(255 - canvas.pixelColor(i, y).red() for i in range(x - 5, x + 6))
assert grid_ink["bottom", 3.] == 0
assert grid_ink["top", 3.] > grid_ink["top", .5] > 0
print("PASS axes grid thickness follows LineWidth and grid layers respect opaque image content")


# Native unboxed axes draw the grid at an endpoint when no ruler covers it.
canvas = G.QImage(400, 300, G.QImage.Format.Format_RGB32)
frame = C.QRectF(canvas.rect())
for x_side, y_side, reverse, boxed, ticks, enabled in (
    ("bottom", "left", False, False, (0, .5, 1), True),
    ("top", "left", False, False, (0, .5, 1), True),
    ("bottom", "right", False, False, (0, .5, 1), True),
    ("bottom", "left", True, False, (0, .5, 1), True),
    ("top", "right", True, False, (0, .5, 1), True),
    ("bottom", "left", False, True, (0, .5, 1), True),
    ("bottom", "left", False, False, (.2, .5, .8), True),
    ("bottom", "left", False, False, (0, .5, 1), False),
):
    view = PlotView(PlotSpec("", pixel_fonts=True, x_axis_location=x_side,
                            y_axis_location=y_side, reverse_y=reverse, boxed=boxed,
                            x_ticks=ticks, y_ticks=ticks, grid=enabled, grid_alpha=.55), None, (0, 1, 0, 1))
    canvas.fill(G.QColor("white"))
    with G.QPainter(canvas) as painter:
        area = view.plot_area(frame, painter.fontMetrics())
        view.paint(painter, frame)
    x = round(area.left() + .3 * area.width())
    y = round(area.top() + .3 * area.height())
    edges = {
        "top": min(canvas.pixelColor(x, row).red() for row in range(round(area.top()) - 2, round(area.top()) + 3)),
        "bottom": min(canvas.pixelColor(x, row).red() for row in range(round(area.bottom()) - 2, round(area.bottom()) + 3)),
        "left": min(canvas.pixelColor(col, y).red() for col in range(round(area.left()) - 2, round(area.left()) + 3)),
        "right": min(canvas.pixelColor(col, y).red() for col in range(round(area.right()) - 2, round(area.right()) + 3)),
    }
    colors = (edges["top" if x_side == "bottom" else "bottom"],edges["right" if y_side == "left" else "left"])
    if boxed or enabled and ticks[0] == 0:
        assert max(colors) < 230, colors
    else:
        assert colors == (255, 255), colors
print("PASS major grid lines reach only unruled edges with endpoint ticks")

data_near_upper_right = [[C.QPointF(320, 15), C.QPointF(390, 25)]]
legend_view = PlotView(PlotSpec("", legend_location="best"), None, (0, 1, 0, 1))
box = legend_view.legend_box(frame, frame, 100, 36, data_near_upper_right)
assert box.left() == 288 and box.center().y() == 150
diagonal = [[C.QPointF(0, 10), C.QPointF(400, 290)]]
assert legend_view.legend_box(frame, frame, 100, 36, diagonal).center().y() == 90
explicit = PlotView(PlotSpec("", legend_location="northeast"), None, (0, 1, 0, 1))
assert explicit.legend_box(frame, frame, 100, 36, data_near_upper_right).topLeft() == C.QPointF(288, 12)
single_trace = PlotView(PlotSpec("", legend=("Example",), legend_location="best"), None, (0, 1, 0, 1))
peaks_near_right = [[C.QPointF(40, 250), C.QPointF(315, 10), C.QPointF(370, 150)]]
single_box = single_trace.legend_box(frame, frame, 100, 16, peaks_near_right)
assert single_box.left() == 288 and frame.bottom() - single_box.bottom() == 28


# Native scatter legends ignore sample order and prefer a clear corner.
# These synthetic clouds occupy opposite sides of the right-hand column.
for coordinates, permutation, upper in (
    (((.05, .8), (.2, .65), (.25, .1), (.25, .2), (.25, .25), (.9, .4)), (4, 0, 3, 1, 2, 5), True),
    (((.05, .65), (.15, .2), (.35, .95), (.55, .35), (.85, .7), (.9, .75)), (3, 0, 4, 1, 2, 5), False),
):
    positions = []
    for points in (coordinates, tuple(coordinates[i] for i in permutation)):
        axes = GraphicsAxis()
        x, y = zip(*points, strict=True)
        trace = graphics_scatter(axes, x, y, 36, [0., .35, .8], "filled", "DisplayName", "Samples")
        graphics_legend(axes, trace, "Location", "best")
        spec = staged_plot_spec(axes)
        view = PlotView(spec, None, (0, 1, 0, 1))
        canvas = G.QImage(450, 350, G.QImage.Format.Format_RGB32)
        canvas.fill(G.QColor("white"))
        with G.QPainter(canvas) as painter:
            with mock.patch.object(view, "legend_box", wraps=view.legend_box) as placement:
                view.paint(painter, canvas.rect())
            box = view.legend_box(*placement.call_args.args, **placement.call_args.kwargs)
        positions.append(box)
    assert positions[0] == positions[1], positions
    # The native sample is a marker next to its text, with no line-width token.
    assert positions[0].width() < 76, positions
    assert positions[0].right() > .9 * canvas.width()
    assert (positions[0].center().y() < .5 * canvas.height()) == upper, positions
print("PASS native scatter legend corners are independent of marker order")


# A solid native diagonal has partially covered edge pixels. Keep the plot
# painter's default render hints so the trace path must enable smoothing itself.
canvas = G.QImage(180, 120, G.QImage.Format.Format_RGBX8888)
for vertices, width, smoothed in (([.3, .76], 1.15, True),
                                  (np.linspace(.3, .76, 360), 1.15, False),
                                  ([.1, .9] * 80, 1.15, False),
                                  (np.linspace(.3, .76, 360), .5, True)):
    canvas.fill(G.QColor("white"))
    trace = Line.from_vectors(np.linspace(.15, .82, len(vertices)), vertices, color=(.2, .4, .8), width=width)
    view = PlotView(PlotSpec("", lines=(trace,), axes_visible=False), None, (0, 1, 0, 1))
    with G.QPainter(canvas) as painter:
        assert not painter.testRenderHint(G.QPainter.RenderHint.Antialiasing)
        view.paint(painter, canvas.rect())
        assert not painter.testRenderHint(G.QPainter.RenderHint.Antialiasing)
    image = np.frombuffer(canvas.bits(), dtype=np.uint8).reshape(120, 180, 4)
    partial = (image[:, :, 0] > 70) & (image[:, :, 0] < 235) & (image[:, :, 2] > image[:, :, 0])
    assert (np.count_nonzero(partial) > 50) == smoothed
print("PASS trace smoothing preserves the fast path for wide or dense strokes")


# At device scale 1.5, native 6 pt and 12 pt dots are about 4 and 8 image
# pixels wide at each tested line width. A connecting stroke is a separate shape.
for size, diameter in ((6, 4), (12, 8)):
    coverages = []
    for stroke in (.5, 1.15, 3):
        image = G.QImage(48, 48, G.QImage.Format.Format_RGBX8888)
        image.setDevicePixelRatio(1.5)
        image.fill(G.QColor("white"))
        with G.QPainter(image) as painter:
            painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
            PlotView.paint_markers(painter, [C.QPointF(16, 16)], LineAppearance(marker=".", marker_size=size),
                                   G.QColor.fromRgbF(.2, .45, .75), stroke * 4 / 3)
        rgb = np.frombuffer(image.bits(), dtype=np.uint8).reshape(48, 48, 4)
        rows, cols = np.nonzero(rgb[:, :, 2].astype(int) - rgb[:, :, 0] > 28)
        assert abs(np.ptp(cols) + 1 - diameter) <= 1, (size, stroke)
        assert abs(np.ptp(rows) + 1 - diameter) <= 1, (size, stroke)
        coverages.append(len(rows))
    assert len(set(coverages)) == 1, (size, coverages)
print("PASS native dot marker size is independent of line width")


# Native 2-D axes clip marker centers and preserve glyphs at the boundary.
trace = Line.from_vectors((-.03, 0., .4, 1., 1.03), (.82, .66, .48, .32, .16),
                          color=(.1, .28, .8), width=1.25,
                          appearance=LineAppearance(marker="o", marker_size=12, marker_face=(.1, .28, .8)))
for reverse in (False, True):
    view = PlotView(PlotSpec("Edge markers", lines=(trace,), reverse_y=reverse,
                             x_label="X", y_label="Y"), None, (0, 1, 0, 1))
    for clip_to_axes in (False, True):
        canvas = G.QImage(540, 320, G.QImage.Format.Format_RGB32)
        canvas.fill(G.QColor("white"))
        with G.QPainter(canvas) as painter:
            area = view.plot_area(canvas.rect(), painter.fontMetrics())
            if clip_to_axes:
                painter.setClipRect(area)
            view.paint(painter, canvas.rect())
        for x_value, edge_ordinate, outside_ordinate, direction in (
            (0., .66, .82, -1), (1., .32, .16, 1),
        ):
            def outside_ink(y_value):
                point = view.point_position(area, x_value, y_value)
                color = canvas.pixelColor(round(point.x()) + direction * 4, round(point.y()))
                return color.blue() > 120 and color.red() < 90
            assert outside_ink(edge_ordinate) == (not clip_to_axes), (reverse, clip_to_axes, x_value)
            assert not outside_ink(outside_ordinate), (reverse, clip_to_axes, x_value)
print("PASS boundary markers keep the full glyph and respect clipping")


# The native best position can use the pane outside a narrow plot box.
# Measure through the painter so sizing does not clip labels before placement.
narrow_frame = C.QRect(0, 0, 740, 278)
narrow_spec = PlotSpec("Selection", box_aspect=.18, pixel_fonts=True,
                       legend=("Full recording", "Analysis interval", "Specified contact time"),
                       legend_font_size=8, automatic_rulers=frozenset({"x"}))
narrow_legend = PlotView(narrow_spec, None, (0, 1, 0, 1))
canvas = G.QImage(narrow_frame.size(), G.QImage.Format.Format_RGB32)
canvas.fill(G.QColor("white"))
painter = G.QPainter(canvas)
try:
    with mock.patch.object(narrow_legend, "legend_box", wraps=narrow_legend.legend_box) as placement:
        narrow_legend.paint(painter, narrow_frame)
        plot_box, _, legend_width, _, _ = placement.call_args.args
finally:
    painter.end()
assert plot_box.width() < 50 and legend_width > 150
assert narrow_legend.display_ticks("x", narrow_frame)[0] == (0., .5, 1.)
print("PASS narrow plot boxes keep full legend labels and fewer horizontal tick labels")


# Native UIAxes reserve about 11 pixels beside an interior tick and 23
# beside the same label at the end of the horizontal ruler.
outside_frame = C.QRectF(0, 0, 740, 570)
for tick, gap_bounds in ((.98, (10, 11)), (1., (19, 27))):
    spec = PlotSpec("Calibrated example", pixel_fonts=True, tick_font_size=12,
                    x_ticks=(tick,), x_tick_labels=("0.02",), x_label="Elapsed time (s)",
                    legend=("Signal 1",), legend_location="northeastoutside")
    view = PlotView(spec, None, (0, 1, 0, 1))
    canvas = G.QImage(outside_frame.size().toSize(), G.QImage.Format.Format_RGB32)
    canvas.fill(G.QColor("white"))
    with G.QPainter(canvas) as painter:
        with mock.patch.object(view, "legend_box", wraps=view.legend_box) as placement:
            view.paint(painter, outside_frame)
        area = placement.call_args.args[0]
        box = view.legend_box(*placement.call_args.args, **placement.call_args.kwargs)
    assert gap_bounds[0] <= box.left() - area.right() <= gap_bounds[1], (tick, area, box)
    assert box.right() < outside_frame.right(), (tick, box)
print("PASS outside legends reserve the end-of-ruler label width")


# Native curve and patch placement probes at two independent plot sizes.
for plot_width, plot_height, expected in ((683, 221, (.8333, .375)), (1023, 311, (.9, .25))):
    region = GraphicsPatch(GraphicsAxis(), (0., 1., 1., 0.), (0., 0., 1., 1.),
                           (.2, .65, .35), .1, True)
    plot = C.QRectF(0, 0, plot_width, plot_height)
    line = [C.QPointF(plot_width * x, plot_height * x) for x in np.linspace(0, 1, 37)]
    view = PlotView(PlotSpec("", legend=("Trace", "Region"), legend_symbols=(None, region),
                             legend_location="best"), None, (0, 1, 0, 1))
    legend = view.legend_box(plot, plot, 156, 41, [line])
    assert abs(legend.center().x() / plot_width - expected[0]) < .001
    assert abs(legend.center().y() / plot_height - expected[1]) < .001
    descending = [C.QPointF(plot_width * x, plot_height * (.045 + .91 * max(0, (6 * x - 1) / 5)))
                  for x in np.linspace(0, 1, 37)]
    shoulder_box = view.legend_box(plot, plot, 156, 41, [descending])
    expected_shoulder = expected if plot_height == 221 else (.1, 7/12)
    np.testing.assert_allclose((shoulder_box.center().x() / plot_width, shoulder_box.center().y() / plot_height),
                               expected_shoulder, rtol=0, atol=.001)
    assert view.legend_box(plot, plot, 156, 41, [descending[::-1]]) == shoulder_box
for plot_width, plot_height, expected in ((646, 285, (1/8, 1/22)), (786, 665, (1/10, 1/36))):
    plot = C.QRectF(0, 0, plot_width, plot_height)
    view = PlotView(PlotSpec("", legend=("Trace",), legend_location="best"), None, (0, 1, 0, 1))
    for count in (7, 17, 100):
        line = [C.QPointF(plot_width * (.019 + .962 * x), plot_height * (.981 - .962 * x**2))
                for x in np.linspace(0, 1, count)]
        legend = view.legend_box(plot, plot, 121.67, 16, [line])
        assert abs(legend.center().x() / plot_width - expected[0]) < .001
        assert abs(legend.center().y() / plot_height - expected[1]) < .001
        assert view.legend_box(plot, plot, 121.67, 16, [list(reversed(line))]) == legend
    for exponent, favors_left in ((1.2, False), (1.4, plot_width < 700), (1.6, True)):
        line = [C.QPointF(plot_width * (.019 + .962 * x), plot_height * (.981 - .962 * x**exponent))
                for x in np.linspace(0, 1, 7)]
        legend = view.legend_box(plot, plot, 121.67, 16, [line])
        assert (legend.center().x() < plot.center().x()) == favors_left, (plot_width, exponent)
print("PASS automatic legend bands match native mixed charts and rising curves")


# A painter device's physical DPI must not change a chart's layout in logical pixels.
spec = PlotSpec("Calibration", pixel_fonts=True, legend=("Measurement series",), legend_location="best")
view = PlotView(spec, None, (0, 1, 0, 1))
widths = []
for dpi in (72, 144):
    canvas = G.QImage(700, 500, G.QImage.Format.Format_RGB32)
    dots_per_meter = round(dpi / .0254)
    canvas.setDotsPerMeterX(dots_per_meter)
    canvas.setDotsPerMeterY(dots_per_meter)
    canvas.fill(G.QColor("white"))
    view.best_legend_layout = None
    with G.QPainter(canvas) as painter:
        view.paint(painter, canvas.rect(), retain_legend=True)
    widths.append(view.best_legend_layout[1].width())
assert widths[0] == widths[1], widths
print("PASS legend layout uses the same logical width at different paint-device DPI")


def verify_legend_border():
    # The widget paint path leaves antialiasing off. A fractional device scale
    # must still paint all four sides of a boxed legend before clipping its text.
    scale = 1.5
    target = C.QRectF(191, 19, 143, 32)
    canvas = G.QImage(546, 429, G.QImage.Format.Format_RGB32)
    canvas.setDevicePixelRatio(scale)
    canvas.fill(G.QColor("white"))
    view = PlotView(PlotSpec("Calibration", pixel_fonts=True, legend=("Synthetic series", "Other series"),
                             legend_box=True), None, (0, 1, 0, 1))
    with mock.patch.object(view, "legend_box", return_value=target):
        with G.QPainter(canvas) as painter:
            view.paint(painter, C.QRectF(0, 0, 364, 286))
    left, top, right, bottom = (round(edge * scale) for edge in
                                (target.left(), target.top(), target.right(), target.bottom()))
    for x in (left, right):
        assert min(np.median([canvas.pixelColor(column, y).red() for y in range(top + 4, bottom - 4)])
                   for column in range(x - 2, x + 3)) < 210
    for y in (top, bottom):
        assert min(np.median([canvas.pixelColor(x, row).red() for x in range(left + 6, right - 6)])
                   for row in range(y - 2, y + 3)) < 210
    print("PASS all four legend borders paint at fractional device scale")


verify_legend_border()

wide_legend = PlotView(PlotSpec("Aspect constrained", box_aspect=14, pixel_fonts=True,
                                x_label="Time", legend=("First", "Second", "Third", "Fourth", "Fifth")),
                       None, (0, 14, 0, 1))
for pane_height, lower_preferred in ((286, False), (376, True)):
    pane = C.QRectF(0, 0, 364, pane_height)
    plot_box = wide_legend.plot_area(pane)
    legend_box = wide_legend.legend_box(plot_box, pane, 83, 68, [])
    assert not legend_box.intersects(plot_box)
    assert (legend_box.center().y() > pane.center().y()) == lower_preferred
print("PASS shallow plot boxes move automatic legends to the lower band in a tall pane")


# Native best placement is chosen for the live view without moving each
# time the user zooms. A clipboard render must not replace that placement.
widget = Axis("")
widget.resize(600, 300)
widget.plot_view = PlotView(PlotSpec("", legend=("Samples",), lines=(Line((0, 1), (0, 1)),)),
                            None, (0, 1, 0, 1))
live = widget.plot_view
assert not widget.isVisible()
with mock.patch.object(live, "legend_box", wraps=live.legend_box) as placement:
    widget.render(G.QPixmap(widget.size()))
    before_zoom = live.best_legend_layout
    live.zoom(.25, .5, 1, mode="x")
    assert live.viewport != (0, 1, 0, 1)
    widget.render(G.QPixmap(widget.size()))
    assert placement.call_count == 1 and live.best_legend_layout == before_zoom
    exported = plot_image([(widget, C.QRectF(0, 0, 480, 360))], 150)
    assert not exported.isNull() and live.best_legend_layout == before_zoom
    assert placement.call_count == 2
    widget.resize(650, 320)
    widget.render(G.QPixmap(widget.size()))
    assert placement.call_count == 3 and live.best_legend_layout != before_zoom
widget.close()
print("PASS live zoom and clipboard rendering preserve the displayed best legend placement")


default_axis = staged_plot_spec(GraphicsAxis())
assert not default_axis.boxed and default_axis.tick_length == .01 and default_axis.axis_stroke_width == .5
assert default_axis.line_width == .5 and default_axis.pixel_fonts
default_ruler = PlotView(default_axis, None, (0., 1., 0., 1.))
assert default_ruler.display_ticks("y", C.QRectF(0, 0, 740, 130))[0] == (0., .5, 1.)
assert len(default_ruler.display_ticks("y", C.QRectF(0, 0, 740, 360))[0]) > 3

# The same rounded step can expose fewer marks in an offset range.
# These native captures use the same labelled pane at different heights.
compact_cases = (
    ((17.37610016, 17.87505615), 154, ("17.4", "17.6", "17.8")),
    ((17.37610016, 17.87505615), 199, ("17.4", "17.5", "17.6", "17.7", "17.8")),
    ((-.03, 1.03), 175, ("0", "0.5", "1")),
    ((9., 12.), 114, ("9", "10", "11", "12")),
    ((9., 12.), 250, ("9", "9.5", "10", "10.5", "11", "11.5", "12")),
    ((.05542176464, .05636497938), 261,
     ("0.0555", "0.0556", "0.0557", "0.0558", "0.0559", "0.056", "0.0561", "0.0562", "0.0563")),
    ((-.21, .01), 369, ("-0.2", "-0.18", "-0.16", "-0.14", "-0.12",
                       "-0.1", "-0.08", "-0.06", "-0.04", "-0.02", "0")),
    ((-1., 1.5), 601, ("-1", "-0.5", "0", "0.5", "1", "1.5")),
    ((-1.04, 1.04), 300, ("-1", "-0.5", "0", "0.5", "1")),
    ((-1.04, 1.04), 380, ("-1", "-0.8", "-0.6", "-0.4", "-0.2",
                         "0", "0.2", "0.4", "0.6", "0.8", "1")),
)
for bounds, height, expected in compact_cases:
    sample = GraphicsAxis()
    graphics_plot(sample, [0, 1], bounds)
    sample["YLim"] = list(bounds)
    sample["Title"]["String"] = "Ruler sample"
    sample["XLabel"]["String"] = "Time (s)"
    sample["YLabel"]["String"] = "Value"
    ruler = PlotView.prepare(None, staged_plot_spec(sample), 0)
    assert ruler.display_ticks("y", C.QRect(0, 0, 740, height))[1] == expected
print("PASS compact and full-height rulers account for actual rounded tick labels")


horizontal_cases = (
    ((0., 1.), 284, 6),
    ((.05542176464, .05636497938), 284, 3),
    ((.05542176464, .05636497938), 510, 11),
    ((38.1243, 38.1263), 510, 6),
    ((38.1243, 38.1263), 740, 11),
)
for bounds, width, expected in horizontal_cases:
    sample = GraphicsAxis()
    graphics_plot(sample, [0, 1], bounds)
    sample["YLim"] = list(bounds)
    sample["XLim"] = [-.03, 1.03]
    sample["Title"]["String"] = "Ruler sample"
    sample["XLabel"]["String"] = "Time (s)"
    sample["YLabel"]["String"] = "Value"
    ruler = PlotView.prepare(None, staged_plot_spec(sample), 0)
    labels = ruler.display_ticks("x", C.QRect(0, 0, width, 158))[1]
    assert len(labels) == expected and labels[0] == "0" and labels[-1] == "1", labels
print("PASS horizontal tick density accounts for side labels and plot width")


# Native sparse automatic rulers retain the next finer numeric inset.
previous_workbench_font = application.font()
application.setFont(workbench_font())
compact, wide = C.QRectF(0, 0, 348, 164), C.QRectF(0, 0, 518, 243)
cases = (
    ((.03969139498, .06611298538), (.04, .05, .06), True),
    ((17.37610016, 17.87505615), (17.4, 17.6, 17.8), False),
)
for limits, expected_ticks, sparse in cases:
    sized = compact if sparse else C.QRectF(0, 0, 740, 154)
    for logarithmic_x in (False, True):
        viewport = (0, 3, *limits) if logarithmic_x else (1, 1000, *limits)
        common = dict(pixel_fonts=True, log_x=logarithmic_x, x_label="Frequency", y_label="Value")
        auto = PlotView(PlotSpec("Signal", **common, automatic_rulers=frozenset({"x", "y"})), None, viewport)
        ticks, labels = auto.display_ticks("y", sized)
        assert len(ticks) == len(expected_ticks), (limits, ticks)
        assert all(abs(a - b) < 1e-8 for a, b in zip(ticks, expected_ticks, strict=True))
        fixed = PlotView(PlotSpec("Signal", **common, y_ticks=ticks, y_tick_labels=labels,
                                  automatic_rulers=frozenset({"x"})), None, viewport)
        left = auto.plot_area(sized).left()
        fixed_left = fixed.plot_area(sized).left()
        if sparse:
            assert left == auto.plot_area(wide).left(), (logarithmic_x, left, auto.plot_area(wide).left())
            assert 4 <= left - fixed_left <= 10, (limits, left, fixed_left)
        else:
            assert left == fixed_left, (limits, left, fixed_left)
print("PASS sparse automatic Y labels reserve their finer label width in both horizontal scales")
application.setFont(previous_workbench_font)


# Native shallow 2-D axes reduce the major ticks and center the fitted box.
previous_workbench_font = application.font()
application.setFont(workbench_font())
for limits, expected in (((0., 8.), (0., 5.)), ((-.16, 8.16), (0., 2., 4., 6., 8.))):
    for aspect in ({"equal_data_units": True}, {"box_aspect": 14.}):
        width = (limits[1] - limits[0]) * 14
        spec = PlotSpec("Trajectory", **aspect, pixel_fonts=True, reverse_y=True,
                        x_label="X", y_label="Y", automatic_rulers=frozenset({"x", "y"}))
        view = PlotView(spec, None, (0., width, *limits))
        for pane_width, pane_height in ((354, 286), (524, 376)):
            pane = C.QRectF(0, 0, pane_width, pane_height)
            assert view.display_ticks("y", pane)[0] == expected
            assert abs(view.plot_area(pane).center().y() - (pane_height / 2 - 1)) < .5
application.setFont(previous_workbench_font)
print("PASS native shallow plot boxes keep sparse ticks and centered data")


def verify_large_ruler_ink(x_location, y_location):
    canvas = G.QImage(640, 375, G.QImage.Format.Format_RGB32)
    canvas.fill(G.QColor("white"))
    frame = C.QRectF(0, 0, 640, 375)
    plot = C.QRectF(110, 75, 400, 195)
    spec = PlotSpec("", pixel_fonts=True, tick_font_size=37,
                    x_ticks=(.5,), x_tick_labels=("0",), y_ticks=(.5,), y_tick_labels=("0",),
                    x_axis_location=x_location, y_axis_location=y_location)
    view = PlotView(spec, None, (0, 1, 0, 1))
    with mock.patch.object(view, "plot_area", return_value=plot):
        with G.QPainter(canvas) as painter:
            view.paint(painter, frame)
    x, y = round(plot.center().x()), round(plot.center().y())
    top, bottom = round(plot.top()), round(plot.bottom())
    left, right = round(plot.left()), round(plot.right())
    x_rows = range(top - 55, top - 2) if x_location == "top" else range(bottom + 2, bottom + 55)
    x_ink = [row for row in x_rows
             if any(canvas.pixelColor(column, row).red() < 130 for column in range(x - 20, x + 21))]
    assert x_ink
    if x_location == "top":
        assert 11 <= top - x_ink[-1] <= 17, x_ink
    else:
        assert 15 <= x_ink[0] - bottom <= 21, x_ink
    y_columns = range(right + 3, right + 36) if y_location == "right" else range(left - 35, left - 2)
    y_ink = [row for row in range(y - 22, y + 24)
             if any(canvas.pixelColor(column, row).red() < 130 for column in y_columns)]
    assert y_ink and -1 <= (y_ink[0] + y_ink[-1]) / 2 - y <= 5, y_ink


verify_large_ruler_ink("bottom", "left")
verify_large_ruler_ink("top", "right")
print("PASS large native numeric rulers align their labels after changing sides")

small = GraphicsAxis()
small["YLim"] = [0, .001]
view = PlotView.prepare(None, staged_plot_spec(small), 0)
assert view.ruler_exponent("y") == -3
assert view.display_ticks("y")[1][-1] == "1"
small["YAxis"]["Exponent"] = 0
unscaled = PlotView.prepare(None, staged_plot_spec(small), 0)
assert unscaled.ruler_exponent("y") == 0 and unscaled.display_ticks("y")[1][-1] == "0.001"
small["YTick"] = []
hidden_ticks = PlotView.prepare(None, staged_plot_spec(small), 0)
assert not hidden_ticks.ruler_exponent("y") and hidden_ticks.display_ticks("y") == ((), ())
small["YTickMode"] = "auto"
small["YLim"] = [.05542, .05636]
small["XLabel"]["String"] = "Time (s)"
small["Title"]["String"] = "Synthetic signal"
ruler = PlotView.prepare(None, staged_plot_spec(small), 0)
for height in (154, 199):
    assert ruler.display_ticks("y", C.QRectF(0, 0, 740, height))[1] == (
        "0.0556", "0.0558", "0.056", "0.0562")
small["YAxis"]["ExponentMode"] = "auto"
small["YLim"] = [0, 83947]
small["YTick"] = [0, 41973.5, 83947]
small["YTickLabel"] = np.array([["0", "4.197e+04", "8.395e+04"]])
small["YLabel"]["String"] = "Intensity"
margin = PlotView.prepare(None, staged_plot_spec(small), 0)
assert margin.plot_area(C.QRectF(0, 0, 90, 306)).width() > 12
axis["TickLength"] = [.035, .07]
axis["TickDir"] = "both"
axis["Box"] = "on"
axis["LineWidth"] = 1
spec = staged_plot_spec(axis)
view = PlotView(spec, None, (0, 1, 0, 1))
canvas.fill(G.QColor("white"))
painter = G.QPainter(canvas)
try:
    area = view.plot_area(canvas.rect(), painter.fontMetrics())
    view.paint_axis_marks(painter, area)
finally:
    painter.end()
x = round(area.center().x())
for edge in (area.top(), area.bottom()):
    assert all(any(canvas.pixelColor(x + delta, round(edge) + offset) == G.QColor("blue")
                   for delta in (-1, 0, 1)) for offset in (-4, 4))
assert spec.tick_length == .035
print("PASS bidirectional ticks use the 2-D length fraction")


# Native minor marks are half-length in each configured tick direction.
for dimension, direction, reverse, boxed in (
    ("X", "in", False, False), ("X", "out", False, False),
    ("X", "both", False, True), ("Y", "in", False, False),
    ("Y", "out", True, False), ("Y", "both", True, True),
):
    ax = GraphicsAxis()
    ax[dimension + "Scale"] = "log"
    ax[dimension + "Lim"] = [1, 1000]
    ax[dimension + "Tick"] = [1, 10, 100, 1000]
    ax["TickLength"] = [0.05, 0.05]
    ax["TickDir"] = direction
    if dimension == "Y" and reverse:
        ax["YAxisLocation"] = "right"
        ax["YDir"] = "reverse"
    ax["Box"] = "on" if boxed else "off"
    ax[dimension + "Color"] = [0., 0., 0.]
    for enabled in (None, False, True):
        if enabled is not None:
            ax[dimension + "MinorTick"] = "on" if enabled else "off"
        assert (ax[dimension + "MinorTick"] == "on") == (enabled is not False)
        view = PlotView.prepare(None, staged_plot_spec(ax), 1)
        canvas = G.QImage(550, 410, G.QImage.Format.Format_RGB32)
        canvas.fill(G.QColor("white"))
        with G.QPainter(canvas) as painter:
            area = view.plot_area(canvas.rect(), painter.fontMetrics())
            view.paint_axis_marks(painter, area)
        extent = view.spec.tick_length * max(area.width(), area.height())
        location = log10(2)
        mid = view.point_position(area, location, location)
        full = view.point_position(area, 1, 1)
        def ink(tick, offset):
            if dimension == "X":
                return min(canvas.pixelColor(round(tick.x()) + shift, round(area.bottom()) + offset).red()
                           for shift in (-1, 0, 1)) < 170
            edge = area.right() if reverse else area.left()
            return min(canvas.pixelColor(round(edge) + offset, round(tick.y()) + shift).red()
                       for shift in (-1, 0, 1)) < 170
        sign = -1 if dimension == "Y" and not reverse else 1
        directions = (-1, 1) if direction == "both" else (-1,) if direction == "in" else (1,)
        for side in directions:
            assert ink(full, side * sign * round(.75 * extent)), (dimension, direction)
            assert not ink(mid, side * sign * round(.75 * extent)), (dimension, direction)
            assert ink(mid, side * sign * round(.25 * extent)) == (enabled is not False), (dimension, direction, enabled)
print("PASS native minor ticks automatically render half length and honor explicit off")


# Native UIAxes keep the far margins of the box as the labelled sides
# make room for outward ticks. Resizing must preserve that distinction.
outward = GraphicsAxis()
outward["TickLength"] = [.018, .018]
outward["TickDir"] = "out"
outward["Box"] = "on"
outward["YLabel"]["String"] = "Value"
outward["YLabel"]["FontSize"] = 18
outward["XTick"] = [0.25, 0.75]
outward["YTick"] = [0.25, 0.75]
native_box = PlotView(staged_plot_spec(outward), None, (0, 1, 0, 1))
for width, height in ((740, 601), (1080, 781)):
    frame = C.QRect(0, 0, width, height)
    area = native_box.plot_area(frame)
    assert np.isclose(area.right(), width - 5) and np.isclose(area.top(), 20), area
    outward["TickDir"] = "in"
    inward = PlotView(staged_plot_spec(outward), None, native_box.viewport).plot_area(frame)
    assert area.left() > inward.left() and area.bottom() < inward.bottom()
    outward["TickDir"] = "out"
print("PASS boxed UIAxes reserve outward tick space only on labelled sides")


# A change to Visible hides decorations without moving existing data.
ruler_axis = GraphicsAxis()
graphics_plot(ruler_axis, [0, 1], [0, 1])
ruler_axis["XLabel"]["String"] = "Time"
ruler_axis["YLabel"]["String"] = "Signal"
with_rulers = PlotView.prepare(None, staged_plot_spec(ruler_axis), 1)
ruler_axis["Visible"] = "off"
without_rulers = PlotView.prepare(with_rulers, staged_plot_spec(ruler_axis), 1)
assert with_rulers.spec.axes_visible and not without_rulers.spec.axes_visible
for frame in (C.QRect(0, 0, 592, 352), C.QRect(0, 0, 740, 278)):
    visible_area = with_rulers.plot_area(frame)
    hidden_area = without_rulers.plot_area(frame)
    assert visible_area == hidden_area
    assert with_rulers.point_position(visible_area, .3, .8) == without_rulers.point_position(hidden_area, .3, .8)
print("PASS hiding chart rulers retains native data placement")

axis = GraphicsAxis()
axis["XGrid"] = "on"
axis["YMinorGrid"] = "on"
axis["GridAlpha"] = .6
axis["MinorGridAlpha"] = .35
axis["XTick"] = [.25]
axis.y_minor_ticks = (.75,)
axis["YDir"] = "reverse"
view = PlotView(staged_plot_spec(axis), None, (0, 1, 0, 1))
canvas.fill(G.QColor("white"))
painter = G.QPainter(canvas)
try:
    area = view.plot_area(canvas.rect(), painter.fontMetrics())
    view.paint_grid(painter, area)
finally:
    painter.end()
x = round(area.left() + area.width() * .25)
y = round(area.top() + area.height() * .75)
major_lightness = min(canvas.pixelColor(column, row).lightness() for column in range(x - 1, x + 2)
                      for row in range(round(area.top()) + 3, y - 3))
samples = [min(canvas.pixelColor(k, row).lightness() for row in range(y - 1, y + 2))
           for k in range(x + 4, round(area.right()) - 4)]
assert major_lightness < min(samples) < 230 and max(samples) == 255
print("PASS major and minor grids follow stored coordinates, direction, and independent alpha")

aspect_axis = GraphicsAxis()
aspect_axis["DataAspectRatio"] = [2, 1, 1]
view = PlotView(staged_plot_spec(aspect_axis), None, (0, 8, 0, 2))
rect = C.QRect(0, 0, 400, 300)
area = view.plot_area(rect)
assert np.isclose(area.width() / area.height(), 2)
view.viewport = (0, 4, 0, 2)
area = view.plot_area(rect)
assert np.isclose(area.width() / area.height(), 1)
aspect_axis["DataAspectRatioMode"] = "auto"
aspect_axis["PlotBoxAspectRatio"] = [3, 2, 1]
view = PlotView(staged_plot_spec(aspect_axis), None, (0, 8, 0, 2))
area = view.plot_area(rect)
assert np.isclose(area.width() / area.height(), 1.5)
wide_x = tuple(np.arange(1, 5.01, .5))
wide_y = tuple(np.arange(0, 3.01, .5))
large_rulers = PlotSpec("", box_aspect=36 / 29, pixel_fonts=True, tick_font_size=42.28,
                        tick_font_name="Helvetica", x_ticks=wide_x, y_ticks=wide_y,
                        x_tick_labels=tuple(f"{value:g}" for value in wide_x),
                        y_tick_labels=tuple(f"{value:g}" for value in wide_y))
view = PlotView(large_rulers, None, (1, 5, 0, 3))
ruler_box = view.plot_area(C.QRect(0, 0, 890, 681))
assert ruler_box.center().x() > 445 + 12
assert np.isclose(ruler_box.width() / ruler_box.height(), 36 / 29)
print("PASS manual data aspect follows viewport while a fixed plot-box aspect stays constant")


# The native instruction is a subtitle of the image axes. In a
# width-limited pane, unused height accommodates it without moving the image.
image_frame = C.QRect(0, 0, 700, 601)
for visible in (False, True):
    image_spec = PlotSpec("Selection", raster=raster, pixel_fonts=True,
                          axes_visible=visible, equal_data_units=True)
    image_view = PlotView(image_spec, None, (0, 96, 0, 72),
                          instruction="Click to select a point or drag an area.")
    assert image_view.instruction_font().pixelSize() == 13
    sample = G.QImage(16, 16, G.QImage.Format.Format_RGB32)
    with G.QPainter(sample) as painter:
        image_view.label_font(painter, "title")
        assert painter.font().pixelSize() == image_view.instruction_font().pixelSize()
    image_area = image_view.plot_area(image_frame)
    expected_center = (image_frame.height() / 2) + (0 if visible else 5)
    assert np.isclose(image_area.center().y(), expected_center), image_area
    assert np.isclose(image_area.width() / image_area.height(), 4 / 3)
    assert image_view.point_position(image_area, 48, 36) == image_area.center()
    wide_frame = C.QRect(0, 0, 1080, 660)
    wide_area = image_view.plot_area(wide_frame)
    assert wide_area.top() >= image_view.title_margin(wide_frame.width())
    assert np.isclose(wide_area.width() / wide_area.height(), 4 / 3)
    assert np.isclose(wide_area.center().x(), wide_frame.width() / 2)
source_raster = PlotSpec("", raster=raster, pixel_fonts=True, equal_data_units=True,
                         automatic_rulers=("x", "y"))
image_view = PlotView(source_raster, None, (.5, 8.5, .5, 6.5))
assert image_view.display_ticks("y", C.QRect(0, 0, 998, 780))[0] == (1., 2., 3., 4., 5., 6.)
subtitled_raster = PlotSpec("Values", raster=raster, pixel_fonts=True, equal_data_units=True,
                            automatic_rulers=("x", "y"))
image_view = PlotView(subtitled_raster, None, (.5, 8.5, .5, 6.5),
                      instruction="Click to select a point or drag an area.")
around_fit = [image_view.plot_area(C.QRect(0, 0, width, 781)) for width in (968, 1008, 1068)]
assert around_fit[0].width() < around_fit[2].width() < around_fit[1].width()
assert around_fit[0].top() > around_fit[1].top() > 0
assert all(np.isclose(box.width() / box.height(), 4 / 3) for box in around_fit)
print("PASS image subtitles preserve fixed-aspect fit and point geometry as pane size changes")






with TemporaryDirectory(prefix="LabKit area fill ") as directory:
    root = Path(directory)
    (root / "areaProbe.m").write_text(
        'function h = areaProbe(ax)\n'
        'h = area(ax,[4 2 3],[5 5 7],2,FaceColor=[1 0 0],EdgeColor="none");\n'
        'end\n', encoding="utf-8")
    code, _ = link(["areaProbe"], [root])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    handle = scope["ENTRIES"]["areaProbe"](axis)
    np.testing.assert_array_equal(handle["XData"], [4, 2, 3])
    np.testing.assert_array_equal(handle["YData"], [5, 5, 7])
    assert handle["BaseValue"] == 2
    view = PlotView.prepare(None, staged_plot_spec(axis), 1)
    image = G.QImage(350, 240, G.QImage.Format.Format_RGB32)
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    try:
        plot = view.plot_area(image.rect(), painter.fontMetrics())
        view.paint(painter, image.rect())
    finally:
        painter.end()
    assert image.pixelColor(view.point_position(plot, 2.5, 3).toPoint()) == G.QColor("red")
    assert image.pixelColor(view.point_position(plot, 3, 1.9).toPoint()) != G.QColor("red")
print("PASS compiled single-series area fill uses sorted coordinates and the explicit baseline")

with TemporaryDirectory(prefix="LabKit projected surface ") as folder:
    source = Path(folder, "surfaceProbe.m")
    source.write_text(
        """function mesh = surfaceProbe(ax)
mesh = surface(ax, [0 2 4], [0 3], [0 1 0; 2 3 2], [0 1 2; 1 2 3], ...
    DisplayName="Calibrated surface");
colormap(ax, [1 0 0; 0 0 1; 0 1 0]);
end

function setProfileView(ax)
view(ax, 0, 0);
end
""",
        encoding="utf-8",
    )
    references = set()
    code, _ = link(["surfaceProbe", "setProfileView"], [source.parent],
                   declared_sources={"setProfileView": (source, "setProfileView")},
                   target_references=references)
    assert "surface_geometry.py" in runtime_requirements(references)[0]
    assert "surface_geometry.py" not in runtime_requirements(set())[0]
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    mesh = scope["ENTRIES"]["surfaceProbe"](axis)
    np.testing.assert_array_equal(mesh["XData"].ravel(), [0, 2, 4])
    np.testing.assert_array_equal(mesh["ZData"], [[0, 1, 0], [2, 3, 2]])
    np.testing.assert_array_equal(mesh["CData"], [[0, 1, 2], [1, 2, 3]])
    top = staged_plot_spec(axis)
    assert len(top.paint_order) == 2
    np.testing.assert_allclose(top.paint_order[0].y, [0, 0, 3, 3], atol=1e-14)
    scope["ENTRIES"]["setProfileView"](axis, _m_nargout=0)
    profile = staged_plot_spec(axis)
    np.testing.assert_allclose(profile.paint_order[0].y, [0, 1, 3, 2], atol=1e-14)
    assert profile.paint_order[0].color == (1, 0, 0)
    assert profile.paint_order[1].color == (0, 0, 1)
    image = G.QImage(320, 240, G.QImage.Format.Format_RGB32)
    image.fill(G.QColor("white"))
    painter = G.QPainter(image)
    try:
        PlotView.prepare(None, profile, 0).paint(painter, image.rect())
    finally:
        painter.end()
    for expected in ("#ff0000", "#0000ff"):
        assert any(image.pixelColor(x, y).name() == expected
                   for x in range(0, image.width(), 4) for y in range(0, image.height(), 4))
    graphics_delete(mesh)
    assert not axis.paint_order
print("PASS compiled orthographic surface, original coordinates, camera projection and RGB paint")


with TemporaryDirectory(prefix="LabKit floating spacing ") as folder:
    source = Path(folder, "spacingProbe.m")
    source.write_text(
        """function [value, defaults, singleValue] = spacingProbe(x)
value = eps(x);
defaults = eps();
singleValue = eps("single");
end
""",
        encoding="utf-8",
    )
    code, _ = link(["spacingProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    spacing = scope["ENTRIES"]["spacingProbe"]
    assert spacing(np.int64(15), _m_nargout=3)[0] == np.spacing(15.)
    for dtype in (np.float32, np.float64):
        info = np.finfo(dtype)
        subnormal = np.nextafter(dtype(0), dtype(1))
        inputs = np.array([[0, -1, 2, info.max, info.tiny, subnormal, np.inf, np.nan]], dtype=dtype)
        values, defaults, single_value = spacing(inputs, _m_nargout=3)
        expected = np.array([[subnormal, info.eps, 2 * info.eps, np.ldexp(dtype(1), info.maxexp - 1 - info.nmant),
                              subnormal, subnormal, np.nan, np.nan]], dtype=dtype)
        assert values.dtype == dtype and isinstance(single_value, np.float32)
        np.testing.assert_array_equal(values, expected)
        assert defaults == 2. ** -52 and single_value == 2. ** -23
print("PASS compiled floating-point spacing at scalar, array and precision boundaries")


with TemporaryDirectory(prefix="LabKit graphics properties ") as folder:
    source = Path(folder, "propertyProbe.m")
    source.write_text(
        """function [capabilities, flags, label, selected, many, empty, palette] = propertyProbe(ax)
h = plot(ax,[1 2],[3 4],DisplayName="Trace");
group = gobjects(2,1);
group(1) = ax; group(2) = h;
flags = isprop(group,"DisplayName");
label = ax.XLabel;
capabilities = [isprop(ax,"Legend"), isprop(ax,"Box"), isprop(h,"XData"), ...
    isprop(h,"UnspecifiedProperty"), isprop(h,"xdata"), ...
    isprop(struct("XData",1),"XData"), isprop(label,"String")];
label.String = "Elapsed time";
h.XData = [2 4];
h.LineWidth = 2;
hold(ax,"on");
second = plot(ax,[5 6],[7 8]);
hold(ax,"off");
selected = get(h,"xdata");
many = get([h second],"XData");
empty = get(gobjects(0,1),"XData");
palette = cool(4);
end
""", encoding="utf-8")
    code, _ = link(["propertyProbe"], [source.parent])
    scope = {}
    exec(code, scope)
    axis = GraphicsAxis()
    capabilities, flags, label, selected, many, empty, palette = scope["ENTRIES"]["propertyProbe"](axis, _m_nargout=7)
    np.testing.assert_array_equal(capabilities, [True, True, True, False, True, False, True])
    np.testing.assert_array_equal(flags, [[False], [True]])
    line = axis.vectors[0]
    assert axis["XLabel"] is label and axis.x_label == "Elapsed time"
    assert tuple(line.x) == (2, 4) and line.width == 2 and line["DisplayName"] == "Trace"
    np.testing.assert_array_equal(selected, [2, 4])
    assert many.shape == (2, 1)
    np.testing.assert_array_equal(many[0], [2, 4])
    np.testing.assert_array_equal(many[1], [5, 6])
    assert empty.shape == (0, 0) and empty.dtype == float
    np.testing.assert_allclose(palette, [[0, 1, 1], [1/3, 2/3, 1], [2/3, 1/3, 1], [1, 0, 1]],
                               atol=np.finfo(float).eps, rtol=0)
print("PASS compiled property queries, handle collection reads and staged label/line edits")
