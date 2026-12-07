"""Validate compiled pixel and staged figure exports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from xml.etree import ElementTree

import numpy as np
from scipy.io import loadmat
from PySide6.QtGui import QImage
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from link_matlab import link, runtime_requirements
from matlab_subset import (Unsupported, close_figure, get_graphics_appdata, graphics_plot, is_float, is_graphics,
                           set_graphics_appdata, staged_axes, staged_figure, struct)

coverage = Path(__file__).resolve().parent
root = coverage.parents[2] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.resultFiles.exportOverlayImage"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
export = scope["ENTRIES"][entry]

for value in (1, 1.0, 1j, np.float32(1), np.array([1, 2])):
    assert is_float(value)
for value in (True, "1", np.uint8(1), np.array([1], dtype=np.int16)):
    assert not is_float(value)

rgb = np.array([-1, 0.5, 0.5 / 255, 1.5 / 255, 1, 2, np.nan,
                np.inf, -np.inf, 0.25, 0.75, 0]).reshape((2, 2, 3), order="F")
gray = np.array([[0, 42], [128, 255]], dtype=np.uint8)
expected = (
    [[(0, 255, 0), (1, 0, 191)], [(128, 255, 64), (2, 255, 0)]],
    [[(0, 0, 0), (42, 42, 42)], [(128, 128, 128), (255, 255, 255)]],
)
with TemporaryDirectory() as directory:
    target = Path(directory) / "export with spaces.png"
    for data, pixels in zip((rgb, gray), expected, strict=True):
        export(data, str(target))
        image = QImage(str(target))
        assert (image.height(), image.width()) == data.shape[:2]
        actual = [[image.pixelColor(x, y).getRgb()[:3] for x in range(image.width())]
                  for y in range(image.height())]
        assert actual == pixels, actual
print("PASS compiled DIC PNG export matches native RGB and grayscale pixels")

app = QApplication([])
figure = staged_figure("Visible", "off")
axis = staged_axes(figure)
axis["Title"]["String"] = "Export title"
axis["XTickLabel"] = np.array(["wide horizontal tick label", "next"])
baseline = axis["TightInset"]
axis["Title"]["FontSize"] = 30
axis["XTickLabelRotation"] = 45
measured = axis["TightInset"]
np.testing.assert_array_equal(measured[[0, 2]], baseline[[0, 2]])
assert measured[1] > baseline[1] and measured[3] > baseline[3]
assert axis["Title"]["Visible"] == "on"
close_figure(figure)
print("PASS staged axes tight inset responds to title size and tick rotation")


with TemporaryDirectory(prefix="LabKit label extent ") as directory:
    source = Path(directory, "labelProbe.m")
    source.write_text(
        """function [before,after] = labelProbe(label)
    units = label.Units;
    cleanup = onCleanup(@() set(label,'Units',units));
    label.Units = "pixels";
    before = label.Extent;
    label.Position = label.Position + [7 11 0];
    after = label.Extent;
    clear cleanup
    end
    """, encoding="utf-8",
    )
    label_code, _ = link(["labelProbe"], [source.parent])
label_scope = {}
exec(label_code, label_scope)
figure = staged_figure("Visible", "off")
axis = staged_axes(figure)
axis["Title"]["String"] = "Title over the plot"
axis["Title"]["Units"] = "normalized"
axis["Title"]["Position"] = [0.5, 1.02, 0]
axis["XLabel"]["String"] = "Horizontal label"
axis["YLabel"]["String"] = "Rotated vertical label"
for label_name, units in (("Title", "normalized"), ("XLabel", "data"), ("YLabel", "data")):
    label = axis[label_name]
    before, after = label_scope["ENTRIES"]["labelProbe"](label, _m_nargout=2)
    assert label["Units"] == units
    assert np.all(before[2:] > 0)
    np.testing.assert_allclose(after - before, [7, 11, 0, 0], rtol=0, atol=1e-12)
    assert (before[2] < before[3]) == (label_name == "YLabel")
close_figure(figure)
print("PASS compiled pixel label extent, placement, rotation and onCleanup unit restoration")
root = coverage.parents[2] / "apps" / "image_measurement" / "curvature"
entry = "curvature.resultFiles.writeOverlayPng"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
fit = struct(ok=True, xc_px=40., yc_px=35., R_px=18., R_show=18., unitLen="px",
             kappa_show=1 / 18, unitK="1/px", rmse_show=0.)
model = struct(imageData=np.linspace(0., 1., 80 * 70).reshape(70, 80),
               showStaticCurve=False, fit=fit, scaleBar=np.array([]))
with TemporaryDirectory() as directory:
    target = Path(directory) / "overlay with spaces.png"
    scope["ENTRIES"][entry](model, str(target))
    image = QImage(str(target)).convertToFormat(QImage.Format.Format_RGBA8888)
    assert image.dotsPerMeterX() == image.dotsPerMeterY() == round(300 / 0.0254)
    colors = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    red = (colors[:, :, 0] > 200) & (colors[:, :, 1] < 64) & (colors[:, :, 2] < 64)
    assert np.count_nonzero(red) > 100
    assert not app.topLevelWidgets()
print("PASS compiled Curvature renderer exports a 300 DPI overlay without opening a window")

with TemporaryDirectory(prefix="LabKit clipboard image ") as directory:
    root = Path(directory)
    (root / "copyProbe.m").write_text(
        'function copyProbe(path,contentType)\n'
        'fig = figure("Visible","off");\n'
        'ax = axes(fig);\n'
        'plot(ax,[0 1],[1 0],"r");\n'
        'exportgraphics(ax,path,"Resolution",144);\n'
        'copygraphics(fig,ContentType=contentType,Resolution=144);\n'
        'close(fig);\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["copyProbe"], [root])
    scope = {}
    exec(code, scope)
    copy = scope["ENTRIES"]["copyProbe"]
    destination = root / "reference.png"
    clipboard = Mock()
    with patch.object(QApplication, "clipboard", return_value=clipboard):
        copy(str(destination), "image")
        clipboard.setImage.assert_called_once()
        image = clipboard.setImage.call_args.args[0]
        reference = QImage(str(destination)).convertToFormat(image.format())
        assert (image.width(), image.height()) == (840, 630)
        assert image.dotsPerMeterX() == image.dotsPerMeterY() == round(144 / .0254)
        assert image == reference
        try:
            copy(str(destination), "vector")
        except Unsupported as error:
            assert "ContentType=image" in str(error)
        else:
            raise AssertionError("Accepted an unsupported vector clipboard request")
        clipboard.setImage.assert_called_once()
    assert not app.topLevelWidgets()
print("PASS compiled clipboard image matches staged PNG pixels and rejects vector output")

with TemporaryDirectory(prefix="LabKit graphics copy ") as directory:
    root = Path(directory)
    (root / "objectCopyProbe.m").write_text(
        'function [copied,children] = objectCopyProbe(ax,figureTarget,axesTarget)\n'
        'copied = copyobj(ax,figureTarget);\n'
        'children = copyobj(ax.Children,axesTarget);\n'
        'end\n', encoding="utf-8")
    code, _ = link(["objectCopyProbe"], [root])
    scope = {}
    exec(code, scope)
    source = staged_figure("Visible", "off")
    axis = staged_axes(source)
    axis.held = True
    axis.title = "Synthetic plot"
    axis["XLim"] = [0, 6]
    back = graphics_plot(axis, [1, 2], [3, 4], "Tag", "back")
    front = graphics_plot(axis, [2, 3], [4, 5], "Tag", "front")
    set_graphics_appdata(axis, "synthetic", True)
    set_graphics_appdata(front, "synthetic", True)
    target = staged_figure("Visible", "off")
    other_axes = staged_axes(staged_figure("Visible", "off"))
    existing = graphics_plot(other_axes, [1, 2], [0, 1], "Tag", "existing")
    copied, children = scope["ENTRIES"]["objectCopyProbe"](axis, target, other_axes, _m_nargout=2)
    assert target.axes == [copied] and copied.figure is target
    assert copied.title == axis.title and copied["XLim"].tolist() == [0, 6]
    assert [child.tag for child in copied["Children"]] == ["front", "back"]
    assert [child.tag for child in children] == ["front", "back"]
    assert other_axes.paint_order == [existing, children[1], children[0]]
    assert all(child.owner is copied for child in copied.vectors)
    assert all(child.owner is other_axes for child in children)
    assert get_graphics_appdata(copied, "synthetic").size == 0
    assert get_graphics_appdata(children[0], "synthetic").size == 0
    copied.vectors[0].x[0] = 99
    assert back.x == [1, 2] and children[1].x == [1, 2]
    close_figure(source)
    assert copied["Children"][0].tag == "front" and children[1].x == [1, 2]
print("PASS independent copied axes and children preserve paint order and drop application data")

with TemporaryDirectory(prefix="LabKit multi-panel export ") as directory:
    root = Path(directory)
    (root / "panelsProbe.m").write_text(
        'function [first,second,children] = panelsProbe(path,figPath)\n'
        'fig = figure(Visible="off",Units="pixels",MenuBar="none",ToolBar="none");\n'
        'fig.Position(3:4) = [400 360];\n'
        'ax = axes("Parent",fig,"Units","pixels","Position",[21 201 360 140]);\n'
        'plot(ax,[0 1],[0 1],"r",LineWidth=5);\n'
        'other = axes(Parent=fig,Units="pixels",Position=[21 21 360 140]);\n'
        'plot(other,[0 1],[1 0],Color=[0 0 1],LineWidth=5);\n'
        'zlabel(other,"Synthetic depth",Interpreter="none",FontSize=12);\n'
        'first = ax.Position; second = other.Position;\n'
        'children = findobj(fig,"Type","axes");\n'
        'exportgraphics(fig,path,"Resolution",96);\n'
        'savefig(fig,figPath);\n'
        'close(fig);\nend\n', encoding="utf-8")
    targets = set()
    code, _ = link(["panelsProbe"], [root], target_references=targets)
    assert runtime_requirements(targets) == ({"fig_export.py", "graphics_export.py"}, ["mat"])
    scope = {}
    exec(code, scope)
    destination = root / "two panels.png"
    fig_path = root / "editable panels.fig"
    first, second, children = scope["ENTRIES"]["panelsProbe"](str(destination), str(fig_path), _m_nargout=3)
    assert first.tolist() == [21, 201, 360, 140] and second.tolist() == [21, 21, 360, 140]
    assert [axis.pixel_position for axis in children] == [tuple(second), tuple(first)]
    assert not is_graphics(children).any()
    image = QImage(str(destination)).convertToFormat(QImage.Format.Format_RGBA8888)
    assert (image.width(), image.height()) == (400, 360)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(360, 400, 4)
    red = (pixels[:, :, 0] > 200) & (pixels[:, :, 2] < 80)
    blue = (pixels[:, :, 0] < 80) & (pixels[:, :, 2] > 200)
    assert np.count_nonzero(red[:180]) > 100 and not np.any(red[180:])
    assert np.count_nonzero(blue[180:]) > 100 and not np.any(blue[:180])
    figure_data = loadmat(fig_path, simplify_cells=True)["hgS_070000"]
    assert figure_data["type"] == "figure"
    assert figure_data["properties"]["Position"].tolist() == [1, 1, 400, 360]
    top, bottom = figure_data["children"]
    for panel, position, color in ((bottom, second, [0, 0, 1]), (top, first, [1, 0, 0])):
        assert panel["properties"]["Position"].tolist() == position.tolist()
        line = panel["children"][0]
        assert line["type"] == "graph2d.lineseries"
        assert line["properties"]["Color"].dtype.kind == "f" and line["properties"]["Color"].tolist() == color
    assert bottom["children"][-1]["properties"]["String"] == "Synthetic depth"
    assert bottom["children"][-1]["properties"]["FontSize"] == 12
    assert not app.topLevelWidgets()
print("PASS hidden multi-panel figure preserves layout and both series in PNG and editable FIG")

with TemporaryDirectory(prefix="LabKit vector and JPEG export ") as directory:
    root = Path(directory)
    (root / "formatsProbe.m").write_text(
        """function formatsProbe(vectorPath, imagePath, defaultPath)
