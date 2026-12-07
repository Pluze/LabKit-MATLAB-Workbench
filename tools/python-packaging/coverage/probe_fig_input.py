"""Compare data-only R2025a FIG decoding with a native synthetic reference."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from matio import load_from_mat
from scipy.io import loadmat
from link_matlab import link, runtime_requirements
from matlab_subset import NumericalError, Unsupported, is_graphics, mapped_raster
from plot_runtime import staged_plot_spec
from workbench import Unsupported as RenderUnsupported


def single_primitive(path, expected_class):
    data = load_from_mat(path, variable_names=["hgM_080000"])
    objects = data["hgM_080000"]["GraphicsObjects"].item()
    assert objects.classname == "matlab.graphics.internal.figfile.GraphicsObjects"
    figure = objects.properties["Format3Data"]
    assert figure.classname == "matlab.ui.Figure"
    axis = figure.properties["matlab.ui.container.Container.SerializableChildren"]
    assert axis.classname == "matlab.graphics.axis.Axes"
    container = axis.properties["ChildContainer_I"]
    primitive = container.properties["matlab.graphics.primitive.world.Group.SerializableChildren"]
    assert primitive.classname == expected_class
    return axis.properties, primitive.properties


def line_snapshot(path):
    axes, line = single_primitive(path, "matlab.graphics.chart.primitive.Line")
    return {
        "x": line["XData_I"].ravel().tolist(),
        "y": line["YData_I"].ravel().tolist(),
        "color": line["Color_I"].ravel().tolist(),
        "width": float(line["LineWidth_I"].item()),
        "style": line["LineStyle_I"].item(),
        "label": line["DisplayName_I"].item(),
        "title": axes["Title_IS"].properties["String_I"].item(),
        "xlim": axes["XRuler_I"].properties["Limits_I"].ravel().tolist(),
        "ylim": axes["YRuler_I"].properties["Limits_I"].ravel().tolist(),
    }


def raster_snapshot(path):
    axes, image = single_primitive(path, "matlab.graphics.primitive.Image")
    return {
        "pixels": image["CData_I"].tolist(),
        "type": image["CData_I"].dtype.name,
        "ydir": axes["YRuler_I"].properties["Direction_I"].item(),
    }


def verify_linked_reader(directory, reference):
    with TemporaryDirectory(prefix="LabKit FIG link ") as folder:
        root = Path(folder)
        (root / "figureProbe.m").write_text(
            "function [figureValue,axesValue,parent] = figureProbe(path)\n"
            "figureValue = openfig(path,'invisible');\n"
            "assert(figureValue.Units == \"pixels\" && figureValue.Visible == \"off\");\n"
            "figureValue.Units = \"pixels\";\n"
            "axesValue = findobj(figureValue,'Type','axes');\n"
            "axesValue = axesValue(true(size(axesValue)));\n"
            "parent = ancestor(axesValue(1),'figure');\n"
            "end\n", encoding="utf-8")
        (root / "paletteProbe.m").write_text(
            """function [values, diagnostic] = paletteProbe(ax)
diagnostic = "";
try
    values = colormap(ax);
catch err
    values = [];
    diagnostic = string(err.identifier);
end
end
""", encoding="utf-8")
        (root / "closeProbe.m").write_text(
            "function value = closeProbe(figureValue)\n"
            "delete(figureValue);\n"
            "value = isvalid(figureValue);\n"
            "end\n", encoding="utf-8")
        (root / "saveProbe.m").write_text(
            "function saveProbe(figureValue,path)\n"
            "savefig(figureValue,path);\n"
            "end\n", encoding="utf-8")
        (root / "overlayProbe.m").write_text(
            """function [handles, filtered, raster] = overlayProbe(ax)
hold(ax,"on");
plot(ax,[2 4],[5 7],"k",DisplayName="Measurement trace");
hold(ax,"off");
handles = flipud(allchild(ax));
filtered = handles;
filtered(filtered == handles(1)) = [];
raster = retainHandle(handles(1));
end

