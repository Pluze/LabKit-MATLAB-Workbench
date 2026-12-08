"""Decode the supported FIG objects into data-backed graphics handles."""
from pathlib import Path

from matio import load_from_mat
from matio.utils.matclass import MatReadError, MatlabOpaque
import numpy as np

from matlab_subset import (GraphicsHandles, graphics_colormap, graphics_image, graphics_legend, graphics_line,
                           graphics_set_color_limits, graphics_surface, graphics_text, graphics_view, pixel_rectangle,
                           staged_axes, staged_figure)
from matlab_values import Cell, NumericalError, Unsupported

FIGURE_CHILDREN = "matlab.ui.container.Container.SerializableChildren"
AXES_CHILDREN = "matlab.graphics.primitive.world.Group.SerializableChildren"


def properties(value, classname):
    if not isinstance(value, MatlabOpaque) or value.classname != classname or not isinstance(value.properties, dict):
        raise Unsupported(f"FIG import requires {classname}")
    return value.properties


def scalar(values, name, default):
    value = values.get(name, default)
    array = np.asarray(value)
    if array.size != 1:
        raise Unsupported(f"FIG property {name} must be scalar")
    return array.item()


def read_label(axis, role, value):
    if value is None or isinstance(value, MatlabOpaque) and value.classname == "matlab.graphics.GraphicsPlaceholder":
        return
    text = properties(value, "matlab.graphics.primitive.Text")
    options = ("FontSize", scalar(text, "FontSize_I", None)) if "FontSize_I" in text else ()
    graphics_text(axis, role, scalar(text, "String_I", ""), *options)
    read_label_font(axis, role, text, "_I")


def read_label_font(axis, role, values, suffix=""):
    label = axis[{"title": "Title", "x_label": "XLabel", "y_label": "YLabel", "z_label": "ZLabel"}[role]]
    for name in ("FontName", "FontWeight"):
        if name + suffix in values:
            label[name] = scalar(values, name + suffix, None)
    if suffix and "FontWeight_I" not in values and scalar(values, "FontWeightMode", "auto") == "manual":
        label["FontWeight"] = "normal"


SURFACE_CLASS = "matlab.graphics.primitive.Surface"
NUMERIC_RULER = "matlab.graphics.axis.decorator.NumericRuler"
LINE_CLASS = "matlab.graphics.chart.primitive.Line"
GENERIC_DATA_CLASS = "matlab.graphics.primitive.Data"


IMAGE_CLASS = "matlab.graphics.primitive.Image"


def read_image_axes(axis, source_axes, child):
    image = properties(child, IMAGE_CLASS)
    if (scalar(image, "Visible_I", "on") != "on"
            or np.size(image.get("AlphaData_I", 1)) != 1
            or scalar(image, "AlphaData_I", 1) != 1):
        raise Unsupported("FIG image import requires an opaque visible raster")
    mapping = scalar(image, "CDataMapping_I", "direct")
    pixels = image["CData_I"]
    graphics_image(axis, "XData", image["XData_I"], "YData", image["YData_I"],
                   "CData", pixels, "CDataMapping", mapping)
    if np.ndim(pixels) == 2:
        if axis.colormap is None:
            raise Unsupported("FIG indexed images require an explicitly stored colormap")
        if mapping == "scaled":
            color = properties(source_axes["ColorSpace_I"], "matlab.graphics.axis.colorspace.MapColorSpace")
            # MATLAB omits the default even when the axes are in manual mode.
            graphics_set_color_limits(axis, color.get("CLim_I", (0, 1)))


