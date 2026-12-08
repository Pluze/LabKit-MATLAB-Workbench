"""Write editable legacy MATLAB FIG files from staged graphics."""
from itertools import count
from pathlib import Path

import numpy as np
from scipy.io import savemat

from graphics_colors import DEFAULT_STAGE_LINE_COLORS
from mat_archive import write_mat_file
from matlab_subset import GraphicsLine, GraphicsSurface, StagedFigure
from matlab_values import Unsupported

NODE_FIELDS = ("type", "handle", "properties", "children", "special")


def nodes(children):
    result = np.empty((1, len(children)), dtype=[(key, object) for key in NODE_FIELDS])
    for index, child in enumerate(children):
        result[0, index] = child
    return result


def on_off(value):
    return "on" if value else "off"


def line_properties(line, index):
    if line.color is None:
        hex_color = DEFAULT_STAGE_LINE_COLORS[index % len(DEFAULT_STAGE_LINE_COLORS)]
        color = [int(hex_color[offset:offset + 2], 16) / 255 for offset in (1, 3, 5)]
    else:
        color = line.color
    appearance = line.appearance
    return {
        "XData": np.asarray(line.x, dtype=float), "YData": np.asarray(line.y, dtype=float),
        "Color": np.asarray(color, dtype=float), "LineStyle": appearance.style, "LineWidth": line.width,
        "Marker": appearance.marker or "none", "MarkerSize": appearance.marker_size,
        "MarkerEdgeColor": np.asarray(appearance.marker_edge, dtype=float) if appearance.marker_edge is not None else "auto",
        "MarkerFaceColor": np.asarray(appearance.marker_face, dtype=float) if appearance.marker_face is not None else "none",
        "DisplayName": str(line.display_name), "Tag": str(line.tag),
        "Visible": on_off(line.visible), "HandleVisibility": on_off(line.handle_visible),
    }