fig = figure(Visible="off", Units="pixels", Color=[0 0 0]);
fig.Position(3:4) = [320 240];
ax = axes(fig);
plot(ax,[0 1],[0 1],"r",LineWidth=5);
if isMATLABReleaseOlderThan("R2025a")
    error("Legacy vector export selected unexpectedly");
else
    exportgraphics(fig, vectorPath, ContentType="vector", BackgroundColor="white", Padding="figure");
end
exportgraphics(fig, imagePath, "Resolution", 144, "BackgroundColor", "white", "Padding", "figure");
fig.Position(3:4) = [320 200];
exportgraphics(fig, defaultPath, "Padding", "figure");
close(fig);
end
""", encoding="utf-8")
    code, _ = link(["formatsProbe"], [root])
    scope = {}
    exec(code, scope)
    vector, raster = root / "plot with spaces.svg", root / "plot with spaces.jpg"
    default = root / "default resolution.png"
    scope["ENTRIES"]["formatsProbe"](str(vector), str(raster), str(default))
    default_image = QImage(str(default))
    assert (default_image.width(), default_image.height()) == (500, 313)
    assert default_image.dotsPerMeterX() == round(150 / .0254)
    document = ElementTree.parse(vector).getroot()
    svg = "{http://www.w3.org/2000/svg}"
    assert document.tag == svg + "svg" and document.get("viewBox") == "0 0 320 240"
    assert any(node.get("stroke") == "#ff0000" for node in document.iter())
    assert not list(document.iter(svg + "image"))
    assert QSvgRenderer(str(vector)).isValid()

    image = QImage(str(raster)).convertToFormat(QImage.Format.Format_RGB888)
    assert (image.width(), image.height()) == (480, 360)
    assert min(image.pixelColor(0, 0).getRgb()[:3]) >= 250
    colors = np.frombuffer(image.constBits(), np.uint8).reshape(360, 480, 3)
    assert np.count_nonzero((colors[:, :, 0] > 200) & (colors[:, :, 1] < 80)) > 100
    assert not app.topLevelWidgets()
print("PASS compiled full-canvas SVG vectors and resolution-scaled JPEG output")


with TemporaryDirectory(prefix="LabKit graphics handle vectors ") as directory:
    root = Path(directory)
    (root / "handleVectorProbe.m").write_text(
        """function [axesAndLine, present, existing, selected, dimensions, scalars] = handleVectorProbe(ax)