function result = retainHandle(handle)
result = handle;
end
""", encoding="utf-8")
        (root / "heldImageProbe.m").write_text(
            """function heldImageProbe(path)
fig = figure(Visible="off");
ax = axes(fig);
ax.XLim = [0 8];
ax.YLim = [2 10];
ax.CLim = [0 1];
colormap(ax, [1 0 0; 0 0 1; 0 1 0]);
hold(ax, "on");
h = image(ax, CData=zeros(2));
h.XData = [2 4];
h.YData = [5 7];
h.CData = [0.5 1.5; 2 3];
h.CDataMapping = "scaled";
h.AlphaData = 1;
hold(ax, "off");
savefig(fig, path);
close(fig);
end
""", encoding="utf-8")
        (root / "imageCopyProbe.m").write_text(
            """function [copied, dst] = imageCopyProbe(ax)
figureValue = figure(Visible="off");
dst = axes(figureValue);
colormap(dst, colormap(ax));
dst.CLim = ax.CLim;
children = allchild(ax);
children = children(:);
children(ismember(children, [ax.Title; ax.XLabel; ax.YLabel; ax.ZLabel])) = [];
copied = copyobj(children, dst);
end
""", encoding="utf-8")
        (root / "multiPanelProbe.m").write_text(
            """function multiPanelProbe(path)