def write_editable_figure(figure, filename):
    if (not isinstance(figure, StagedFigure) or figure.closed or not figure.axes
            or not isinstance(filename, str) or Path(filename).suffix.lower() != ".fig"):
        raise Unsupported("savefig requires a live staged figure and a FIG path")
    handles = count(1)

    def node(kind, properties, children=(), special=()):
        # SciPy's legacy MAT writer expects plain strings for char properties.
        properties = {key: str(value) if isinstance(value, str) else value
                      for key, value in properties.items()}
        return (kind, float(next(handles)), properties, nodes(children), np.asarray(special, dtype=float))

    def plot_panel(axis):
        if axis.right_y is not None or axis.legend or axis.colorbar is not None:
            raise Unsupported("savefig requires staged axes without dual rulers, legend or colorbar")
        meshes = [item for item in axis.paint_order if isinstance(item, GraphicsSurface)]
        if meshes:
            if len(meshes) != 1 or len(axis.paint_order) != 1 or axis.raster_handle is not None:
                raise Unsupported("savefig links a surface without mixed plot objects")
            mesh, = meshes
            if mesh.colors.ndim == 2 and axis.colormap is None:
                raise Unsupported("Editable scalar surfaces require an explicit axes colormap")
            x, y, z = mesh.coordinates
            primitives = [node("surface", {
                "XData": x, "YData": y, "ZData": z, "CData": mesh.colors,
                "CDataMapping": "scaled", "FaceColor": "flat", "EdgeColor": [0., 0., 0.],
                "DisplayName": str(mesh.display_name),
            })]
        else:
            if any(not isinstance(line, GraphicsLine) or line.kind != "line" or line.cap_size is not None
                   for line in axis.paint_order):
                raise Unsupported("savefig links axes with ordinary lines or a single surface")
            indices = {id(line): i for i, line in enumerate(axis.vectors)}
            primitives = [node("graph2d.lineseries", line_properties(line, indices[id(line)]))
                          for line in axis.paint_order]
        raster = axis.raster_handle
        if raster is not None:
            if axis.indexed_raster is not None and axis.colormap is None:
                raise Unsupported("Editable indexed images require an explicit axes colormap")
            properties = {key: raster[key] for key in ("XData", "YData", "CData")}
            properties["CDataMapping"] = str(raster["CDataMapping"])
            primitives.insert(0, node("image", properties))
        labels = []
        for name in ("title", "x_label", "y_label", "z_label"):
            text = getattr(axis, name)
            label = {"String": str(text), "Interpreter": "none"}
            if name in axis.label_sizes:
                label["FontSize"] = axis.label_sizes[name]
            label.update(axis.label_fonts.get(name, {}))
            labels.append(node("text", label))
        properties = {
            "XScale": axis.x_scale, "YScale": axis.y_scale, "YDir": "reverse" if axis.reverse_y else "normal",
            "Box": on_off(axis.boxed), "Visible": on_off(axis.axes_visible), "Layer": axis.axes_layer,
            "XGrid": on_off(axis.grid if axis.x_grid is None else axis.x_grid),
            "YGrid": on_off(axis.grid if axis.y_grid is None else axis.y_grid),
            "ZGrid": on_off(axis.z_grid), "XMinorGrid": str(axis["XMinorGrid"]),
            "YMinorGrid": str(axis["YMinorGrid"]), "ZMinorGrid": on_off(axis.z_minor_grid),
            "GridAlpha": axis.grid_alpha, "MinorGridAlpha": axis.minor_grid_alpha, "TickDir": axis.tick_direction,
            "XTickLabelRotation": axis.x_tick_rotation, "YTickLabelRotation": axis.y_tick_rotation,
            "ZTickLabelRotation": axis.z_tick_rotation,
            "Title": labels[0][1], "XLabel": labels[1][1], "YLabel": labels[2][1], "ZLabel": labels[3][1],
            "XMinorTick": str(axis["XMinorTick"]), "YMinorTick": str(axis["YMinorTick"]),
            "TickLabelInterpreter": axis.tick_label_interpreter,
            "XAxisLocation": axis.x_axis_location, "YAxisLocation": axis.y_axis_location,
        }
        if axis.color_order is not None:
            properties["ColorOrder"] = axis["ColorOrder"]
            properties["ColorOrderIndex"] = axis["ColorOrderIndex"]
        if axis.tag:
            properties["Tag"] = str(axis.tag)
        if axis.pixel_position is not None:
            properties.update(Units="pixels", Position=axis.pixel_position)
        for name, value in (
            ("XLim", axis.x_bounds), ("YLim", axis.y_bounds), ("ZLim", axis.z_bounds),
            ("Color", "none" if axis.background_transparent else axis.background),
            ("XColor", axis.x_color), ("YColor", axis.y_color), ("ZColor", axis.z_color),
            ("FontSize", axis.tick_font_size), ("FontName", axis.tick_font_name), ("LineWidth", axis.axis_stroke_width),
            ("TickLength", axis.tick_lengths),
            ("XTick", axis.x_ticks or None), ("YTick", axis.y_ticks or None), ("ZTick", axis.z_ticks),
            ("XTickLabel", np.asarray(axis.x_tick_labels, dtype=object) if axis.x_tick_labels else None),
            ("YTickLabel", np.asarray(axis.y_tick_labels, dtype=object) if axis.y_tick_labels else None),
            ("ZTickLabel", np.asarray(axis.z_tick_labels, dtype=object) if axis.z_tick_labels else None),
        ):
            if value is not None:
                properties[name] = value
        if meshes:
            properties["View"] = axis.view_angles or (0., 90.)
        if axis.surface_color_limits is not None:
            properties["CLim"] = axis.surface_color_limits
        if axis.colormap is not None:
            properties["Colormap"] = axis.colormap
        if meshes or raster is not None:
            limits = axis.indexed_raster[1] if axis.indexed_raster is not None else axis.surface_color_limits
            if limits is not None:
                properties["CLim"] = limits
        for name in ("DataAspectRatio", "PlotBoxAspectRatio"):
            if axis[name + "Mode"] == "manual":
                properties[name] = axis[name]
                properties[name + "Mode"] = "manual"
        special = list(range(len(primitives) + 1, len(primitives) + 5))
        return node("axes", properties, [*primitives, *labels], special)

    # Legacy FIG objects are created in file order and inserted in front of existing children.
    axes = [plot_panel(axis) for axis in figure.axes]
    root = node("figure", {"Units": "pixels", "Position": np.asarray(figure.position, dtype=float),
                           "Color": np.asarray(figure.background, dtype=float),
                           "Visible": "off"}, axes)
    write_mat_file(Path(filename), lambda path: savemat(
        path, {"hgS_070000": nodes([root])}, appendmat=False, do_compression=True))