def read_surface(axis, source_axes, child):
    surface = properties(child, SURFACE_CLASS)
    if (scalar(surface, "FaceColor_I", "flat") != "flat"
            or scalar(surface, "FaceAlpha_I", 1.) != 1.
            or scalar(surface, "EdgeAlpha_I", 1.) != 1.
            or scalar(surface, "FaceLighting_I", "none") != "none"
            or scalar(surface, "EdgeLighting_I", "none") != "none"
            or scalar(surface, "CDataMapping_I", "scaled") != "scaled"
            or scalar(surface, "Visible_I", "on") != "on"
            or "EdgeColor_I" in surface or "LineStyle_I" in surface or "LineWidth_I" in surface):
        raise Unsupported("FIG surface import requires the default flat, opaque mesh style")
    if (scalar(source_axes, "Projection_I", "orthographic") != "orthographic"
            or any(scalar(source_axes, name, "auto") == "manual" for name in
                   ("CameraPositionMode", "CameraTargetMode", "CameraUpVectorMode", "CameraViewAngleMode"))):
        raise Unsupported("FIG surface import requires the orthographic axes view")
    for dimension in ("X", "Y", "Z"):
        ruler = properties(source_axes[f"{dimension}Ruler_I"], NUMERIC_RULER)
        if (scalar(ruler, "Scale_I", "linear") != "linear"
                or scalar(ruler, "Direction_I", "normal") != "normal"
                or scalar(ruler, "LimitsMode", "auto") != "auto"):
            raise Unsupported("FIG surface import requires forward linear rulers with automatic limits")
        read_label(axis, dimension.lower() + "_label", ruler.get("Label_IS"))
    view = np.asarray(source_axes.get("View_I", (0., 90.))).ravel()
    if view.size != 2:
        raise Unsupported("FIG surface requires azimuth and elevation")
    graphics_view(axis, *view)
    graphics_surface(axis, *(surface[name] for name in ("XData_I", "YData_I", "ZData_I", "CData_I")),
                     "DisplayName", scalar(surface, "DisplayName_I", ""))
    if np.ndim(surface["CData_I"]) == 2:
        if axis.colormap is None:
            raise Unsupported("FIG scalar surfaces require an explicitly stored colormap")
        color = properties(source_axes["ColorSpace_I"], "matlab.graphics.axis.colorspace.MapColorSpace")
        graphics_set_color_limits(axis, color["CLim_I"])


def legacy_node(node, expected=None):
    kind, _, raw_properties, children, special = node
    kind = scalar({"type": kind}, "type", "")
    if not isinstance(kind, str) or expected is not None and kind != expected:
        raise Unsupported(f"FIG hierarchy requires {expected}")
    if raw_properties.size != 1 or raw_properties.dtype.names is None:
        raise Unsupported("FIG hierarchy requires scalar graphics properties")
    values = {key: raw_properties[key].item() for key in raw_properties.dtype.names}
    return kind, values, children.ravel().tolist(), np.asarray(special).ravel()


def require_legacy_properties(values, supported):
    extra = values.keys() - set(supported.split())
    if extra:
        raise Unsupported(f"Editable FIG has unlinked properties: {', '.join(sorted(extra))}")


def legacy_text(values, key, default=""):
    value = values.get(key, default)
    return default if not np.size(value) else scalar(values, key, default)


def legacy_color(value):
    data = np.asarray(value)
    return data.item() if data.size == 1 else data.ravel()


def read_legacy_line(axis, values):
    require_legacy_properties(values, "XData YData Color LineWidth LineStyle Marker MarkerSize "
                             "MarkerEdgeColor MarkerFaceColor DisplayName Tag Visible HandleVisibility")
    marker_edge = legacy_color(values.get("MarkerEdgeColor", "auto"))
    if isinstance(marker_edge, str) and marker_edge == "auto":
        marker_edge = None
    graphics_line(axis, values["XData"], values["YData"],
                  "Color", legacy_color(values["Color"]),
                  "LineWidth", scalar(values, "LineWidth", .5),
                  "LineStyle", legacy_text(values, "LineStyle", "-"),
                  "Marker", legacy_text(values, "Marker", "none"),
                  "MarkerSize", scalar(values, "MarkerSize", 6),
                  "MarkerEdgeColor", marker_edge,
                  "MarkerFaceColor", legacy_color(values.get("MarkerFaceColor", "none")),
                  "DisplayName", legacy_text(values, "DisplayName"),
                  "Tag", legacy_text(values, "Tag"),
                  "Visible", legacy_text(values, "Visible", "on"),
                  "HandleVisibility", legacy_text(values, "HandleVisibility", "on"), primitive=False)