axesAndLine = gobjects(3,1);
line = plot(ax,[0 1],[0 1]);
axesAndLine(1) = ax;
axesAndLine(3) = line;
present = isgraphics(axesAndLine);
existing = isvalid(axesAndLine);
selected = axesAndLine(present);
dimensions = [size(gobjects(0)); size(gobjects(0,1)); size(gobjects(1,0)); size(selected)];
scalars = [isscalar(ax), isscalar(axesAndLine(2))];
end
""", encoding="utf-8")
    code, _ = link(["handleVectorProbe"], [root])
    scope = {}
    exec(code, scope)
    figure = staged_figure("Visible", "off")
    axis = staged_axes(figure)
    try:
        handles, present, existing, selected, dimensions, scalars = (
            scope["ENTRIES"]["handleVectorProbe"](axis, _m_nargout=6))
        assert handles.shape == (3, 1) and selected.shape == (2, 1)
        assert selected[0] is axis and selected[1] is handles[2]
        np.testing.assert_array_equal(present, [[True], [False], [True]])
        np.testing.assert_array_equal(existing, [[True], [True], [True]])
        np.testing.assert_array_equal(dimensions, [[0, 0], [0, 1], [1, 0], [2, 1]])
        assert np.asarray(scalars).all()
    finally:
        close_figure(figure)
print("PASS compiled graphics handle column, mixed assignment and shape-preserving masks")


with TemporaryDirectory(prefix="LabKit legacy print ") as directory:
    root = Path(directory)
    (root / "printProbe.m").write_text(
        """function printProbe(fig, destination, device, resolution)
    previous = fig.InvertHardcopy;
    cleanup = onCleanup(@() restore(fig, previous));
    fig.PaperPositionMode = "auto";
    fig.InvertHardcopy = "off";
    if device == "-dsvg"
        print(fig,char(destination),char(device));
    else
        print(fig,char(destination),char(device),char(resolution));
    end
    clear cleanup
    end

    function restore(fig, invert)
    fig.InvertHardcopy = invert;
    end
    """, encoding="utf-8",
    )
    print_code, _ = link(["printProbe"], [root])
    print_scope = {}
    exec(print_code, print_scope)
    print_figure = print_scope["ENTRIES"]["printProbe"]
    figure = staged_figure("Visible", "off", "Color", [0.2, 0.3, 0.4])
    figure["Position"] = [1, 1, 360, 260]
    axis = staged_axes(figure)
    graphics_plot(axis, [0, 1], [1, 0], "r")
    print_figure(figure, str(root / "legacy raster"), "-dpng", "-r144")
    raster = QImage(str(root / "legacy raster.png"))
    assert (raster.width(), raster.height()) == (540, 390)
    assert raster.dotsPerMeterX() == round(144 / .0254)
    assert raster.pixelColor(0, 0).getRgb()[:3] == (51, 77, 102)
    print_figure(figure, str(root / "legacy vector"), "-dsvg", "")
    svg = ElementTree.parse(root / "legacy vector.svg").getroot()
    assert svg.get("viewBox") == "0 0 360 260"
    assert any(node.tag.endswith(("}path", "}polyline")) for node in svg.iter())
    print_figure(figure, str(root / "legacy photo.jpeg"), "-djpeg", "-r96")
    assert QImage(str(root / "legacy photo.jpeg")).height() == 260
    assert figure["InvertHardcopy"] == "on"
    close_figure(figure)
print("PASS compiled legacy print device selection, filename, DPI, background and cleanup")