fig = figure(Visible="off",Units="pixels");
first = axes(fig,Units="pixels",Position=[10 100 160 70]);
second = axes(fig,Units="pixels",Position=[10 10 160 70]);
hold(first,"on");
first.Tag = "first-panel";
first.Title.String = "Synthetic title";
first.Title.FontSize = 23;
first.Title.FontName = "Courier New";
first.Title.FontWeight = "normal";
first.XTickLabelRotation = 25;
first.YTickLabelRotation = 35;
first.ZLim = [-2 4];
first.ZTick = [-2 1 4];
first.ZTickLabel = {'low','mid','high'};
first.ZTickLabelRotation = -35;
first.CLim = [2 6];
first.XTick = [0 1];
first.XTickLabel = {'x_0','x_1'};
first.TickLabelInterpreter = "none";
first.XAxisLocation = "top";
first.YAxisLocation = "right";
first.TickLength = [.035 .07];
first.TickDir = "both";
first.XColor = [.8 .1 .2];
first.YColor = [.2 .4 .7];
first.ZColor = "none";
first.Color = "none";
first.XGrid = "on";
first.YMinorGrid = "on";
first.ZGrid = "on";
first.ZMinorGrid = "on";
first.MinorGridAlpha = .45;
first.DataAspectRatio = [2 1 1];
first.ColorOrder = [.1 .3 .5; .8 .2 .4];
first.ColorOrderIndex = 1;
colormap(first,[1 0 0; 0 0 1]);
second.PlotBoxAspectRatio = [3 2 1];
plot(first,[0 1],[1 2],DisplayName="first");
plot(first,[0 1],[8 9],DisplayName="front");
plot(second,[0 1],[3 4],DisplayName="second");
savefig(fig,path);
close(fig);
end
""", encoding="utf-8")
        targets = set()
        generated, _ = link(["figureProbe", "closeProbe", "saveProbe", "multiPanelProbe", "overlayProbe", "paletteProbe", "imageCopyProbe", "heldImageProbe"], [root], target_references=targets)
        assert runtime_requirements(targets) == ({"fig_runtime.py", "fig_export.py", "surface_geometry.py"},
                                                ["mat", "mat-objects"])
        scope = {}
        exec(generated, scope)
        load = scope["ENTRIES"]["figureProbe"]
        figure, axes, parent = load(str(directory / "line.fig"), _m_nargout=3)
        axis, = axes
        assert parent is figure
        line, = axis.vectors
        assert is_graphics(figure, "figure") and is_graphics(axis, "axes")
        assert axis["Tag"] == ""
        query_palette = scope["ENTRIES"]["paletteProbe"]
        values, diagnostic = query_palette(axis, _m_nargout=2)
        assert values.size == 0 and diagnostic == "labkit:python:ColormapUnavailable"
        native_axes, _ = single_primitive(directory / "line.fig", "matlab.graphics.chart.primitive.Line")
        for dimension in ("X", "Y", "Z"):
            ruler = native_axes[f"{dimension}Ruler_I"].properties
            np.testing.assert_array_equal(axis[f"{dimension}Tick"], ruler["TickValues_I"].ravel())
            if "TickLabels_I" in ruler:
                assert list(axis[f"{dimension}TickLabel"]) == [item.item() for item in ruler["TickLabels_I"].flat]
        assert {"x": line.x, "y": line.y, "color": list(line.color), "width": line.width,
                "style": line.appearance.style, "label": line.display_name, "title": axis.title,
                "xlim": axis["XLim"].tolist(), "ylim": axis["YLim"].tolist()} == reference
        editable_line = directory / "editable line.fig"
        scope["ENTRIES"]["saveProbe"](figure, str(editable_line))
        restored, (restored_axis,), _ = load(str(editable_line), _m_nargout=3)
        restored_line, = restored_axis.vectors
        assert restored_line.x == line.x and restored_line.y == line.y
        assert restored_line.color == line.color and restored_line.appearance == line.appearance
        assert restored_axis.title == axis.title
        np.testing.assert_array_equal(restored_axis["XLim"], axis["XLim"])
        assert not scope["ENTRIES"]["closeProbe"](restored)
        assert not scope["ENTRIES"]["closeProbe"](figure)
        assert not is_graphics(axis) and not is_graphics(line)
        surface_figure, (surface_axis,), _ = load(str(directory / "surface.fig"), _m_nargout=3)
        mesh, = surface_axis.paint_order
        assert is_graphics(mesh, "surface")
        assert surface_axis.view_angles == (25., 40.)
        assert surface_axis.surface_color_limits == (-1., 1.)
        assert surface_axis.z_label == "Height"
        np.testing.assert_array_equal(mesh["XData"].ravel(), [0, 2, 4])
        np.testing.assert_array_equal(mesh["YData"].ravel(), [0, 3])
        np.testing.assert_array_equal(mesh["ZData"], [[0, 1, 0], [2, 3, 2]])
        np.testing.assert_array_equal(mesh["CData"], [[0, 1, 2], [1, 2, 3]])
        assert {patch.color for patch in staged_plot_spec(surface_axis).paint_order} == {(0, 0, 1), (0, 1, 0)}
        destination = directory / "editable surface.fig"
        scope["ENTRIES"]["saveProbe"](surface_figure, str(destination))
        saved = loadmat(destination, simplify_cells=True)["hgS_070000"]["children"]
        grid, *_ = saved["children"]
        assert grid["type"] == "surface"
        for property_name in ("XData", "YData", "ZData", "CData"):
            np.testing.assert_array_equal(grid["properties"][property_name], mesh[property_name].squeeze())
        np.testing.assert_array_equal(saved["properties"]["View"], [25, 40])
        np.testing.assert_array_equal(saved["properties"]["CLim"], [-1, 1])
        np.testing.assert_array_equal(saved["properties"]["Colormap"], surface_axis.colormap)
        reopened_surface, (reopened_axis,), _ = load(str(destination), _m_nargout=3)
        reopened_mesh, = reopened_axis.paint_order
        for property_name in ("XData", "YData", "ZData", "CData"):
            np.testing.assert_array_equal(reopened_mesh[property_name], mesh[property_name])
        assert reopened_axis.view_angles == surface_axis.view_angles
        assert reopened_axis.surface_color_limits == surface_axis.surface_color_limits
        assert staged_plot_spec(reopened_axis).paint_order[0].color == staged_plot_spec(surface_axis).paint_order[0].color
        assert not scope["ENTRIES"]["closeProbe"](reopened_surface)
        assert not scope["ENTRIES"]["closeProbe"](surface_figure)
        assert not is_graphics(mesh)
        panels_path = directory / "editable panels.fig"
        scope["ENTRIES"]["multiPanelProbe"](str(panels_path))
        panels, axes_in_front_order, _ = load(str(panels_path), _m_nargout=3)
        front, back = axes_in_front_order
        assert front.pixel_position == (10, 10, 160, 70)
        assert back.pixel_position == (10, 100, 160, 70)
        assert front["Tag"] == "" and back["Tag"] == "first-panel"
        assert back["Title"]["String"] == "Synthetic title" and back["Title"]["FontSize"] == 23
        assert back["Title"]["FontName"] == "Courier New" and back["Title"]["FontWeight"] == "normal"
        assert back["XTickLabelRotation"] == 25 and back["YTickLabelRotation"] == 35
        assert back["ZScale"] == "linear" and back["XDir"] == back["ZDir"] == "normal"
        np.testing.assert_array_equal(back["ZLim"], [-2, 4])
        np.testing.assert_array_equal(back["ZTick"], [-2, 1, 4])
        assert back["ZTickLabel"] == ["low", "mid", "high"] and back["ZTickLabelRotation"] == -35
        np.testing.assert_array_equal(back["CLim"], [2, 6])
        assert back["TickLabelInterpreter"] == "none"
        assert back["XAxisLocation"] == "top" and back["YAxisLocation"] == "right"
        np.testing.assert_array_equal(back["TickLength"], [.035, .07])
        assert back["TickDir"] == "both" and staged_plot_spec(back).tick_length == .035
        np.testing.assert_array_equal(back["XAxis"]["Color"], [.8, .1, .2])
        np.testing.assert_array_equal(back["YAxis"]["Color"], [.2, .4, .7])
        assert back["ZColor"] == "none"
        assert back["Color"] == "none" and staged_plot_spec(back).background is None
        assert all(back[name] == "on" for name in ("XGrid", "YMinorGrid", "ZGrid", "ZMinorGrid"))
        assert staged_plot_spec(back).minor_grid_alpha == .45
        assert back["DataAspectRatioMode"] == "manual"
        assert front["PlotBoxAspectRatioMode"] == "manual"
        assert staged_plot_spec(back).data_aspect == (2., 1.)
        np.testing.assert_array_equal(back["ColorOrder"], [[.1, .3, .5], [.8, .2, .4]])
        assert back["ColorOrderIndex"] == 1
        values, diagnostic = query_palette(back, _m_nargout=2)
        np.testing.assert_array_equal(values, [[1, 0, 0], [0, 0, 1]])
        assert diagnostic == ""
        assert tuple(line.color for line in back.vectors) == ((.1, .3, .5), (.8, .2, .4))
        assert staged_plot_spec(front).box_aspect == 1.5
        assert staged_plot_spec(back).x_tick_labels == ("x_0", "x_1")
        back["TickLabelInterpreter"] = "tex"
        try:
            staged_plot_spec(back)
        except RenderUnsupported as error:
            assert "without markup" in str(error)
        else:
            raise AssertionError("TeX tick markup was silently rendered as literal text")
        assert tuple(line.display_name for line in front.paint_order) == ("second",)
        assert tuple(line.display_name for line in back.paint_order) == ("first", "front")
        assert not scope["ENTRIES"]["closeProbe"](panels)
        for filename, mode, pixels, rgb in (
                ("indexed.fig", "direct", np.array([[0, 1], [2, 9]], dtype=np.uint8),
                 [[[255, 0, 0], [0, 0, 255]], [[0, 255, 0], [0, 255, 0]]]),
                ("scaled.fig", "scaled", np.array([[-2., -.5], [.25, 2.]]),
                 [[[255, 0, 0], [255, 0, 0]], [[0, 0, 255], [0, 255, 0]]]),
                ("default-scaled.fig", "scaled", np.array([[.5, 1.5], [2., 3.]]),
                 [[[0, 0, 255], [0, 255, 0]], [[0, 255, 0], [0, 255, 0]]]),
        ):
            image_figure, (image_axis,), _ = load(str(directory / filename), _m_nargout=3)
            image = image_axis.raster_handle
            assert is_graphics(image, "image") and image["CDataMapping"] == mode
            assert image["Type"] == "image" and image["Parent"] is image_axis
            assert image["Visible"] == image["HandleVisibility"] == "on"
            assert image["AlphaData"] == 1 and image["AlphaDataMapping"] == "none"
            assert image["Interpolation"] == "nearest"
            assert image["CData"].dtype == pixels.dtype
            np.testing.assert_array_equal(image["CData"], pixels)
            np.testing.assert_array_equal(image["XData"].ravel(), [2, 4])
            np.testing.assert_array_equal(image["YData"].ravel(), [5, 7])
            assert image_axis.raster_domain == (1, 5, 4, 8)
            assert image_axis.reverse_y
            np.testing.assert_array_equal(mapped_raster(image_axis), rgb)
            handles, filtered, raster = scope["ENTRIES"]["overlayProbe"](image_axis, _m_nargout=3)
            assert raster is image and handles[0] is image and handles[1].display_name == "Measurement trace"
            assert filtered == [handles[1]] and is_graphics(image)
            copied, copied_axis = scope["ENTRIES"]["imageCopyProbe"](image_axis, _m_nargout=2)
            assert copied[-1] is not image and copied[-1]["Parent"] is copied_axis
            assert copied[-1] is copied_axis.raster_handle
            assert copied[0] is copied_axis.paint_order[0]
            assert copied_axis.raster_domain == image_axis.raster_domain
            assert not np.shares_memory(copied_axis.raster_handle.data, image.data)
            np.testing.assert_array_equal(mapped_raster(copied_axis), rgb)
            output = directory / f"editable {filename}"
            scope["ENTRIES"]["saveProbe"](image_figure, str(output))
            editable, (editable_axis,), _ = load(str(output), _m_nargout=3)
            assert editable_axis.raster_domain == image_axis.raster_domain
            assert editable_axis.reverse_y
            assert editable_axis.raster_handle["CDataMapping"] == mode
            assert editable_axis.raster_handle["CData"].dtype == pixels.dtype
            np.testing.assert_array_equal(editable_axis.raster_handle["CData"], pixels)
            np.testing.assert_array_equal(mapped_raster(editable_axis), rgb)
            trace, = editable_axis.vectors
            assert trace.display_name == "Measurement trace" and tuple(trace.x) == (2, 4) and tuple(trace.y) == (5, 7)
            assert not scope["ENTRIES"]["closeProbe"](editable)
            assert not scope["ENTRIES"]["closeProbe"](image_figure)
        held = directory / "editable held image.fig"
        scope["ENTRIES"]["heldImageProbe"](str(held))
        held_figure, (held_axis,), _ = load(str(held), _m_nargout=3)
        np.testing.assert_array_equal(held_axis.raster_handle["CData"], [[.5, 1.5], [2., 3.]])
        assert held_axis.raster_handle["CDataMapping"] == "scaled"
        assert held_axis.raster_domain == (1, 5, 4, 8)
        assert held_axis.x_bounds == (0, 8) and held_axis.y_bounds == (2, 10)
        np.testing.assert_array_equal(held_axis["CLim"], [0, 1])
        np.testing.assert_array_equal(mapped_raster(held_axis), [[[0, 0, 255], [0, 255, 0]],
                                                                 [[0, 255, 0], [0, 255, 0]]])
        assert not scope["ENTRIES"]["closeProbe"](held_figure)
        corrupt = root / "corrupt.fig"
        corrupt.write_bytes(b"not a MAT file")
        for path, error_type in ((directory / "raster.fig", Unsupported), (corrupt, NumericalError)):
            try:
                load(str(path), _m_nargout=3)
            except error_type:
                pass
            else:
                raise AssertionError(f"Unexpectedly linked {path.name}")
    print("PASS linked FIG lines, surfaces, indexed and scaled images, editable exports and disposal")


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    reference = json.loads((directory / "figure-reference.json").read_text(encoding="utf-8"))
    assert line_snapshot(directory / "line.fig") == reference["line"]
    assert raster_snapshot(directory / "raster.fig") == reference["raster"]
    print("PASS data-only FIG line, axes limits, title, styling, raster pixels and Y direction")
    verify_linked_reader(directory, reference["line"])