def read_legacy_axes(figure, node):
    _, values, children, special = legacy_node(node, "axes")
    require_legacy_properties(values, "Units Position Tag Title XLabel YLabel ZLabel XScale YScale YDir "
                             "Box Visible Layer XGrid YGrid ZGrid XMinorGrid YMinorGrid ZMinorGrid XMinorTick YMinorTick GridAlpha MinorGridAlpha TickDir XTickLabelRotation YTickLabelRotation ZTickLabelRotation "
                             "TickLabelInterpreter XAxisLocation YAxisLocation FontSize FontName LineWidth XLim YLim XTick YTick ZTick "
                             "TickLength XTickLabel YTickLabel ZTickLabel Color XColor YColor ZColor ColorOrder ColorOrderIndex DataAspectRatio DataAspectRatioMode PlotBoxAspectRatio PlotBoxAspectRatioMode View Colormap CLim ZLim")
    if "Position" in values:
        axis = staged_axes(figure, "Units", legacy_text(values, "Units"), "Position", values["Position"])
    else:
        axis = staged_axes(figure)
    axis["Tag"] = legacy_text(values, "Tag")
    if "ZLim" in values:
        axis["ZLim"] = values["ZLim"]
    label_positions = dict(zip(special.tolist(), ("title", "x_label", "y_label", "z_label"), strict=True))
    axis.held = True
    for index, child in enumerate(children, 1):
        kind, props, nested, _ = legacy_node(child)
        if nested:
            raise Unsupported("Editable FIG import requires ordinary leaf graphics")
        if index in label_positions and kind == "text":
            require_legacy_properties(props, "String Interpreter FontSize FontName FontWeight")
            if legacy_text(props, "Interpreter", "none") != "none":
                raise Unsupported("Editable FIG import requires plain text labels")
            label_field = label_positions[index]
            setattr(axis, label_field, legacy_text(props, "String"))
            if "FontSize" in props:
                axis.label_sizes[label_field] = scalar(props, "FontSize", 12)
            read_label_font(axis, label_field, props)
        elif kind == "graph2d.lineseries":
            read_legacy_line(axis, props)
        elif kind == "image":
            require_legacy_properties(props, "XData YData CData CDataMapping")
            if axis.paint_order or axis.raster_handle is not None:
                raise Unsupported("Editable FIG import requires one bottom raster layer")
            axis.held = False
            graphics_image(axis, "XData", props["XData"], "YData", props["YData"],
                           "CData", props["CData"], "CDataMapping", legacy_text(props, "CDataMapping"))
            axis.held = True
        elif kind == "surface":
            require_legacy_properties(props, "XData YData ZData CData CDataMapping FaceColor EdgeColor DisplayName")
            if (legacy_text(props, "FaceColor") != "flat" or legacy_text(props, "CDataMapping") != "scaled"
                    or not np.array_equal(legacy_color(props["EdgeColor"]), [0, 0, 0])):
                raise Unsupported("Editable FIG surface import requires flat shading and black edges")
            graphics_surface(axis, *(props[key] for key in ("XData", "YData", "ZData", "CData")),
                             "DisplayName", legacy_text(props, "DisplayName"))
        else:
            raise Unsupported(f"Editable FIG import does not link {kind}")
    axis.held = False
    for name in ("XScale", "YScale", "YDir", "Box", "Visible", "Layer", "XGrid", "YGrid",
                 "ZGrid", "XMinorGrid", "YMinorGrid", "ZMinorGrid", "XMinorTick", "YMinorTick", "GridAlpha", "MinorGridAlpha", "TickDir", "XTickLabelRotation", "YTickLabelRotation", "ZTickLabelRotation", "TickLabelInterpreter", "FontSize",
                 "FontName", "LineWidth", "XAxisLocation", "YAxisLocation"):
        if name in values:
            axis[name] = scalar(values, name, None)
    for name in ("XLim", "YLim", "XTick", "YTick", "ZTick", "TickLength"):
        if name in values:
            axis[name] = values[name]
    for name in ("XTickLabel", "YTickLabel", "ZTickLabel"):
        if name in values:
            axis[name] = Cell(str(np.asarray(item).item()) for item in np.asarray(values[name]).flat)
    for name in ("Color", "XColor", "YColor", "ZColor"):
        if name in values:
            axis[name] = legacy_color(values[name])
    if "ColorOrder" in values:
        axis["ColorOrder"] = values["ColorOrder"]
    if "ColorOrderIndex" in values:
        axis["ColorOrderIndex"] = scalar(values, "ColorOrderIndex", 1)
    for name in ("DataAspectRatio", "PlotBoxAspectRatio"):
        if name in values:
            axis[name] = values[name]
        if name + "Mode" in values:
            axis[name + "Mode"] = scalar(values, name + "Mode", "auto")
    if "View" in values:
        graphics_view(axis, *np.asarray(values["View"]).ravel())
    if "Colormap" in values:
        graphics_colormap(axis, values["Colormap"])
    if "CLim" in values:
        graphics_set_color_limits(axis, values["CLim"])


