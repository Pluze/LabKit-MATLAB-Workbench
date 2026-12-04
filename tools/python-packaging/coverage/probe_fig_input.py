"""Compare data-only R2025a FIG decoding with a native synthetic reference."""
import json
from pathlib import Path
import sys

from matio import load_from_mat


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


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    reference = json.loads((directory / "figure-reference.json").read_text(encoding="utf-8"))
    assert line_snapshot(directory / "line.fig") == reference["line"]
    assert raster_snapshot(directory / "raster.fig") == reference["raster"]
    print("PASS data-only FIG line, axes limits, title, styling, raster pixels and Y direction")
