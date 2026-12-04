"""Decode the supported FIG objects into data-backed graphics handles."""
from pathlib import Path

from matio import load_from_mat
from matio.utils.matclass import MatReadError, MatlabOpaque
import numpy as np

from matlab_subset import graphics_line, staged_axes, staged_figure
from matlab_values import NumericalError, Unsupported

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


def label(value):
    if value is None or isinstance(value, MatlabOpaque) and value.classname == "matlab.graphics.GraphicsPlaceholder":
        return ""
    text = scalar(properties(value, "matlab.graphics.primitive.Text"), "String_I", "")
    if not isinstance(text, str):
        raise Unsupported("FIG labels must be scalar text")
    return text


def read_hidden_figure(path, visibility):
    if not isinstance(path, str) or Path(path).suffix.lower() != ".fig" or visibility != "invisible":
        raise Unsupported("openfig links a FIG path with invisible mode")
    try:
        data = load_from_mat(path, variable_names=["hgM_080000"])
    except (OSError, MatReadError, ValueError, TypeError, IndexError, KeyError) as error:
        raise NumericalError("Unable to decode the selected FIG file.") from error
    try:
        graph = data["hgM_080000"]["GraphicsObjects"].item()
        graph = properties(graph, "matlab.graphics.internal.figfile.GraphicsObjects")
        source = properties(graph["Format3Data"], "matlab.ui.Figure")
        source_axes = properties(source[FIGURE_CHILDREN], "matlab.graphics.axis.Axes")
        container = properties(source_axes["ChildContainer_I"], "matlab.graphics.primitive.world.ClipNode")
        children = np.asarray(container[AXES_CHILDREN], dtype=object).ravel(order="F")
        background = source.get("Color_I", "white")
        if not isinstance(background, str):
            background = np.asarray(background).ravel()
        figure = staged_figure("Visible", "off", "Color", background)
        axis = staged_axes(figure)
        axis.title = label(source_axes.get("Title_IS"))
        z_ruler = source_axes.get("ZRuler_I")
        if isinstance(z_ruler, MatlabOpaque) and z_ruler.classname == "matlab.graphics.axis.decorator.NumericRuler":
            axis.z_label = label(properties(z_ruler, z_ruler.classname).get("Label_IS"))
        for dimension in ("X", "Y"):
            ruler = properties(source_axes[f"{dimension}Ruler_I"], "matlab.graphics.axis.decorator.NumericRuler")
            axis[f"{dimension}Scale"] = scalar(ruler, "Scale_I", "linear")
            axis[f"{dimension}Lim"] = ruler["Limits_I"]
            if dimension == "X":
                if scalar(ruler, "Direction_I", "normal") != "normal":
                    raise Unsupported("FIG import does not link reversed X axes")
                axis.x_label = label(ruler.get("Label_IS"))
            else:
                axis["YDir"] = scalar(ruler, "Direction_I", "normal")
                axis.y_label = label(ruler.get("Label_IS"))
        for child in reversed(children):
            line = properties(child, "matlab.graphics.chart.primitive.Line")
            if "ZData_I" in line and np.size(line["ZData_I"]):
                raise Unsupported("FIG import does not link three-dimensional line data")
            graphics_line(axis, line["XData_I"], line["YData_I"],
                          "Color", np.asarray(line["Color_I"]).ravel(), "LineWidth", scalar(line, "LineWidth_I", .5),
                          "LineStyle", scalar(line, "LineStyle_I", "-"),
                          "Marker", scalar(line, "Marker_I", "none"),
                          "MarkerSize", scalar(line, "MarkerSize_I", 6),
                          "DisplayName", scalar(line, "DisplayName_I", ""),
                          "Visible", scalar(line, "Visible_I", "on"),
                          "HandleVisibility", scalar(line, "HandleVisibility_I", "on"))
    except Unsupported:
        raise
    except (KeyError, ValueError, TypeError) as error:
        raise NumericalError("The selected FIG has an unsupported graphics structure.") from error
    return figure