def read_legacy_figure(data):
    _, values, children, _ = legacy_node(data.item(), "figure")
    require_legacy_properties(values, "Units Position Color Visible")
    figure = staged_figure("Visible", "off", "Units", legacy_text(values, "Units"),
                           "Color", legacy_color(values["Color"]))
    figure["Position"] = values["Position"]
    if not children:
        raise Unsupported("Editable FIG import requires an axes")
    for child in children:
        read_legacy_axes(figure, child)
    return figure


def split_figure_children(source):
    objects = np.asarray(source[FIGURE_CHILDREN], dtype=object).ravel(order="F")
    axes = [item for item in objects if isinstance(item, MatlabOpaque) and item.classname == "matlab.graphics.axis.Axes"]
    if len(axes) != 1:
        raise Unsupported("FIG import requires one Cartesian axes")
    decorations = [item for item in objects if item is not axes[0]]
    if len(decorations) > 1:
        raise Unsupported("FIG import supports one legend attached to the axes")
    axis = axes[0]
    axes_properties = properties(axis, axis.classname)
    if not decorations:
        return axes_properties, None
    item = decorations[0]
    if (not isinstance(item, MatlabOpaque)
            or item.classname not in ("matlab.graphics.illustration.Legend", "matlab.graphics.primitive.world.Group")):
        raise Unsupported("FIG import does not link this figure decoration")
    legend = properties(item, item.classname)
    if (legend.get("Axes_I") is not axis
            or not {"SerializableString_I", "PlotChildren_I"}.issubset(legend)):
        raise Unsupported("FIG import does not link this figure decoration")
    return axes_properties, legend


def mcos_line_properties(child):
    if isinstance(child, MatlabOpaque) and child.classname == GENERIC_DATA_CLASS:
        values = properties(child, GENERIC_DATA_CLASS)
        # The persisted line marker index distinguishes lines from other chart primitives.
        if {"MarkerIndices_I", "Color_I", "XData_I", "YData_I"}.issubset(values):
            return values
        raise Unsupported("The MAT reader does not expose a supported concrete FIG plot type")
    return properties(child, LINE_CLASS)


def read_mcos_legend(axis, legend, imported_lines):
    sources = np.asarray(legend["PlotChildren_I"], dtype=object).ravel(order="F")
    names = Cell(str(np.asarray(value).item()) for value in
                 np.asarray(legend["SerializableString_I"], dtype=object).ravel(order="F"))
    if len(sources) != len(names) or not all(id(handle) in imported_lines for handle in sources):
        raise Unsupported("FIG legend must reference imported line objects")
    options = ["Interpreter", "none", "AutoUpdate", "off",
               "Location", scalar(legend, "Location_I", "northeast")]
    for key in ("Box", "Orientation", "NumColumns", "FontSize"):
        if f"{key}_I" in legend:
            options.extend((key, scalar(legend, f"{key}_I", None)))
    handle = graphics_legend(axis, GraphicsHandles(imported_lines[id(source)] for source in sources), names, *options)
    if "ItemTokenSize_I" in legend:
        handle["ItemTokenSize"] = legend["ItemTokenSize_I"]
    for key in ("FontName", "Visible"):
        if f"{key}_I" in legend:
            handle[key] = scalar(legend, f"{key}_I", None)


