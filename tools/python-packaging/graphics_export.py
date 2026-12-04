"""Write hidden staged figures to raster, SVG, or the Qt clipboard."""
from math import floor
from numbers import Real
from pathlib import Path
import re

import numpy as np
from PySide6 import QtCore as C, QtGui as G

from graphics_colors import graphics_rgb
from image_files import save_qt_image
from matlab_subset import GraphicsAxis, StagedFigure, named_arguments
from matlab_values import MISSING, NumericalError, Unsupported
from plot_runtime import PlotView, staged_plot_spec


def export_figure_graphics(target, filename, *pairs, **options):
    if not isinstance(filename, str):
        raise Unsupported("exportgraphics requires a PNG, JPEG or SVG destination")
    destination = Path(filename)
    suffix = destination.suffix.lower()
    settings = named_arguments(pairs, options, ("Resolution", "ContentType", "BackgroundColor", "Padding"))
    if settings["Padding"] not in (MISSING, "figure"):
        raise Unsupported("exportgraphics supports figure canvas padding")
    content = settings["ContentType"]
    if suffix == ".svg":
        if content not in (MISSING, "vector") or settings["Resolution"] is not MISSING:
            raise Unsupported("SVG export uses vector content without a raster resolution")
        panels, background, size = figure_export_layout(target, settings["BackgroundColor"])
        render_staged_svg(panels, background, size, destination)
    elif suffix in (".png", ".jpg", ".jpeg"):
        if content not in (MISSING, "image", "auto"):
            raise Unsupported("PNG and JPEG export require raster content")
        resolution = 150 if settings["Resolution"] is MISSING else settings["Resolution"]
        image = render_figure_image(target, resolution, settings["BackgroundColor"])
        save_qt_image(image, destination, "PNG" if suffix == ".png" else "JPEG")
    else:
        raise Unsupported("exportgraphics requires a PNG, JPEG or SVG destination")


def print_staged_figure(target, filename, device, resolution=MISSING):
    """Link the file-output form used with auto paper dimensions."""
    if not isinstance(target, StagedFigure) or target.paper_position_mode != "auto":
        raise Unsupported("print requires a hidden figure with automatic paper position")
    extensions = {"-dsvg": (".svg",), "-dpng": (".png",), "-djpeg": (".jpg", ".jpeg")}
    if not isinstance(filename, str) or not filename or not isinstance(device, str) or device not in extensions:
        raise Unsupported("print requires a filename and device -dsvg, -dpng or -djpeg")
    destination = Path(filename)
    suffixes = extensions[device]
    if not destination.suffix:
        destination = destination.with_suffix(suffixes[0])
    if destination.suffix.lower() not in suffixes:
        raise Unsupported("print filename extension must match the selected device")
    background = "white" if target.invert_hardcopy == "on" else MISSING
    if device == "-dsvg" and resolution is MISSING:
        export_figure_graphics(target, str(destination), ContentType="vector", BackgroundColor=background)
        return
    if device != "-dsvg" and isinstance(resolution, str) and re.fullmatch(r"-r[1-9][0-9]*", resolution):
        export_figure_graphics(target, str(destination), Resolution=int(resolution[2:]), BackgroundColor=background)
        return
    raise Unsupported("Raster print requires an explicit positive -rDPI; SVG print uses vector output")


def render_figure_image(target, dpi, background=MISSING):
    if not isinstance(dpi, Real) or not np.isfinite(dpi) or dpi < 1 or int(dpi) != dpi:
        raise Unsupported("Figure image output requires an explicit positive integer resolution")
    panels, background, size = figure_export_layout(target, background)
    return render_staged_png(panels, background, dpi, size)


def figure_export_layout(target, background):
    figure = target.figure if isinstance(target, GraphicsAxis) else target
    if not isinstance(figure, StagedFigure) or figure.closed or not figure.axes:
        raise Unsupported("Figure image output requires a live hidden figure with axes")
    _, _, width, height = figure.position
    if isinstance(target, GraphicsAxis):
        if target.pixel_position is not None:
            _, _, width, height = target.pixel_position
        panels = [(target, (0, 0, width, height))]
    else:
        panels = []
        for axis in figure.axes:
            left, bottom, w, h = axis.pixel_position or (1, 1, width, height)
            panels.append((axis, (left - 1, height - bottom - h + 1, w, h)))
    if background is MISSING:
        color = figure.background
    else:
        color = graphics_rgb(background)
        if color is None:
            raise Unsupported("Figure export requires an opaque RGB background")
    return panels, color, (width, height)


def copy_figure_image(target, *pairs, **named):
    options = named_arguments(pairs, named, ("ContentType", "Resolution"))
    if options["ContentType"] != "image":
        raise Unsupported("copygraphics requires ContentType=image")
    application = G.QGuiApplication.instance()
    if not isinstance(application, G.QGuiApplication):
        raise NumericalError("Clipboard output requires an active Qt application.")
    image = render_figure_image(target, options["Resolution"])
    application.clipboard().setImage(image)


def render_staged_png(panels, background, dpi, size):
    width, height = size
    scale = dpi / 96
    image = G.QImage(floor(width * scale + 0.5), floor(height * scale + 0.5),
                     G.QImage.Format.Format_RGB888)
    if image.isNull():
        raise Unsupported("Unable to allocate a PNG export at the requested resolution")
    paint_figure(G.QPainter(image), panels, background, size, scale)
    dots_per_meter = round(dpi / .0254)
    image.setDotsPerMeterX(dots_per_meter)
    image.setDotsPerMeterY(dots_per_meter)
    return image


def render_staged_svg(panels, background, size, destination):
    from PySide6.QtSvg import QSvgGenerator

    output = C.QSaveFile(str(destination))
    if not output.open(C.QIODevice.OpenModeFlag.WriteOnly):
        raise NumericalError("Unable to open the selected SVG destination.")
    width, height = size
    generator = QSvgGenerator()
    generator.setOutputDevice(output)
    generator.setSize(C.QSize(round(width), round(height)))
    generator.setViewBox(C.QRectF(0, 0, width, height))
    generator.setResolution(96)
    try:
        paint_figure(G.QPainter(generator), panels, background, size, 1)
    except BaseException:
        output.cancelWriting()
        raise
    if not output.commit():
        raise NumericalError("Unable to write the selected SVG destination.")


def paint_figure(painter, panels, background, size, scale):
    if not painter.isActive():
        raise Unsupported("Unable to paint the selected figure output")
    try:
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        painter.fillRect(C.QRectF(0, 0, *size), G.QColor.fromRgbF(*background))
        for axis, position in panels:
            view = PlotView.prepare(None, staged_plot_spec(axis), 0)
            rectangle = C.QRectF(*position)
            painter.save()
            try:
                painter.setClipRect(rectangle)
                view.paint(painter, rectangle)
            finally:
                painter.restore()
    finally:
        painter.end()
