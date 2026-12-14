"""Color interpretation and palettes shared by the Python graphics targets."""
from contextvars import ContextVar
from numbers import Real

import numpy as np

from matlab_values import NumericalError, Unsupported


DEFAULT_STAGE_LINE_COLORS = ("#0072bd", "#d95319", "#27884c", "#7e2f8e")


def graphics_rgb(value):
    if value is None:
        return None
    if isinstance(value, str):
        colors = {"k": (0., 0., 0.), "r": (1., 0., 0.), "w": (1., 1., 1.)}
        name = {"black": "k", "red": "r", "white": "w"}.get(value, value)
        if name in colors:
            return colors[name]
    color = np.asarray(value)
    if color.shape != (3,) or color.dtype.kind not in "iuf" or not np.all((color >= 0) & (color <= 1)):
        raise NumericalError("Expected one normalized RGB color")
    return tuple(color.tolist())


GRAPHICS_PALETTE = ContextVar("graphics_palette", default=None)


def graphics_color_order(axis):
    if axis.color_order is not None:
        return axis.color_order
    palette = GRAPHICS_PALETTE.get()
    if palette is not None:
        return palette
    return np.asarray([[int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
                       for color in DEFAULT_STAGE_LINE_COLORS])


def graphics_series_color(axis):
    if not axis.held:
        series = 0
    elif axis.color_order is not None:
        series = axis.color_order_index - 1
    else:
        series = len(axis.paint_order)
    palette = graphics_color_order(axis)
    return tuple(palette[series % len(palette)])


def graphics_lines(count):
    if not isinstance(count, Real) or not np.isfinite(count) or int(count) != count or count < 0:
        raise NumericalError("Expected a nonnegative line color count")
    palette = GRAPHICS_PALETTE.get()
    if palette is None:
        raise Unsupported("No MATLAB graphics palette was supplied by the declaration")
    return palette[np.arange(int(count)) % len(palette)]


def colormap_size(count):
    if not isinstance(count, Real) or not np.isfinite(count) or count < 0 or int(count) != count:
        raise NumericalError("Colormap size must be a nonnegative integer.")
    return int(count)


def gray(count):
    count = colormap_size(count)
    return np.repeat(np.linspace(0, 1, count)[:, None], 3, axis=1)


def cool(count):
    count = colormap_size(count)
    ramp = np.linspace(0, 1, count)
    return np.column_stack((ramp, 1 - ramp, np.ones(count)))


def hot(count):
    count = colormap_size(count)
    # Red and green ramp over the first two segments; blue fills the remainder.
    segment = 3 * count // 8
    steps = np.arange(1, count + 1)[:, None]
    offsets = np.array([0, segment, 2 * segment])
    widths = np.maximum([segment, segment, count - 2 * segment], 1)
    return np.clip((steps - offsets) / widths, 0, 1)


def turbo(count):
    from turbo_colors import TURBO

    return sampled_palette(count, TURBO)


def parula(count=256):
    from parula_colors import PARULA

    return sampled_palette(count, PARULA)


def sampled_palette(count, colors):
    count = colormap_size(count)
    table = np.asarray(colors)
    if count == 1:
        return table[-1:]
    indices = np.arange(len(table))
    samples = np.linspace(0, len(table) - 1, count)
    return np.column_stack([np.interp(samples, indices, channel) for channel in table.T])


def bone(count):
    return (7 * gray(count) + hot(count)[:, ::-1]) / 8


def copper(count):
    return np.minimum(1, gray(count) * [1.25, 0.7812, 0.4975])


def jet(count):
    count = colormap_size(count)
    if not count:
        return np.empty((0, 3))
    ramp = (count + 3) // 4
    center_offset = (ramp + 1) // 2 - (count % 4 == 1)
    # Red and blue shift the green trapezoid by one ramp length in either direction.
    steps = np.arange(1, count + 1)[:, None] - center_offset - np.array([ramp, 0, -ramp])
    return np.clip(np.minimum(steps, 3 * ramp - steps) / ramp, 0, 1)