def read_hidden_figure(path, visibility):
    if not isinstance(path, str) or Path(path).suffix.lower() != ".fig" or visibility != "invisible":
        raise Unsupported("openfig links a FIG path with invisible mode")
    try:
        data = load_from_mat(path, variable_names=["hgM_080000", "hgS_070000"])
    except (OSError, MatReadError, ValueError, TypeError, IndexError, KeyError) as error:
        raise NumericalError("Unable to decode the selected FIG file.") from error
    try:
        if "hgM_080000" not in data and "hgS_070000" in data:
            return read_legacy_figure(data["hgS_070000"])
        graph = data["hgM_080000"]["GraphicsObjects"].item()
        graph = properties(graph, "matlab.graphics.internal.figfile.GraphicsObjects")
        source = properties(graph["Format3Data"], "matlab.ui.Figure")
        source_axes, legend = split_figure_children(source)
        container = properties(source_axes["ChildContainer_I"], "matlab.graphics.primitive.world.ClipNode")
        children = np.asarray(container[AXES_CHILDREN], dtype=object).ravel(order="F")
        background = source.get("Color_I", "white")
        if not isinstance(background, str):
            background = np.asarray(background).ravel()
        figure = staged_figure("Visible", "off", "Color", background)
        saved_pixel_geometry = False
        storage = source.get("StoragePosition")
        if isinstance(storage, MatlabOpaque) and storage.classname == "matlab.ui.internal.UnitPos":
            geometry = storage.properties
            if scalar(geometry, "Units_I", "") == "pixels" and "PositionCache" in geometry:
                figure.position = pixel_rectangle(geometry["PositionCache"])
                saved_pixel_geometry = True
        axis_position = source_axes.get("Position_I")
        units = scalar(source_axes, "Units_I", "")
        if axis_position is not None and units == "normalized" and saved_pixel_geometry:
            width, height = figure.position[2:]
            axis_position = np.asarray(axis_position) * [width, height, width, height] + [1, 1, 0, 0]
            units = "pixels"
        axis = (staged_axes(figure, "Units", "pixels", "Position", axis_position)
                if axis_position is not None and units == "pixels" else staged_axes(figure))
        axis["Tag"] = scalar(source_axes, "Tag_I", "")
        palette = source_axes.get("Colormap_I", source.get("Colormap_I"))
        if palette is not None:
            graphics_colormap(axis, palette)
        if "ColorOrder_I" in source_axes:
            axis["ColorOrder"] = source_axes["ColorOrder_I"]
        for name in ("FontName", "FontSize"):
            if f"{name}_I" in source_axes:
                axis[name] = scalar(source_axes, f"{name}_I", None)
        for dimension in "XYZ":
            handle = source_axes.get(f"{dimension}Ruler_I")
            if isinstance(handle, MatlabOpaque) and handle.classname == NUMERIC_RULER:
                ruler = properties(handle, NUMERIC_RULER)
                if "Color_I" in ruler:
                    axis[f"{dimension}Color"] = legacy_color(ruler["Color_I"])
        x_ruler = properties(source_axes["XRuler_I"], NUMERIC_RULER)
        axis["XTickLabelRotation"] = scalar(x_ruler, "TickLabelRotation_I", 0)
        axis["TickLabelInterpreter"] = scalar(source_axes, "TickLabelInterpreter_I", "tex")
        if "Color_I" in source_axes:
            axis["Color"] = legacy_color(source_axes["Color_I"])
        for name in ("Box", "XGrid", "YGrid", "ZGrid", "XMinorGrid", "YMinorGrid", "ZMinorGrid", "XMinorTick", "YMinorTick", "GridAlpha", "MinorGridAlpha"):
            if f"{name}_I" in source_axes:
                axis[name] = scalar(source_axes, f"{name}_I", None)
        for name in ("DataAspectRatio", "PlotBoxAspectRatio"):
            if f"{name}_I" in source_axes:
                axis[name] = source_axes[f"{name}_I"]
            axis[name + "Mode"] = scalar(source_axes, name + "Mode", "auto")
        axis["TickLength"] = source_axes.get("TickLength_I", (.01, .025))
        axis["TickDir"] = scalar(source_axes, "TickDir_I", "in")
        axis["XAxisLocation"] = scalar(source_axes, "XAxisLocation_I", "bottom")
        axis["YAxisLocation"] = scalar(source_axes, "YAxisLocation_I", "left")
        color_space = source_axes.get("ColorSpace_I")
        if isinstance(color_space, MatlabOpaque) and color_space.classname == "matlab.graphics.axis.colorspace.MapColorSpace":
            color_properties = properties(color_space, color_space.classname)
            if "CLim_I" in color_properties:
                axis["CLim"] = color_properties["CLim_I"]
        read_label(axis, "title", source_axes.get("Title_IS"))
        z_ruler = source_axes.get("ZRuler_I")
        if isinstance(z_ruler, MatlabOpaque) and z_ruler.classname == NUMERIC_RULER:
            z_properties = properties(z_ruler, NUMERIC_RULER)
            axis["ZScale"] = scalar(z_properties, "Scale_I", "linear")
            axis["ZDir"] = scalar(z_properties, "Direction_I", "normal")
            if "Limits_I" in z_properties:
                axis["ZLim"] = z_properties["Limits_I"]
            if "TickValues_I" in z_properties:
                axis["ZTick"] = z_properties["TickValues_I"]
            if "TickLabels_I" in z_properties:
                axis["ZTickLabel"] = Cell(str(np.asarray(item).item()) for item in z_properties["TickLabels_I"].flat)
            axis["ZTickLabelRotation"] = scalar(z_properties, "TickLabelRotation_I", 0.)
            read_label(axis, "z_label", z_properties.get("Label_IS"))
        if any(isinstance(child, MatlabOpaque) and child.classname == SURFACE_CLASS for child in children):
            if len(children) != 1:
                raise Unsupported("FIG surface import requires one mesh without mixed plot objects")
            read_surface(axis, source_axes, children[0])
            if "ColorOrder_I" in source_axes:
                axis["ColorOrderIndex"] = scalar(source_axes, "ColorOrderIndex_I", 1)
            return figure
        image = any(isinstance(child, MatlabOpaque) and child.classname == IMAGE_CLASS for child in children)
        if image:
            if len(children) != 1:
                raise Unsupported("MATLAB MCOS image import requires one raster without mixed plot objects")
            read_image_axes(axis, source_axes, children[0])
            children = ()
        for dimension in ("X", "Y"):
            ruler = properties(source_axes[f"{dimension}Ruler_I"], "matlab.graphics.axis.decorator.NumericRuler")
            axis[f"{dimension}Scale"] = scalar(ruler, "Scale_I", "linear")
            axis[f"{dimension}Lim"] = ruler["Limits_I"]
            if "TickValues_I" in ruler:
                axis[f"{dimension}Tick"] = ruler["TickValues_I"]
            if "MinorTickValues_I" in ruler:
                setattr(axis, f"{dimension.lower()}_minor_ticks", tuple(np.asarray(ruler["MinorTickValues_I"]).ravel()))
            if "TickLabels_I" in ruler:
                axis[f"{dimension}TickLabel"] = Cell(str(np.asarray(item).item()) for item in ruler["TickLabels_I"].flat)
            if dimension == "X":
                if scalar(ruler, "Direction_I", "normal") != "normal":
                    raise Unsupported("FIG import does not link reversed X axes")
                read_label(axis, "x_label", ruler.get("Label_IS"))
            else:
                axis["YTickLabelRotation"] = scalar(ruler, "TickLabelRotation_I", 0)
                axis["YDir"] = scalar(ruler, "Direction_I", "normal")
                read_label(axis, "y_label", ruler.get("Label_IS"))
        axis.held = True
        if "ColorOrder_I" in source_axes:
            axis["ColorOrder"] = source_axes["ColorOrder_I"]
        imported_lines = {}
        for child in reversed(children):
            line = mcos_line_properties(child)
            if "ZData_I" in line and np.size(line["ZData_I"]):
                raise Unsupported("FIG import does not link three-dimensional line data")
            trace = graphics_line(axis, line["XData_I"], line["YData_I"],
                          "Color", np.asarray(line["Color_I"]).ravel(), "LineWidth", scalar(line, "LineWidth_I", .5),
                          "LineStyle", scalar(line, "LineStyle_I", "-"),
                          "Marker", scalar(line, "Marker_I", "none"),
                          "MarkerSize", scalar(line, "MarkerSize_I", 6),
                          "DisplayName", scalar(line, "DisplayName_I", ""),
                          "Visible", scalar(line, "Visible_I", "on"),
                          "HandleVisibility", scalar(line, "HandleVisibility_I", "on"), primitive=False)
            series = scalar(line, "SeriesIndex_I", 0)
            if scalar(line, "ColorMode", "auto") == "auto" and np.isfinite(series) and series > 0 and series == int(series):
                trace.color_order_slot = int(series) - 1
            imported_lines[id(child)] = trace
        axis.held = False
        if legend is not None:
            read_mcos_legend(axis, legend, imported_lines)
        if "ColorOrder_I" in source_axes:
            axis["ColorOrderIndex"] = scalar(source_axes, "ColorOrderIndex_I", 1)
    except Unsupported:
        raise
    except (KeyError, ValueError, TypeError) as error:
        raise NumericalError("The selected FIG has an unsupported graphics structure.") from error
    return figure
