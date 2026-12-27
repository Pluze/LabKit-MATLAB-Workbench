"""Runtime for the experimental real scalar/1-D MATLAB subset."""
from copy import deepcopy
from contextvars import ContextVar
from contextlib import ExitStack
import csv
import json
import os
from dataclasses import dataclass, field, fields, replace
from datetime import UTC, datetime
from enum import Enum
from itertools import chain, dropwhile
from math import ceil, floor, gcd, isfinite, log10, prod
from numbers import Complex, Integral, Real
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter
from warnings import warn
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np

from callback_runtime import CallbackContext, Choice
from graphics_colors import bone, cool, copper, graphics_color_order, graphics_lines, graphics_rgb, graphics_series_color, gray, hot, jet, parula, turbo
from graphics_raster import image_pixels
from matlab_datetime import (FIXED_DATETIME_FORMATS, DateTimeColumn, DateTimeValue, MissingDateTimes, SecondsDuration,
                             datetime_column, datetime_string, is_datetime, is_not_a_time, local_timezone_name)
from matlab_dimensions import aligned_operands, matlab_shape as data_shape
from matlab_numeric_values import (NUMERIC_DTYPES, cast_like, cast_numeric, class_of_numeric, floating_spacing,
                                   is_integer, logical_array, real_double_matrix, round_scalar, swapbytes, typecast)
from matlab_reductions import maximum, minimum
from matlab_table import (Table, TableColumn, Timetable, is_table_column, struct_to_table, table_column_storage,
                          table_height, table_to_array, table_variable_positions)
from matlab_values import (
    AnonymousFunction, Cell, CellRows, MISSING, NestedFunction, NumericalError, RendererFactory,
    RuntimeHandle, StructVector, Text, TimerHandle, Unsupported, VideoHandle, cell_literal_rows, cell_spread,
    char_from_units, char_units,
    invoke_anonymous,
    invoke_handle, invoke_nested, is_float, strlength, text, vector,
)
from sdk_links import Snapshot


nan = float("nan")


def ismac():
    return sys.platform == "darwin"


def ispc():
    return sys.platform == "win32"


def isunix():
    return os.name == "posix"


def tic():
    return perf_counter()


def toc(start):
    if not isinstance(start, Real):
        raise Unsupported("toc requires an explicit tic token")
    return perf_counter() - start


_last_graphics_flush = float("-inf")


def drawnow(*, rate_limited, callbacks=False):
    from PySide6.QtCore import QCoreApplication, QEvent, QThread
    from PySide6.QtWidgets import QApplication

    global _last_graphics_flush
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    if QThread.currentThread() != app.thread():
        raise Unsupported("drawnow must run on the Qt application thread")
    now = perf_counter()
    if rate_limited and now - _last_graphics_flush < 0.05:
        return
    _last_graphics_flush = now
    if callbacks:
        app.processEvents()
        return
    # Deliver widget paint requests without pumping input, timers or queued signals.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.UpdateRequest)


class GraphicsHandle:
    properties = frozenset()

    def __deepcopy__(self, memo):
        return self

    def __getitem__(self, key):
        if key == "Type" and (kind := graphics_type(self)):
            return Text(kind)
        if hasattr(self, "owner"):
            if key == "Parent":
                return self.owner if self.owner is not None else np.array([])
            if key == "Visible":
                return Text("on" if getattr(self, "visible", True) else "off")
            if key == "HandleVisibility":
                return Text("on" if getattr(self, "handle_visible", True) else "off")
        raise Unsupported(f"Unlinked graphics property {key}")

    def __setitem__(self, key, value):
        if key == "Visible" and hasattr(self, "visible") and value in ("on", "off"):
            self.visible = value == "on"
            return
        if not passive_graphics_property(self, key) or value != {"HitTest": "off", "PickableParts": "none"}[key]:
            raise Unsupported(f"Unlinked graphics property assignment {key}")


@dataclass
class GraphicsColorbar(GraphicsHandle):
    owner: "GraphicsAxis"
    location: str
    label: dict = field(default_factory=lambda: {"String": "", "Interpreter": Text("none")})
    limits: tuple | None = None
    ticks: tuple | None = None
    labels: tuple = ()
    font_name: str = "Helvetica"
    font_size: float = 8.1
    properties = frozenset({"Label", "Location", "Limits", "Ticks", "TickLabels", "FontName", "FontSize"})

    def __getitem__(self, key):
        if key == "Label":
            return self.label
        limits = self.limits if self.limits is not None else self.owner["CLim"]
        ticks = self.ticks
        if ticks is None:
            lower, upper = limits
            step = linear_ruler_step(lower, upper, 10)
            ticks = tuple(index * step for index in range(ceil(lower / step - 1e-12),
                                                           1 + floor(upper / step + 1e-12))) if step else ()
        values = {"Location": Text(self.location), "Limits": np.asarray(limits), "Ticks": np.asarray(ticks),
                  "TickLabels": Cell(self.labels or (format(value, ".12g") for value in ticks)),
                  "FontName": Text(self.font_name), "FontSize": self.font_size}
        if key not in values:
            raise Unsupported(f"Unlinked colorbar property: {key}")
        return values[key]

    def __setitem__(self, key, value):
        if key == "Location" and isinstance(value, str) and value in COLORBAR_LOCATIONS:
            self.location = value
        elif key == "Limits":
            self.limits = graphics_color_limits(value)
        elif key == "Ticks":
            ticks = np.asarray(value)
            if (ticks.ndim > 2 or ticks.ndim == 2 and ticks.size and 1 not in ticks.shape
                    or ticks.dtype.kind not in "iuf" or not np.isfinite(ticks).all()
                    or np.any(np.diff(ticks.ravel()) <= 0)):
                raise NumericalError("Colorbar ticks require an increasing finite vector")
            self.ticks = tuple(ticks.ravel().tolist())
        elif key == "TickLabels":
            self.labels = legend_labels(value) if np.size(value) else ()
        elif key == "FontName" and isinstance(value, str) and value.strip():
            self.font_name = value
        elif key == "FontSize":
            self.font_size = graphics_font_size(value)
        else:
            raise Unsupported(f"Unlinked colorbar property assignment: {key}")


COLORBAR_LOCATIONS = ("eastoutside", "westoutside", "northoutside", "southoutside", "east", "west", "north", "south")


@dataclass
class GraphicsPanel(GraphicsHandle):
    resize_callback: AnonymousFunction | None = None

    def __setitem__(self, name, value):
        if name == "AutoResizeChildren" and value == "off":
            return
        if name == "SizeChangedFcn" and isinstance(value, AnonymousFunction) and value.arity == 2:
            self.resize_callback = value
            return
        raise Unsupported(f"Unlinked plot panel property {name}")


@dataclass(eq=False)
class GraphicsToolbar(GraphicsHandle):
    visible: bool = True
    properties = frozenset({"Visible"})
    def __getitem__(self, name):
        if name == "Visible":
            return Text("on" if self.visible else "off")
        raise Unsupported(f"Unlinked axes toolbar property {name}")

    def __setitem__(self, name, value):
        if name != "Visible" or value not in ("on", "off"):
            raise Unsupported("Axis toolbar visibility requires on or off")
        self.visible = value == "on"


@dataclass(eq=False)
class GraphicsLabel(GraphicsHandle):
    owner: "GraphicsAxis"
    role: str
    side: str
    pixel_units: bool = False
    @property
    def properties(self):
        common = frozenset({"String", "Interpreter", "FontSize", "FontName", "FontWeight", "Visible", "Units", "Extent", "Position"})
        return common | {"HorizontalAlignment"} if self.role == "title" else common

    def __getitem__(self, key):
        if key == "Interpreter":
            return Text("none")
        if key == "Visible":
            return Text("on")
        state = self.owner.y_state(self.side) if self.role == "y_label" else self.owner
        if key == "Units":
            if self.pixel_units:
                return Text("pixels")
            return Text("normalized" if self.role == "title" and state.title_uses_normalized_units else "data")
        if key in ("Extent", "Position") and self.pixel_units:
            from plot_runtime import axes_label_measurement

            position, extent = axes_label_measurement(self)
            return position if key == "Position" else extent
        if self.role == "title":
            if key == "HorizontalAlignment":
                return Text(state.title_alignment or ("center" if state.title_position is not None else "left"))
            if key == "Position" and not self.pixel_units and state.title_position is not None:
                return np.asarray(state.title_position)
        if key == "String":
            return Text(getattr(state, self.role))
        if key == "FontSize":
            return state.label_sizes.get(self.role, self.owner["FontSize"] * 1.1)
        if key == "FontName":
            return Text(state.label_fonts.get(self.role, {}).get(key, self.owner["FontName"]))
        if key == "FontWeight":
            default = "bold" if self.role == "title" else "normal"
            return Text(state.label_fonts.get(self.role, {}).get(key, default))
        raise Unsupported(f"Unlinked axes label property: {key}")

    def __setitem__(self, key, value):
        if key == "Interpreter" and value == "none":
            return
        state = self.owner.y_state(self.side) if self.role == "y_label" else self.owner
        if key == "String" and isinstance(value, str):
            setattr(state, self.role, value)
        elif key == "HorizontalAlignment" and self.role == "title" and value in ("left", "center", "right"):
            state.title_alignment = str(value)
        elif key == "Units" and (value in ("pixels", "data") or self.role == "title" and value == "normalized"):
            if self.role == "title" and value != "pixels":
                state.title_uses_normalized_units = value == "normalized"
            self.pixel_units = value == "pixels"
        elif key == "Position" and (self.pixel_units or self.role == "title" and state.title_uses_normalized_units):
            position = np.asarray(value)
            if (position.shape not in ((3,), (1, 3)) or position.dtype.kind not in "iuf"
                    or not np.isfinite(position).all() or position.flat[2] != 0):
                raise NumericalError("A 2-D label position requires [x y 0]")
            if self.pixel_units:
                if self.role == "z_label" or self.side == "right":
                    raise Unsupported("Pixel positioning links the title and primary 2-D axis labels")
                delta = position.reshape(3)[:2] - self["Position"][:2]
                offset = self.owner.label_pixel_offsets.get(self.role, (0., 0.))
                self.owner.label_pixel_offsets[self.role] = tuple(np.asarray(offset) + delta)
            else:
                state.title_position = tuple(map(float, position.flat))
                state.label_pixel_offsets.pop(self.role, None)
        elif key == "FontSize":
            state.label_sizes[self.role] = graphics_font_size(value)
        elif isinstance(value, str) and ((key == "FontName" and value)
                                        or (key == "FontWeight" and value in ("normal", "bold"))):
            state.label_fonts.setdefault(self.role, {})[key] = str(value)
        else:
            raise Unsupported(f"Unlinked axes label property assignment: {key}")


@dataclass(eq=False)
class NumericRuler(GraphicsHandle):
    axis: "GraphicsAxis"
    dimension: str
    side: str = "left"
    exponent: int | None = None
    properties = frozenset({"Exponent", "ExponentMode", "Color", "Scale", "Direction", "Limits",
                            "TickValues", "TickLabels", "Label"})

    def __getitem__(self, name):
        if name == "Exponent":
            if self.exponent is not None:
                return self.exponent
            if self["Scale"] == "linear":
                return linear_axis_exponent(self["Limits"])
            return 0
        if name == "ExponentMode":
            return Text("auto" if self.exponent is None else "manual")
        if name == "Label":
            role = f"{self.dimension.lower()}_label"
            return self.axis.labels.setdefault((role, self.side), GraphicsLabel(self.axis, role, self.side))
        if self.dimension == "Y":
            state = self.axis.y_state(self.side)
            if name == "Color":
                return ruler_color_value(state.y_color)
            if name == "Scale":
                return Text(state.y_scale)
            if name == "Direction":
                return Text("reverse" if state.reverse_y else "normal")
            if name == "Limits":
                return graphics_get_limits(self.axis, "y_bounds", self.side)
            if name == "TickValues":
                return np.asarray(state.y_ticks)
            if name == "TickLabels":
                return Cell(state.y_tick_labels, shape=(len(state.y_tick_labels), 1))
        else:
            mapping = {"Scale": "Scale", "Direction": "Dir", "Limits": "Lim", "TickValues": "Tick", "TickLabels": "TickLabel"}
            if name in mapping:
                return self.axis[self.dimension + mapping[name]]
            if name == "Color":
                return self.axis[self.dimension + "Color"]
        raise Unsupported(f"Unlinked numeric ruler property: {name}")

    def __setitem__(self, name, value):
        if name == "Color":
            if self.dimension == "Y":
                self.axis.y_state(self.side).y_color = ruler_color_setting(value)
            else:
                self.axis[self.dimension + "Color"] = value
            return
        if name == "Exponent" and isinstance(value, Real) and isfinite(value) and int(value) == value and abs(value) <= 308:
            self.exponent = int(value)
        elif name == "ExponentMode" and value in ("auto", "manual"):
            self.exponent = None if value == "auto" else self["Exponent"]
        else:
            raise Unsupported(f"Unlinked numeric ruler property assignment: {name}")


def ruler_color_setting(value):
    if isinstance(value, str) and value == "none":
        return "none"
    return graphics_rgb(value)


def ruler_color_value(color):
    if color == "none":
        return Text("none")
    return np.asarray(color if color is not None else (33 / 255,) * 3)


@dataclass
class SecondaryY:
    y_bounds: tuple | None = None
    y_scale: str = "linear"
    reverse_y: bool = False
    y_label: str = ""
    y_ticks: tuple = ()
    y_ticks_manual: bool = field(default=False, kw_only=True)
    y_tick_labels: tuple = ()
    y_tick_label_mode: str | None = field(default=None, kw_only=True)
    y_tick_rotation: float = 0.
    y_color: tuple | str | None = None
    label_sizes: dict = field(default_factory=dict)
    label_fonts: dict = field(default_factory=dict)


@dataclass(eq=False)
class GraphicsAxisLayout(GraphicsHandle):
    row: int
    end: int
    row_count: int
    properties = frozenset({"Row"})

    def __getitem__(self, key):
        if key != "Row":
            raise Unsupported(f"Unlinked axis layout property: {key}")
        return self.row if self.row == self.end else np.array([self.row, self.end])

    def __setitem__(self, key, value):
        if key != "Row":
            raise Unsupported(f"Unlinked axis layout property: {key}")
        data = np.asarray(value)
        if (data.dtype.kind not in "iuf" or data.size not in (1, 2)
                or data.shape not in ((), (1,), (2,), (1, 1), (1, 2))
                or not np.all(np.isfinite(data) & (data == np.floor(data)))):
            raise NumericalError("Axis Layout.Row requires a row or an inclusive two-row span")
        first, last = int(data.flat[0]), int(data.flat[-1])
        if first != self.row or not first <= last <= self.row_count:
            raise Unsupported("Stacked axes may span subsequent declared rows without changing their first row")
        self.end = last


class AxisInteraction(Enum):
    PAN = "pan"
    ZOOM = "zoom"
    DATA_TIP = "dataTip"


@dataclass(eq=False)
class GraphicsAxis(GraphicsHandle):
    properties = frozenset({
        "Layout", "Toolbar", "NextPlot", "Clipping", "ClippingStyle", "Interactions", "XAxis", "YAxis", "ZAxis", "XLim", "YLim", "XLimMode", "YLimMode", "SizeChangedFcn", "XScale", "YScale",
        "XDir", "YDir", "ZDir", "ZScale", "ZLim", "CLim", "ZTick", "XTickLabel", "YTickLabel", "XTickLabelMode", "YTickLabelMode", "ZTickLabel", "ZTickLabelRotation", "YTickLabelRotation", "TickLabelInterpreter", "XAxisLocation", "YAxisLocation", "XLabel", "YLabel", "ZLabel", "Title", "Legend", "Colorbar", "XTick", "YTick",
        "Children", "Box", "Visible", "XGrid", "YGrid", "ZGrid", "XMinorGrid", "YMinorGrid", "ZMinorGrid", "XMinorTick", "YMinorTick", "MinorGridAlpha", "Layer", "TickDir", "GridAlpha", "FontName", "FontSize", "Tag", "XTickLabelRotation", "Type", "LineWidth", "TickLength", "TightInset", "Color", "XColor", "YColor", "ZColor", "ColorOrder", "ColorOrderIndex", "DataAspectRatio", "DataAspectRatioMode", "PlotBoxAspectRatio", "PlotBoxAspectRatioMode",
    })
    title: str = ""
    title_alignment: str | None = field(default=None, kw_only=True)
    title_uses_normalized_units: bool = field(default=False, kw_only=True)
    title_position: tuple | None = field(default=None, kw_only=True)
    label_pixel_offsets: dict = field(default_factory=dict, kw_only=True)
    x_label: str = ""
    y_label: str = ""
    z_label: str = ""
    label_sizes: dict = field(default_factory=dict)
    label_fonts: dict = field(default_factory=dict)
    layout: GraphicsAxisLayout | None = field(default=None, repr=False, compare=False)
    labels: dict = field(default_factory=dict, repr=False, compare=False)
    rulers: dict = field(default_factory=dict, repr=False, compare=False)
    grid: bool = False
    held: bool = False
    line_width: float = .5
    vectors: list = field(default_factory=list)
    paint_order: list = field(default_factory=list)
    x_bounds: tuple | None = None
    linked_x_axes: tuple = field(default=(), repr=False, compare=False)
    linked_y_axes: tuple = field(default=(), repr=False, compare=False)
    y_bounds: tuple | None = None
    legend: tuple = ()
    legend_handle: "GraphicsLegend | None" = None
    legend_handles: tuple | None = None
    legend_location: str = "best"
    legend_box: bool = True
    annotations: list = field(default_factory=list)
    guides: list = field(default_factory=list)
    data_aspect_ratio: tuple = (1., 1., 1.)
    plot_box_aspect_ratio: tuple | None = None
    data_aspect_mode: str = "auto"
    plot_box_aspect_mode: str = "auto"
    x_scale: str = "linear"
    y_scale: str = "linear"
    tight: bool = False
    raster_handle: "GraphicsImage | None" = None
    color_scale: str = "linear"
    raster: np.ndarray | None = None
    indexed_raster: tuple | None = None
    raster_domain: tuple | None = None
    colormap: np.ndarray | None = None
    view_angles: tuple[float, float] | None = None
    surface_color_limits: tuple | None = None
    colorbar: GraphicsColorbar | None = None
    axes_visible: bool = True
    reverse_y: bool = False
    boxed: bool = False
    background: tuple | None = None
    background_transparent: bool = False
    x_grid: bool | None = None
    y_grid: bool | None = None
    grid_alpha: float = .15
    minor_grid_alpha: float = .15
    z_grid: bool = False
    x_minor_grid: bool | None = None
    y_minor_grid: bool | None = None
    z_minor_grid: bool = False
    x_minor_tick: bool | None = None
    y_minor_tick: bool | None = None
    x_minor_ticks: tuple = ()
    y_minor_ticks: tuple = ()
    x_ticks: tuple = ()
    x_ticks_manual: bool = field(default=False, kw_only=True)
    x_tick_labels: tuple = ()
    x_tick_label_mode: str | None = field(default=None, kw_only=True)
    x_tick_rotation: float = 0.
    y_ticks: tuple = ()
    y_ticks_manual: bool = field(default=False, kw_only=True)
    y_tick_labels: tuple = ()
    y_tick_label_mode: str | None = field(default=None, kw_only=True)
    y_tick_rotation: float = 0.
    geometry: object = None
    pixel_position: tuple | None = None
    panel: GraphicsPanel | None = None
    figure: object = None
    y_limit_listeners: list = field(default_factory=list)
    tick_font_name: str | None = None
    tick_font_size: float | None = None
    tick_lengths: tuple | None = None
    tick_direction: str = "in"
    axes_layer: str = "bottom"
    axis_stroke_width: float | None = None
    toolbar: GraphicsToolbar = field(default_factory=GraphicsToolbar)
    default_interactivity: bool = True
    interactions: tuple[AxisInteraction, ...] | None = None
    active_y_side: str = "left"
    right_y: SecondaryY | None = None
    x_color: tuple | str | None = None
    y_color: tuple | str | None = None
    z_color: tuple | str | None = None
    tag: str = ""
    z_bounds: tuple | None = None
    z_ticks: tuple | None = None
    z_tick_labels: tuple = ()
    z_tick_rotation: float = 0.
    tick_label_interpreter: str = "tex"
    resize_callback: AnonymousFunction | None = None
    color_order: np.ndarray | None = None
    color_order_index: int = 1
    x_axis_location: str = "bottom"
    y_axis_location: str = "left"

    @property
    def equal_data_units(self):
        return self.data_aspect_mode == "manual" and self.data_aspect_ratio[0] == self.data_aspect_ratio[1]

    @equal_data_units.setter
    def equal_data_units(self, enabled):
        self.data_aspect_mode = "manual" if enabled else "auto"
        self.data_aspect_ratio = (1., 1., 1.)

    def y_state(self, side=None):
        side = self.active_y_side if side is None else side
        return self.right_y if side == "right" else self

    def __getitem__(self, property_name):
        if property_name == "Clipping":
            return Text("on")
        if property_name == "ClippingStyle":
            return Text("rectangle")
        if property_name == "Interactions":
            return np.asarray(self.interactions or (), dtype=object)
        if property_name == "Layout" and self.layout is not None:
            return self.layout
        if property_name == "Type":
            return Text("axes")
        if property_name == "LineWidth":
            return self.axis_stroke_width if self.axis_stroke_width is not None else .5
        if property_name in ("Box", "Visible", "XGrid", "YGrid"):
            flags = {"Box": self.boxed, "Visible": self.axes_visible,
                     "XGrid": self.grid if self.x_grid is None else self.x_grid,
                     "YGrid": self.grid if self.y_grid is None else self.y_grid}
            return Text("on" if flags[property_name] else "off")
        if property_name == "ZGrid":
            return Text("on" if self.z_grid else "off")
        if property_name in ("XMinorGrid", "YMinorGrid", "ZMinorGrid"):
            dimension = property_name[0]
            minor_grid = getattr(self, dimension.lower() + "_minor_grid")
            if minor_grid is None:
                minor_grid = (getattr(self, dimension.lower() + "_scale") == "log"
                              and self[dimension + "Grid"] == "on")
            return Text("on" if minor_grid else "off")
        if property_name in ("XMinorTick", "YMinorTick"):
            dimension = property_name[0].lower()
            minor_tick = getattr(self, dimension + "_minor_tick")
            if minor_tick is None:
                minor_tick = getattr(self, dimension + "_scale") == "log"
            return Text("on" if minor_tick else "off")
        if property_name == "MinorGridAlpha":
            return self.minor_grid_alpha
        if property_name in ("Layer", "TickDir", "GridAlpha"):
            return {"Layer": Text(self.axes_layer), "TickDir": Text(self.tick_direction),
                    "GridAlpha": self.grid_alpha}[property_name]
        if property_name == "DataAspectRatio":
            return np.asarray(self.data_aspect_ratio)
        if property_name == "DataAspectRatioMode":
            return Text(self.data_aspect_mode)
        if property_name == "PlotBoxAspectRatio":
            if self.plot_box_aspect_ratio is not None:
                return np.asarray(self.plot_box_aspect_ratio)
            if self.pixel_position is not None:
                width, height = self.pixel_position[2:]
                return np.asarray((width, height, height)) / width
            return np.ones(3)
        if property_name == "PlotBoxAspectRatioMode":
            return Text(self.plot_box_aspect_mode)
        if property_name in ("XColor", "YColor", "ZColor"):
            state = self.y_state() if property_name == "YColor" else self
            return ruler_color_value(getattr(state, f"{property_name[0].lower()}_color"))
        if property_name == "ColorOrder":
            return np.array(graphics_color_order(self), copy=True)
        if property_name == "ColorOrderIndex":
            return self.color_order_index
        if property_name == "TickLength":
            return np.asarray(self.tick_lengths if self.tick_lengths is not None else (.01, .025))
        if property_name == "Color":
            if self.background_transparent:
                return Text("none")
            return np.asarray(self.background if self.background is not None else (1., 1., 1.))
        if property_name == "XAxisLocation":
            return Text(self.x_axis_location)
        if property_name == "YAxisLocation":
            return Text(self.y_axis_location)
        if property_name == "TickLabelInterpreter":
            return Text(self.tick_label_interpreter)
        if property_name == "XTickLabelRotation":
            return self.x_tick_rotation
        if property_name == "Tag":
            return Text(self.tag)
        if property_name == "FontName":
            return Text(self.tick_font_name or "Helvetica")
        if property_name == "FontSize":
            return self.tick_font_size if self.tick_font_size is not None else 10.
        if property_name == "Toolbar":
            return self.toolbar
        if property_name == "NextPlot":
            return "add" if self.held else "replace"
        if property_name in ("XAxis", "YAxis", "ZAxis"):
            dimension = property_name[0]
            left = self.rulers.setdefault((dimension, "left"), NumericRuler(self, dimension))
            if dimension != "Y" or self.right_y is None:
                return left
            right = self.rulers.setdefault((dimension, "right"), NumericRuler(self, dimension, "right"))
            return GraphicsHandles((left, right))
        if property_name == "SizeChangedFcn":
            return self.resize_callback if self.resize_callback is not None else np.empty((0, 0))
        if property_name in ("XLimMode", "YLimMode"):
            bounds = self.x_bounds if property_name == "XLimMode" else self.y_state().y_bounds
            return Text("auto" if bounds is None else "manual")
        if property_name in ("XLim", "YLim"):
            return graphics_get_limits(self, "x_bounds" if property_name == "XLim" else "y_bounds")
        if property_name == "TightInset":
            from plot_runtime import axes_tight_inset

            return axes_tight_inset(self)
        if property_name == "Units" and (self.figure is not None or self.geometry is not None):
            return Text("pixels")
        if property_name in ("Position", "InnerPosition") and self.geometry is not None:
            return self.geometry(self, property_name == "InnerPosition")
        if property_name == "Position" and self.pixel_position is not None:
            return np.asarray(self.pixel_position)
        if property_name in ("XScale", "YScale"):
            return Text(self.x_scale if property_name == "XScale" else self.y_state().y_scale)
        if property_name == "ZScale":
            return Text("linear")
        if property_name in ("XDir", "ZDir"):
            return Text("normal")
        if property_name == "ZLim":
            return np.asarray(self.z_bounds if self.z_bounds is not None else (-1., 1.) if self.vectors else (0., 1.))
        if property_name == "ZTick":
            return np.asarray(self.z_ticks) if self.z_ticks is not None else np.linspace(*self["ZLim"], 3)
        if property_name in ("XTickLabelMode", "YTickLabelMode"):
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            return Text(getattr(state, f"{dimension}_tick_label_mode") or "auto")
        if property_name in ("XTickLabel", "YTickLabel", "ZTickLabel"):
            dimension = property_name[0].lower()
            labels = self.z_tick_labels if dimension == "z" else graphics_tick_labels(self, dimension)[1]
            return Cell(labels, shape=(len(labels), 1))
        if property_name == "YTickLabelRotation":
            return self.y_state().y_tick_rotation
        if property_name == "ZTickLabelRotation":
            return self.z_tick_rotation
        if property_name == "CLim":
            raster_limits = None if self.indexed_raster is None else self.indexed_raster[1]
            return np.asarray(raster_limits or self.surface_color_limits or (0., 1.))
        if property_name == "YDir":
            return Text("reverse" if self.y_state().reverse_y else "normal")
        if property_name in ("XLabel", "YLabel", "ZLabel", "Title"):
            role = {"XLabel": "x_label", "YLabel": "y_label", "ZLabel": "z_label", "Title": "title"}[property_name]
            side = self.active_y_side if role == "y_label" else "left"
            return self.labels.setdefault((role, side), GraphicsLabel(self, role, side))
        if property_name == "Legend":
            return self.legend_handle if self.legend_handle is not None else np.array([])
        if property_name == "Colorbar":
            return self.colorbar if self.colorbar is not None else np.array([])
        if property_name in ("XTick", "YTick"):
            return np.asarray(self.x_ticks if property_name == "XTick" else self.y_state().y_ticks)
        if property_name == "Children":
            return GraphicsHandles(item for item in graphics_children(self).items if getattr(item, "handle_visible", True)
                                   and (self.right_y is None or getattr(item, "y_side", "left") == self.active_y_side))
        raise Unsupported(f"Unlinked axes property: {property_name}")

    def __setitem__(self, property_name, value):
        if property_name == "ColorScale" and value in ("linear", "log"):
            self.color_scale = value
            return
        if property_name in ("XLimitMethod", "YLimitMethod") and value == "tight":
            self.tight = self.raster_handle is None
            return
        if property_name in ("Clipping", "ClippingStyle"):
            expected = "on" if property_name == "Clipping" else "rectangle"
            if not isinstance(value, str) or value != expected:
                raise Unsupported(f"Staged axes require {property_name}={expected}")
            return
        if property_name == "Interactions":
            values = np.asarray(value, dtype=object)
            if values.ndim > 2 or values.ndim == 2 and values.size and 1 not in values.shape:
                raise Unsupported("Axes Interactions requires a vector")
            interactions = tuple(values.flat)
            if not all(isinstance(item, AxisInteraction) for item in interactions):
                raise Unsupported("Unsupported axes interaction")
            self.interactions = interactions
            return
        if property_name == "Position" and isinstance(self.figure, StagedFigure):
            self.pixel_position = pixel_rectangle(value)
        elif property_name == "Units" and isinstance(self.figure, StagedFigure) and value == "pixels":
            return
        elif property_name == "NextPlot" and isinstance(value, str) and value in ("add", "replace"):
            self.held = value == "add"
        elif property_name in ("XLim", "YLim"):
            graphics_limits(self, "x_bounds" if property_name == "XLim" else "y_bounds", value)
        elif property_name in ("XLimMode", "YLimMode") and value in ("auto", "manual"):
            is_x = property_name == "XLimMode"
            state = self if is_x else self.y_state()
            bound = "x_bounds" if is_x else "y_bounds"
            setattr(state, bound, None if value == "auto" else tuple(graphics_get_limits(self, bound)))
        elif property_name == "SizeChangedFcn":
            if isinstance(value, np.ndarray) and not value.size:
                self.resize_callback = None
            elif isinstance(value, AnonymousFunction) and value.arity == 2:
                self.resize_callback = value
            else:
                raise Unsupported("Axes SizeChangedFcn requires a linked two-input callback or an empty array")
        elif property_name in ("XGrid", "YGrid", "ZGrid", "XMinorGrid", "YMinorGrid", "ZMinorGrid", "Box", "Visible") and value in ("on", "off"):
            field_name = {"XGrid": "x_grid", "YGrid": "y_grid", "ZGrid": "z_grid", "XMinorGrid": "x_minor_grid",
                          "YMinorGrid": "y_minor_grid", "ZMinorGrid": "z_minor_grid",
                          "Box": "boxed", "Visible": "axes_visible"}[property_name]
            setattr(self, field_name, value == "on")
        elif property_name in ("XMinorTick", "YMinorTick") and value in ("on", "off"):
            setattr(self, property_name[0].lower() + "_minor_tick", value == "on")
        elif property_name == "XAxisLocation" and value in ("bottom", "top"):
            self.x_axis_location = str(value)
        elif property_name == "YAxisLocation" and value in ("left", "right"):
            self.y_axis_location = str(value)
        elif property_name == "TickLabelInterpreter" and isinstance(value, str) and value in ("none", "tex", "latex"):
            self.tick_label_interpreter = str(value)
        elif property_name == "Tag" and isinstance(value, str):
            self.tag = value
        elif property_name == "FontName" and isinstance(value, str) and value:
            self.tick_font_name = value
        elif property_name == "FontSize":
            self.tick_font_size = graphics_font_size(value)
        elif property_name == "LineWidth":
            self.axis_stroke_width, _ = graphics_line_sizes(value, 1)
        elif property_name == "TickLength":
            lengths = np.asarray(value)
            if (lengths.shape not in ((2,), (1, 2)) or lengths.dtype.kind not in "iuf"
                    or not np.isfinite(lengths).all() or np.any(lengths < 0)):
                raise NumericalError("TickLength requires two finite nonnegative values")
            self.tick_lengths = tuple(map(float, lengths.flat))
        elif property_name == "TickDir" and value in ("in", "out", "both", "none"):
            self.tick_direction = str(value)
        elif property_name == "Layer" and value in ("top", "bottom"):
            self.axes_layer = value
        elif property_name in ("XColor", "YColor", "ZColor"):
            state = self.y_state() if property_name == "YColor" else self
            setattr(state, f"{property_name[0].lower()}_color", ruler_color_setting(value))
        elif property_name == "ColorOrder":
            colors = np.asarray(value)
            if (colors.ndim != 2 or not len(colors) or colors.shape[1] != 3 or colors.dtype.kind not in "iuf"
                    or not np.all((colors >= 0) & (colors <= 1))):
                raise NumericalError("ColorOrder requires a nonempty matrix of normalized RGB rows")
            self.color_order = colors.copy()
            self.color_order_index = (self.color_order_index - 1) % len(colors) + 1
            for line in self.vectors:
                if line.color_order_slot is not None:
                    line.color = tuple(colors[line.color_order_slot % len(colors)])
        elif property_name == "ColorOrderIndex":
            palette = graphics_color_order(self)
            if not isinstance(value, Real) or not np.isfinite(value) or int(value) != value or not 1 <= value <= len(palette):
                raise NumericalError("ColorOrderIndex must identify a palette row")
            if self.color_order is None:
                self.color_order = np.array(palette, copy=True)
            self.color_order_index = int(value)
        elif property_name == "Color":
            transparent = isinstance(value, str) and value == "none"
            self.background = None if transparent else (1, 1, 1) if isinstance(value, str) and value == "white" else graphics_rgb(value)
            self.background_transparent = transparent
        elif property_name in ("GridAlpha", "MinorGridAlpha") and isinstance(value, Real) and 0 <= value <= 1:
            setattr(self, "grid_alpha" if property_name == "GridAlpha" else "minor_grid_alpha", float(value))
        elif property_name in ("XTick", "YTick", "ZTick"):
            ticks = np.asarray(value)
            if ticks.dtype.kind not in "iuf" or not np.all(np.isfinite(ticks)):
                raise Unsupported("Expected finite ticks")
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            setattr(state, f"{dimension}_ticks", tuple(ticks.ravel(order="F").tolist()))
            if dimension != "z":
                setattr(state, f"{dimension}_ticks_manual", True)
        elif property_name in ("XTickLabelRotation", "YTickLabelRotation", "ZTickLabelRotation") and isinstance(value, Real) and np.isfinite(value):
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            setattr(state, f"{dimension}_tick_rotation", float(value) % 360 if dimension == "x" else float(value))
        elif property_name in ("XTickLabelMode", "YTickLabelMode") and value in ("auto", "manual"):
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            if value == "manual":
                setattr(state, f"{dimension}_tick_labels", graphics_tick_labels(self, dimension)[1])
            setattr(state, f"{dimension}_tick_label_mode", str(value))
        elif property_name in ("XTickLabel", "YTickLabel", "ZTickLabel"):
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            labels = () if empty(value) else tuple(cell_spread(cellstr(value)))
            setattr(state, f"{dimension}_tick_labels", labels)
            if dimension != "z":
                setattr(state, f"{dimension}_tick_label_mode", "manual")
        elif ((property_name in ("XDir", "ZDir") and value == "normal")
              or (property_name == "ZScale" and value == "linear")):
            return
        elif property_name == "ZLim":
            limits = graphics_color_limits(value)
            if any(isinstance(item, GraphicsSurface) for item in self.paint_order) and limits != self.z_bounds:
                raise Unsupported("Surface ZLim changes require linked camera geometry")
            self.z_bounds = limits
        elif property_name == "CLim":
            graphics_set_color_limits(self, value)
        elif property_name == "YDir" and value in ("normal", "reverse"):
            self.y_state().reverse_y = value == "reverse"
        elif property_name in ("XScale", "YScale") and isinstance(value, str) and value in ("linear", "log"):
            setattr(self if property_name == "XScale" else self.y_state(),
                    "x_scale" if property_name == "XScale" else "y_scale", value)
        elif property_name in ("DataAspectRatio", "PlotBoxAspectRatio"):
            ratio = np.asarray(value)
            if (ratio.shape not in ((3,), (1, 3)) or ratio.dtype.kind not in "iuf"
                    or not np.isfinite(ratio).all() or np.any(ratio <= 0)):
                raise NumericalError("Aspect ratio requires three finite positive values")
            if property_name == "DataAspectRatio":
                self.data_aspect_ratio = tuple(map(float, ratio.flat))
                self.data_aspect_mode = "manual"
            else:
                self.plot_box_aspect_ratio = tuple(map(float, ratio.flat))
                self.plot_box_aspect_mode = "manual"
        elif property_name in ("DataAspectRatioMode", "PlotBoxAspectRatioMode") and value in ("auto", "manual"):
            if property_name == "DataAspectRatioMode":
                self.data_aspect_mode = str(value)
            else:
                if self.plot_box_aspect_ratio is None and value == "manual":
                    self.plot_box_aspect_ratio = tuple(self["PlotBoxAspectRatio"])
                self.plot_box_aspect_mode = str(value)
        elif property_name in ("XTickMode", "YTickMode") and value == "auto":
            dimension = property_name[0].lower()
            state = self.y_state() if dimension == "y" else self
            setattr(state, f"{dimension}_ticks", ())
            setattr(state, f"{dimension}_ticks_manual", False)
        else:
            raise Unsupported(f"Unlinked axes property: {property_name}={value!r}")


@dataclass(eq=False)
class AxesLimitListener(GraphicsHandle):
    owner: GraphicsAxis
    callback: AnonymousFunction


@dataclass(eq=False)
class StagedFigure(GraphicsHandle):
    properties = frozenset({"Position", "Units", "Visible", "PaperPositionMode", "InvertHardcopy"})
    background: tuple
    axes: list = field(default_factory=list)
    position: tuple = (1, 1, 560, 420)
    closed: bool = False
    paper_position_mode: str = "auto"
    invert_hardcopy: str = "on"

    def __getitem__(self, key):
        if key == "Units":
            return Text("pixels")
        if key == "Visible":
            return Text("off")
        if key == "PaperPositionMode":
            return Text(self.paper_position_mode)
        if key == "InvertHardcopy":
            return Text(self.invert_hardcopy)
        if key != "Position":
            raise Unsupported(f"Unlinked staged figure property: {key}")
        return np.asarray(self.position)

    def __setitem__(self, key, value):
        if (key == "Units" and value == "pixels") or (key == "Visible" and value == "off"):
            return
        if key == "PaperPositionMode" and value in ("auto", "manual"):
            self.paper_position_mode = str(value)
            return
        if key == "InvertHardcopy" and value in ("on", "off"):
            self.invert_hardcopy = str(value)
            return
        if key != "Position":
            raise Unsupported(f"Unlinked staged figure property: {key}")
        self.position = pixel_rectangle(value)


@dataclass(eq=False)
class GraphicsImage(GraphicsHandle):
    properties = frozenset({"Type", "XData", "YData", "CData", "CDataMapping", "Tag", "Parent",
                            "Visible", "HandleVisibility", "AlphaData", "AlphaDataMapping", "Interpolation"})
    data: np.ndarray
    owner: GraphicsAxis
    tag: str = ""
    coordinates: tuple | None = None
    mapping: str = "direct"

    def __setitem__(self, key, value):
        if key in ("Visible", "HandleVisibility") and value == "on":
            return
        if key == "Tag" and isinstance(value, str):
            self.tag = value
        elif key in ("XData", "YData"):
            x, y = (value, self["YData"]) if key == "XData" else (self["XData"], value)
            rows, columns = self.data.shape[:2]
            domain = (*raster_edges(x, columns), *raster_edges(y, rows))
            previous = self.owner.raster_domain
            self.coordinates = (np.array(x, copy=True), np.array(y, copy=True))
            self.owner.raster_domain = domain
            if previous is not None and self.owner.x_bounds == previous[:2]:
                self.owner.x_bounds = domain[:2]
            if previous is not None and self.owner.y_bounds == previous[2:]:
                self.owner.y_bounds = domain[2:]
        elif key in ("CData", "CDataMapping"):
            data = np.array(value, copy=True, order="C") if key == "CData" else self.data
            mapping = self.mapping if key == "CData" else value
            if data.shape[:2] != self.data.shape[:2]:
                raise Unsupported("Updating an image requires unchanged raster dimensions")
            raster = image_raster(data, mapping)
            limits = None
            if data.ndim == 2 and mapping == "scaled":
                previous = self.owner.indexed_raster
                limits = (self.owner.surface_color_limits or (previous[1] if previous is not None else None)
                          or automatic_image_limits(data))
            self.owner.raster = raster
            self.owner.indexed_raster = (data, limits) if raster is None else None
            self.data, self.mapping = data, str(mapping)
        elif key == "AlphaData" and np.shape(value) == self.data.shape and np.array_equal(value, np.isfinite(self.data)):
            self.alpha = np.array(value, copy=True)
        elif key in ("AlphaData", "AlphaDataMapping", "Interpolation") and value == self[key]:
            return
        else:
            super().__setitem__(key, value)

    def __getitem__(self, name):
        if name == "Tag":
            return Text(self.tag)
        if name == "CData":
            return self.data.copy()
        if name == "Type":
            return Text("image")
        if name == "CDataMapping":
            return Text(self.mapping)
        if name == "Parent":
            return self.owner
        if name in ("Visible", "HandleVisibility"):
            return Text("on")
        if name == "AlphaData":
            return 1.
        if name == "AlphaDataMapping":
            return Text("none")
        if name == "Interpolation":
            return Text("nearest")
        if name in ("XData", "YData"):
            index = 0 if name == "XData" else 1
            if self.coordinates is not None:
                return np.array(self.coordinates[index], copy=True)
            return np.asarray([1, self.data.shape[1 - index]])
        raise Unsupported(f"Unlinked image property: {name}")


@dataclass(eq=False)
class AxesAnnotation(GraphicsHandle):
    x: float
    y: float
    message: str
    color: tuple
    vertical: str
    units: str = "normalized"
    horizontal: str = "center"
    background: tuple | None = None
    margin: float = 0
    handle_visible: bool = True
    bold: bool = False
    owner: GraphicsAxis | None = None
    tag: str = ""
    font_size: float | None = None
    font_name: str | None = None
    rotation: float = 0
    clipping: bool = True
    display_name: str = ""
    visible: bool = True

    properties = frozenset({"String", "Position", "Units", "Color", "FontSize", "FontName",
                            "FontWeight", "Tag", "Rotation", "HorizontalAlignment", "VerticalAlignment",
                            "DisplayName"})

    def __getitem__(self, key):
        if key == "FontSize":
            return self.font_size if self.font_size is not None else self.owner["FontSize"]
        if key == "FontName":
            return Text(self.font_name) if self.font_name is not None else self.owner["FontName"]
        values = {"String": Text(self.message), "Position": np.asarray([self.x, self.y, 0.]),
                  "Units": Text(self.units), "Color": np.asarray(self.color),
                  "FontWeight": Text("bold" if self.bold else "normal"), "Tag": Text(self.tag),
                  "Rotation": self.rotation, "HorizontalAlignment": Text(self.horizontal),
                  "VerticalAlignment": Text(self.vertical), "DisplayName": Text(self.display_name)}
        return values[key] if key in values else super().__getitem__(key)

    def __setitem__(self, key, value):
        if key == "Position":
            point = np.asarray(value, dtype=float).ravel()
            if len(point) not in (2, 3) or not np.isfinite(point).all() or len(point) == 3 and point[2]:
                raise NumericalError("Text position requires finite 2-D coordinates")
            self.x, self.y = map(float, point[:2])
        elif key == "String" and isinstance(message := graphics_text_lines(value), str):
            self.message = message
        elif key == "FontSize":
            self.font_size = graphics_font_size(value)
        elif key == "FontName" and isinstance(value, str) and value:
            self.font_name = value
        elif key == "FontWeight" and value in ("normal", "bold"):
            self.bold = value == "bold"
        elif key == "Color":
            self.color = graphics_rgb(value)
        elif key == "HorizontalAlignment" and value in ("left", "center", "right"):
            self.horizontal = value
        elif key == "VerticalAlignment" and value in ("top", "middle", "bottom", "baseline"):
            self.vertical = value
        elif key == "Rotation" and isinstance(value, Real) and isfinite(value):
            self.rotation = value
        elif key == "HandleVisibility" and value in ("on", "off"):
            self.handle_visible = value == "on"
        else:
            super().__setitem__(key, value)


@dataclass(eq=False)
class AxesGuide(GraphicsHandle):
    properties = frozenset({"Label", "DisplayName", "Tag", "LabelOrientation", "Value",
                            "InterceptAxis", "Color", "LineStyle", "LineWidth", "Alpha",
                            "LabelHorizontalAlignment", "LabelVerticalAlignment"})

    owner: GraphicsAxis
    dimension: str
    value: float
    style: str
    label: str
    color: tuple
    width: float
    horizontal: str
    vertical: str
    orientation: str = "aligned"
    handle_visible: bool = True
    display_name: str = ""
    tag: str = ""
    y_side: str = "left"
    alpha: float = .7

    def __getitem__(self, key):
        if key == "LabelOrientation":
            return Text(self.orientation)
        if key == "Label":
            return Text(self.label)
        if key == "DisplayName":
            return Text(self.display_name)
        if key == "Tag":
            return Text(self.tag)
        values = {"Value": self.value, "InterceptAxis": Text(self.dimension),
                  "Color": np.asarray(self.color), "LineStyle": Text(self.style), "LineWidth": self.width,
                  "Alpha": self.alpha,
                  "LabelHorizontalAlignment": Text(self.horizontal), "LabelVerticalAlignment": Text(self.vertical)}
        return values[key] if key in values else super().__getitem__(key)

    def __setitem__(self, key, value):
        if key == "LabelOrientation" and isinstance(value, str) and value in ("aligned", "horizontal"):
            self.orientation = value
        elif key == "Alpha":
            if not isinstance(value, Real) or not 0 <= value <= 1:
                raise NumericalError("Reference line Alpha must be between zero and one")
            self.alpha = float(value)
        elif key == "Label" and isinstance(value, str):
            self.label = value
        elif key == "DisplayName" and isinstance(value, str):
            self.display_name = value
        elif key == "Tag" and isinstance(value, str):
            self.tag = value
        elif key == "HandleVisibility" and isinstance(value, str) and value in ("on", "off"):
            self.handle_visible = value == "on"
        else:
            super().__setitem__(key, value)


def graphics_guide(axis, dimension, value, *arguments):
    axis = graphics_axis(axis)
    if np.size(value) <= 1 and (not isinstance(value, Real) or not np.isfinite(value)):
        raise Unsupported("Reference lines require a finite real scalar coordinate")
    styles = ("-", "--", ":", "-.")
    style = "-"
    if arguments and isinstance(arguments[0], str) and arguments[0] in styles:
        style, *arguments = arguments
    if np.size(value) > 1:
        return GraphicsHandles([graphics_guide(axis, dimension, v, style, *arguments) for v in np.ravel(value)])
    settings = {"HitTest": "on", "PickableParts": "visible", "Color": (.15, .15, .15), "LineWidth": .5, "Alpha": .7,
                "LabelHorizontalAlignment": "right", "LabelVerticalAlignment": "top",
                "LabelOrientation": "aligned",
                "HandleVisibility": "on", "DisplayName": "", "Tag": ""}
    label = ""
    if arguments and isinstance(arguments[0], str) and arguments[0] not in settings:
        label, *arguments = arguments
    if len(arguments) % 2:
        raise Unsupported("Reference line options require name/value pairs")
    for name, option in zip(arguments[::2], arguments[1::2], strict=True):
        if not isinstance(name, str) or name not in settings:
            raise Unsupported(f"Unsupported reference line option {name}")
        settings[name] = option
    color = np.asarray(settings["Color"])
    width = settings["LineWidth"]
    alpha = settings["Alpha"]
    horizontal = settings["LabelHorizontalAlignment"]
    vertical = settings["LabelVerticalAlignment"]
    orientation = settings["LabelOrientation"]
    if color.shape != (3,) or color.dtype.kind not in "iuf" or not np.all((color >= 0) & (color <= 1)):
        raise NumericalError("Expected one normalized RGB color")
    if not isinstance(width, Real) or not np.isfinite(width) or width <= 0:
        raise NumericalError("LineWidth must be a finite positive number")
    if not isinstance(alpha, Real) or not 0 <= alpha <= 1:
        raise NumericalError("Reference line Alpha must be between zero and one")
    if (horizontal not in ("left", "center", "right") or vertical not in ("top", "middle", "bottom")
            or settings["HandleVisibility"] not in ("on", "off")):
        raise Unsupported("Unlinked reference line alignment or visibility")
    if not isinstance(orientation, str) or orientation not in ("aligned", "horizontal"):
        raise Unsupported("Reference line LabelOrientation requires aligned or horizontal")
    if not all(isinstance(settings[name], str) for name in ("DisplayName", "Tag")):
        raise Unsupported("Reference line DisplayName and Tag require scalar text")
    guide = AxesGuide(axis, dimension, float(value), style, str(label),
                      tuple(color.tolist()), float(width), horizontal, vertical, orientation,
                      settings["HandleVisibility"] == "on", settings["DisplayName"], settings["Tag"],
                      y_side=axis.active_y_side if dimension == "y" else "left", alpha=float(alpha))
    axis.guides.append(guide)
    axis.paint_order.append(guide)
    return guide


@dataclass(frozen=True)
class LineAppearance:
    style: str = "-"
    marker: str = ""
    marker_size: float = 6
    marker_face: tuple | None = None
    marker_edge: tuple | None = None


@dataclass(frozen=True)
class DataTipRow:
    label: str
    values: tuple


class DataTipRows(tuple):
    pass


def data_tip_row(label, value):
    data = np.asarray(value)
    if (not isinstance(label, str) or data.dtype.kind not in "biuf"
            or data.ndim > 2 or (data.ndim == 2 and 1 not in data.shape)):
        raise Unsupported("dataTipTextRow requires a text label and numeric vector")
    return DataTipRow(label, tuple(data.ravel(order="F").tolist()))


@dataclass(eq=False)
class GraphicsLine(GraphicsHandle):
    properties = frozenset({
        "DataTipTemplate", "XData", "YData", "DisplayName", "Tag", "Visible",
        "HandleVisibility", "LineWidth", "LineStyle", "Marker", "MarkerSize", "Type", "Parent", "Color",
        "CapSize", "YNegativeDelta", "YPositiveDelta", "XNegativeDelta", "XPositiveDelta",
    })
    x: list
    y: list
    color: tuple | None
    width: float = .5
    tag: str = ""
    owner: GraphicsAxis | None = None
    appearance: LineAppearance = LineAppearance()
    handle_visible: bool = True
    display_name: str = ""
    visible: bool = True
    error_arms: tuple = ()
    error_deltas: tuple = ()
    cap_size: float | None = None
    data_tip_template: dict | None = None
    y_side: str = "left"
    kind: str = "line"
    primitive_line: bool = False
    color_order_slot: int | None = None
    color_value: float | None = None

    def __getitem__(self, name):
        if name == "Parent":
            return self.owner if self.owner is not None else np.array([])
        if name == "Color":
            if self.color is not None:
                return np.asarray(self.color)
            palette = graphics_color_order(self.owner)
            return np.asarray(palette[(self.color_order_slot or 0) % len(palette)])
        if name == "DataTipTemplate":
            if self.data_tip_template is None:
                rows = DataTipRows((DataTipRow("X", tuple(self.x)), DataTipRow("Y", tuple(self.y))))
                self.data_tip_template = {"DataTipRows": rows}
            return self.data_tip_template
        delta_names = ("YNegativeDelta", "YPositiveDelta", "XNegativeDelta", "XPositiveDelta")
        if self.cap_size is not None and name in (*delta_names, "CapSize"):
            if name == "CapSize":
                return self.cap_size
            index = delta_names.index(name)
            return np.asarray(self.error_deltas[index] if index < len(self.error_deltas) else ())
        values = {
            "XData": self.x, "YData": self.y, "DisplayName": Text(self.display_name), "Tag": Text(self.tag),
            "Type": Text(graphics_type(self)),
            "Visible": Text("on" if self.visible else "off"),
            "HandleVisibility": Text("on" if self.handle_visible else "off"),
            "LineWidth": self.width, "LineStyle": Text(self.appearance.style),
            "Marker": Text(self.appearance.marker or "none"), "MarkerSize": self.appearance.marker_size,
        }
        if name not in values:
            raise Unsupported(f"Unlinked line property {name}")
        value = values[name]
        return np.array(value, copy=True) if name in ("XData", "YData") else value

    def __setitem__(self, name, value):
        if name in ("XData", "YData", "LineWidth", "Marker", "MarkerSize"):
            graphics_set_lines(self, name, value)
        elif name == "Color":
            self.color = graphics_rgb(value)
            self.color_order_slot = None
        elif name == "CapSize" and self.cap_size is not None and isinstance(value, Real) and isfinite(value) and value >= 0:
            self.cap_size = float(value)
        elif name in ("DisplayName", "Tag") and isinstance(value, str):
            setattr(self, "display_name" if name == "DisplayName" else "tag", value)
        elif name in ("Visible", "HandleVisibility") and value in ("on", "off"):
            setattr(self, "visible" if name == "Visible" else "handle_visible", value == "on")
        elif name == "LineStyle" and value in ("-", "--", "-.", ":", "none"):
            self.appearance = replace(self.appearance, style=value)
        else:
            super().__setitem__(name, value)


@dataclass(eq=False)
class GraphicsPatch(GraphicsHandle):
    properties = frozenset({"DisplayName", "Tag", "XData", "YData", "FaceColor", "FaceAlpha", "EdgeColor",
                            "LineWidth"})
    owner: GraphicsAxis
    x: tuple
    y: tuple
    color: tuple
    alpha: float
    handle_visible: bool
    edge: tuple | None = None
    display_name: str = ""
    tag: str = ""
    width: float = .5
    visible: bool = True

    def __getitem__(self, key):
        if key == "DisplayName":
            return Text(self.display_name)
        if key == "Tag":
            return Text(self.tag)
        if key in ("XData", "YData"):
            return np.asarray(self.x if key == "XData" else self.y)
        if key == "FaceColor":
            return np.asarray(self.color)
        if key == "FaceAlpha":
            return self.alpha
        if key == "EdgeColor":
            return Text("none") if self.edge is None else np.asarray(self.edge)
        if key == "LineWidth":
            return self.width
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        if key in ("XData", "YData"):
            self.x, self.y = patch_coordinates(value if key == "XData" else self.x,
                                               value if key == "YData" else self.y)
        elif key == "FaceColor":
            self.color = graphics_rgb(value)
        elif key == "EdgeColor":
            self.edge = None if isinstance(value, str) and value == "none" else graphics_rgb(value)
        elif key == "FaceAlpha" and isinstance(value, Real) and 0 <= value <= 1:
            self.alpha = value
        elif key == "LineWidth":
            self.width, _ = graphics_line_sizes(value, 1)
        elif key == "HandleVisibility" and value in ("on", "off"):
            self.handle_visible = value == "on"
        else:
            super().__setitem__(key, value)


@dataclass(frozen=True, eq=False)
class GraphicsSurface(GraphicsHandle):
    properties = frozenset({"XData", "YData", "ZData", "CData", "DisplayName"})
    owner: GraphicsAxis
    vertices: np.ndarray
    colors: np.ndarray
    display_name: str
    coordinates: tuple
    handle_visible: bool = True

    def __getitem__(self, key):
        if key in ("XData", "YData", "ZData"):
            return self.coordinates[("XData", "YData", "ZData").index(key)].copy()
        if key == "CData":
            return self.colors.copy()
        if key == "DisplayName":
            return self.display_name
        return super().__getitem__(key)


def graphics_surface(axis, x, y, z, colors, *pairs):
    from surface_geometry import surface_coordinates

    axis = graphics_axis(axis)
    settings = named_arguments(pairs, {}, ("DisplayName", "EdgeColor", "FaceColor"))
    if settings["EdgeColor"] is not MISSING or settings["FaceColor"] is not MISSING:
        if (settings["EdgeColor"] != "none" or settings["FaceColor"] != "interp"
                or not np.all(np.asarray(z) == 0) or not np.all(x == x[0, :]) or not np.all(y == y[:, :1])):
            raise Unsupported("Expected a flat rectilinear interpolated surface without edges")
        # Sample the piecewise-linear surface on a uniform raster, preserving duplicate layer edges.
        xs, ys = x[0], y[:, 0]
        if np.any(np.diff(ys) < 0) or np.any(np.diff(xs) <= 0) or ys[-1] <= ys[0]:
            raise Unsupported("Surface coordinates must increase")
        height, width = max(512, len(ys)), max(512, len(xs))
        sample_y = ys[0] + (np.arange(height)+.5)*(ys[-1]-ys[0])/height
        sample_x = xs[0] + (np.arange(width)+.5)*(xs[-1]-xs[0])/width
        horizontal = np.stack([np.interp(sample_x, xs, row) for row in colors])
        data = np.column_stack([np.interp(sample_y, ys, col) for col in horizontal.T])
        image = graphics_scaled_image(axis, data)
        axis.x_bounds, axis.y_bounds = (xs[0], xs[-1]), (ys[0], ys[-1])
        axis.raster_domain = (*axis.x_bounds, *axis.y_bounds)
        return image
    name = settings["DisplayName"]
    if name is not MISSING and not isinstance(name, str):
        raise Unsupported("Surface DisplayName requires scalar text")
    vertices, colors = surface_coordinates(x, y, z, colors)
    handle = GraphicsSurface(axis, vertices, colors, "" if name is MISSING else name,
                             tuple(np.array(value, copy=True) for value in (x, y, z)))
    axis.paint_order.append(handle)
    return handle


def graphics_view(axis, azimuth, elevation):
    axis = graphics_axis(axis)
    if not all(isinstance(angle, Real) and np.isfinite(angle) for angle in (azimuth, elevation)):
        raise NumericalError("View angles must be finite scalars.")
    if not -90 <= elevation <= 90:
        raise Unsupported("View elevation must be between -90 and 90 degrees")
    axis.view_angles = float(azimuth), float(elevation)


@dataclass(eq=False)
class GraphicsArea(GraphicsHandle):
    properties = frozenset({"XData", "YData", "BaseValue", "FaceColor", "FaceAlpha",
                            "EdgeColor", "LineWidth", "DisplayName"})
    owner: GraphicsAxis
    x: tuple
    y: tuple
    base: float
    color: tuple
    edge: tuple | None
    alpha: float
    width: float
    display_name: str
    handle_visible: bool = True

    def __getitem__(self, key):
        if key in ("XData", "YData"):
            return np.asarray(self.x if key == "XData" else self.y)
        values = {"BaseValue": self.base, "FaceColor": np.asarray(self.color), "FaceAlpha": self.alpha,
                  "EdgeColor": Text("none") if self.edge is None else np.asarray(self.edge),
                  "LineWidth": self.width, "DisplayName": Text(self.display_name)}
        return values[key] if key in values else super().__getitem__(key)


def graphics_area(axis, x, y, *options):
    axis = graphics_axis(axis)
    if axis.right_y is not None or axis.x_scale != "linear" or axis.y_scale != "linear":
        raise Unsupported("Area plots require a single linear axes")
    xs, ys = graphics_line_vectors(x, y)
    if not np.all(np.isfinite(xs)) or not np.all(np.isfinite(ys)):
        raise Unsupported("Area plots require finite coordinates")
    base = 0
    if options and not isinstance(options[0], str):
        base, *options = options
    if not isinstance(base, Real) or not np.isfinite(base):
        raise NumericalError("Area BaseValue must be a finite scalar")
    names = options[::2]
    allowed = {"FaceColor", "EdgeColor", "FaceAlpha", "LineWidth", "DisplayName"}
    if len(options) % 2 or any(not isinstance(name, str) or name not in allowed for name in names) or len(set(names)) != len(names):
        raise Unsupported("Unsupported or duplicate area option")
    settings = dict(zip(names, options[1::2], strict=True))
    alpha = settings.get("FaceAlpha", 1)
    label = settings.get("DisplayName", "")
    if not isinstance(alpha, Real) or not 0 <= alpha <= 1 or not isinstance(label, str):
        raise NumericalError("Area requires a valid FaceAlpha and text DisplayName")
    width, _ = graphics_line_sizes(settings.get("LineWidth", .5), 1)
    color = settings["FaceColor"] if "FaceColor" in settings else graphics_series_color(axis)
    edge = settings.get("EdgeColor", (0., 0., 0.))
    item = GraphicsArea(axis, tuple(xs), tuple(ys),
                        float(base), graphics_rgb(color),
                        None if isinstance(edge, str) and edge == "none" else graphics_rgb(edge),
                        float(alpha), width, label)
    if not axis.held:
        graphics_clear(axis)
    axis.paint_order.append(item)
    advance_graphics_color(axis)
    return item


@dataclass(eq=False)
class GraphicsBar(GraphicsHandle):
    properties = frozenset({"BaseLine", "XData", "YData", "CData", "FaceColor", "FaceAlpha",
                            "EdgeColor", "LineWidth", "BarWidth", "BaseValue", "Horizontal", "DisplayName"})
    owner: GraphicsAxis
    x: tuple
    y: tuple
    width: float
    spacing: float
    face: str | tuple
    edge: str | tuple | None
    alpha: float
    edge_width: float = 1.
    colors: tuple = ()
    handle_visible: bool = True
    baseline: dict = field(default_factory=lambda: {"LineStyle": "-"})
    horizontal: bool = False
    display_name: str = ""
    base: float = 0.
    visible: bool = True

    def __getitem__(self, key):
        if key == "BaseLine":
            return self.baseline
        values = {"XData": np.asarray(self.x), "YData": np.asarray(self.y),
                  "CData": np.asarray(self.colors), "FaceAlpha": self.alpha, "BaseValue": self.base,
                  "DisplayName": Text(self.display_name),
                  "FaceColor": Text(self.face) if isinstance(self.face, str) else np.asarray(self.face),
                  "EdgeColor": (Text(self.edge or "none") if self.edge is None or isinstance(self.edge, str)
                                else np.asarray(self.edge)),
                  "LineWidth": self.edge_width, "BarWidth": self.width / self.spacing,
                  "Horizontal": Text("on" if self.horizontal else "off")}
        return values[key] if key in values else super().__getitem__(key)

    def __setitem__(self, key, value):
        if key == "CData":
            colors = np.asarray(value)
            if colors.shape != (len(self.x), 3):
                raise Unsupported("Bar CData requires one RGB row per bar")
            if colors.dtype in (np.dtype("uint8"), np.dtype("uint16")):
                colors = colors / np.iinfo(colors.dtype).max
            self.colors = tuple(graphics_rgb(color) for color in colors)
        elif key in ("XData", "YData"):
            x, y = graphics_line_vectors(value if key == "XData" else self.x,
                                         value if key == "YData" else self.y)
            ordered = np.sort(x)
            if not np.isfinite(ordered).all() or len(set(ordered)) != len(ordered):
                raise NumericalError("Bar positions must be distinct and finite")
            if self.colors and len(x) != len(self.colors):
                raise Unsupported("Bar coordinates require matching color rows")
            spacing = float(np.min(np.diff(ordered))) if len(ordered) >= 2 else 1.
            self.width *= spacing / self.spacing
            self.spacing = spacing
            self.x, self.y = tuple(x), tuple(y)
        elif key == "DisplayName" and isinstance(value, str):
            self.display_name = value
        elif key == "HandleVisibility" and value in ("on", "off"):
            self.handle_visible = value == "on"
        elif key == "Horizontal" and value in ("on", "off"):
            self.horizontal = value == "on"
        elif key == "FaceColor":
            self.face = str(value) if isinstance(value, str) and value in ("flat", "none") else graphics_rgb(value)
        elif key == "EdgeColor":
            if isinstance(value, str) and value in ("flat", "none"):
                self.edge = "flat" if value == "flat" else None
            else:
                self.edge = graphics_rgb(value)
        elif key == "FaceAlpha" and isinstance(value, Real) and 0 <= value <= 1:
            self.alpha = value
        elif key == "BarWidth" and isinstance(value, Real) and 0 < value <= 1:
            self.width = value * self.spacing
        elif key == "BaseValue" and isinstance(value, Real) and isfinite(value):
            self.base = value
        elif key == "LineWidth":
            self.edge_width, _ = graphics_line_sizes(value, 1)
        else:
            super().__setitem__(key, value)

    def rectangles(self):
        half = self.width / 2
        for index, (x, y) in enumerate(zip(self.x, self.y, strict=True)):
            if np.isfinite(y):
                mapped = self.colors[index] if self.colors else (.066, .443, .745)
                face = mapped if self.face == "flat" else None if self.face == "none" else self.face
                edge = mapped if self.edge == "flat" else self.edge
                bounds = ((self.base, y, x - half, x + half) if self.horizontal
                          else (x - half, x + half, self.base, y))
                yield bounds, face, edge


def passive_graphics_property(handle, key):
    return isinstance(handle, (GraphicsLine, GraphicsPatch, GraphicsBar, AxesAnnotation, AxesGuide)) and key in (
        "HitTest", "PickableParts")


def graphics_has_property(handle, key):
    if not isinstance(key, str):
        raise NumericalError("isprop requires a scalar property name")
    if isinstance(handle, GraphicsHandles):
        return np.asarray([graphics_has_property(item, key) for item in handle], dtype=bool).reshape(handle.shape)
    key = key.casefold()
    if isinstance(handle, GraphicsAxis):
        if key == "layout":
            return handle.layout is not None
        if key == "position":
            return handle.geometry is not None or handle.pixel_position is not None
        if key == "innerposition":
            return handle.geometry is not None
    if isinstance(handle, GraphicsLine) and handle.cap_size is None and key in (
            "capsize", "ynegativedelta", "ypositivedelta", "xnegativedelta", "xpositivedelta"):
        return False
    if isinstance(handle, GraphicsHandle):
        return (any(key == name.casefold() for name in handle.properties)
                or key == "type" and bool(graphics_type(handle))
                or key in ("parent", "visible", "handlevisibility") and hasattr(handle, "owner")
                or passive_graphics_property(handle, {"hittest": "HitTest", "pickableparts": "PickableParts"}.get(key)))
    return False


def graphics_get_property(handle, name):
    if not isinstance(name, str):
        raise Unsupported("get requires a scalar graphics property name")
    if isinstance(handle, GraphicsChildren):
        handle = handle.handles()
    if isinstance(handle, GraphicsHandles):
        if not handle:
            return np.empty((0, 0))
        if len(handle) > 1:
            return Cell((graphics_get_property(item, name) for item in handle),
                        shape=(len(handle), 1))
        handle = handle[0]
    if isinstance(handle, GraphicsHandle):
        properties = handle.properties
    else:
        raise Unsupported("get requires a staged graphics handle")
    for key in properties:
        if key.casefold() == name.casefold() and graphics_has_property(handle, key):
            return handle[key]
    raise Unsupported(f"Unlinked graphics property: {name}")


def graphics_axis_property(axis, name, value):
    graphics_axis(axis)[name] = value


def graphics_bar_horizontal(axis, values, *options):
    return graphics_bar(axis, values, *options, horizontal=True)


def graphics_bar(axis, values, *options, horizontal=False):
    axis = graphics_axis(axis)
    values = np.asarray(values)
    if options and not isinstance(options[0], str):
        x = values
        values, *options = options
    else:
        x = np.arange(1, values.size + 1)
    xs, ys = graphics_line_vectors(x, values)
    width = .8
    if options and not isinstance(options[0], str):
        width, *options = options
    if not isinstance(width, Real) or not np.isfinite(width) or not 0 < width <= 1:
        raise Unsupported("Bar width must be a fraction between zero and one")
    ordered = np.sort(xs)
    if not np.all(np.isfinite(ordered)) or len(ordered) != len(set(ordered)):
        raise NumericalError("Bar positions must be distinct and finite")
    spacing = float(np.min(np.diff(ordered))) if len(ordered) >= 2 else 1.
    width *= spacing
    names = options[::2]
    allowed = {"FaceColor", "EdgeColor", "FaceAlpha", "LineWidth", "HitTest", "DisplayName"}
    if len(options) % 2 or any(not isinstance(name, str) or name not in allowed for name in names) or len(set(names)) != len(names):
        raise Unsupported("Unsupported or duplicate bar option")
    settings = dict(zip(names, options[1::2], strict=True))
    face = settings.get("FaceColor", "flat")
    edge = settings.get("EdgeColor", "none")
    alpha = settings.get("FaceAlpha", 1)
    display_name = settings.get("DisplayName", "")
    if settings.get("HitTest", "off") != "off" or not isinstance(display_name, str):
        raise Unsupported("Bar requires passive hit testing and a scalar DisplayName")
    edge_width, _ = graphics_line_sizes(settings.get("LineWidth", 1), 1)
    if not isinstance(alpha, Real) or not 0 <= alpha <= 1:
        raise NumericalError("Bar FaceAlpha must be between zero and one")
    face = "flat" if isinstance(face, str) and face == "flat" else graphics_rgb(face)
    edge = None if isinstance(edge, str) and edge == "none" else graphics_rgb(edge)
    if not axis.held:
        graphics_clear(axis)
    bar = GraphicsBar(axis, tuple(xs), tuple(ys), float(width), spacing, face, edge, float(alpha),
                      edge_width, horizontal=horizontal, display_name=display_name)
    axis.paint_order.append(bar)
    return bar


def patch_coordinates(x, y):
    xs, ys = graphics_line_vectors(x, y)
    if len(xs) < 3 or not np.isfinite(xs).all() or not np.isfinite(ys).all():
        raise Unsupported("Patch requires at least three finite polygon coordinates")
    return tuple(xs), tuple(ys)


def graphics_patch(axis, *arguments):
    axis = graphics_axis(axis)
    if arguments and isinstance(arguments[0], str) and arguments[0] in ("XData", "YData"):
        options = arguments
        x = y = MISSING
        color = graphics_series_color(axis)
    elif len(arguments) >= 3:
        x, y, color, *options = arguments
    else:
        raise Unsupported("Patch requires polygon coordinates and a face color")
    names = options[::2]
    permitted = {"XData", "YData", "FaceColor", "FaceAlpha", "EdgeColor", "LineWidth",
                 "HandleVisibility", "HitTest", "PickableParts", "DisplayName", "Tag"}
    if (len(options) % 2 or any(not isinstance(name, str) or name not in permitted for name in names)
            or len(set(names)) != len(names)):
        raise Unsupported("Unsupported or duplicate patch option")
    settings = dict(zip(names, options[1::2], strict=True))
    if settings.get("HitTest", "off") != "off" or settings.get("PickableParts", "none") != "none":
        raise Unsupported("Only noninteractive staged patches are linked")
    visibility = settings.get("HandleVisibility", "on")
    if not isinstance(visibility, str) or visibility not in ("on", "off"):
        raise Unsupported("Patch HandleVisibility requires on or off")
    alpha = settings.get("FaceAlpha", 1.)
    if not isinstance(alpha, Real) or not np.isfinite(alpha) or not 0 <= alpha <= 1:
        raise NumericalError("Patch FaceAlpha must be between zero and one")
    xs, ys = patch_coordinates(settings.get("XData", x), settings.get("YData", y))
    face = graphics_rgb(settings.get("FaceColor", color))
    if face is None:
        raise Unsupported("Patch requires a solid RGB face color")
    border = settings.get("EdgeColor", "none")
    edge = None if isinstance(border, str) and border == "none" else graphics_rgb(border)
    width, _ = graphics_line_sizes(settings.get("LineWidth", .5), 1)
    display_name = settings.get("DisplayName", "")
    tag = settings.get("Tag", "")
    if not isinstance(display_name, str) or not isinstance(tag, str):
        raise Unsupported("Patch DisplayName and Tag require scalar text")
    patch = GraphicsPatch(axis, xs, ys, face, float(alpha), visibility == "on", edge=edge,
                         display_name=display_name, tag=tag, width=width)
    axis.paint_order.append(patch)
    return patch

def graphics_stack(handles, position):
    values = handles if isinstance(handles, GraphicsHandles) else [handles]
    if position not in ("top", "bottom") or not all(
            isinstance(handle, GraphicsPatch) and is_graphics(handle) for handle in values):
        raise Unsupported("Only top/bottom stacking of staged patches is linked")
    for handle in reversed(values) if position == "top" else values:
        order = handle.owner.paint_order
        order.remove(handle)
        order.insert(len(order) if position == "top" else 0, handle)


class GraphicsPlaceholder(GraphicsHandle):
    """Empty slot in a MATLAB graphics handle vector."""


class GraphicsHandles(list):
    def __getitem__(self, key):
        if isinstance(key, str):
            if len(self) != 1:
                raise Unsupported("Graphics property access requires one handle")
            return self[0][key]
        return super().__getitem__(key)

    def __init__(self, values=(), *, column=None, empty_square=None):
        super().__init__(values)
        self.column = getattr(values, "column", True) if column is None else column
        self.empty_square = (getattr(values, "empty_square", False) if empty_square is None else empty_square)

    @property
    def shape(self):
        if not self and self.empty_square:
            return (0, 0)
        return (len(self), 1) if self.column else (1, len(self))


@dataclass(frozen=True)
class GraphicsChildren:
    axis: GraphicsAxis
    items: tuple

    def handles(self):
        return GraphicsHandles(self.items)


def pixel_rectangle(value):
    data = np.asarray(value)
    if (data.shape not in ((4,), (1, 4)) or data.dtype.kind not in "iuf" or not np.isfinite(data).all()
            or np.any(data.flat[2:] <= 0)):
        raise NumericalError("Position requires a finite pixel rectangle with positive dimensions")
    return tuple(map(float, data.flat))


def staged_figure(*pairs, **named):
    options = named_arguments(pairs, named, ("Visible", "Color", "Units", "MenuBar", "ToolBar", "HandleVisibility"))
    if options["Visible"] != "off":
        raise Unsupported("Only explicitly hidden figures are linked")
    if (options["Units"] not in (MISSING, "pixels") or options["MenuBar"] not in (MISSING, "none")
            or options["ToolBar"] not in (MISSING, "none") or options["HandleVisibility"] not in (MISSING, "off", "on")):
        raise Unsupported("Staged figures link pixel units and inactive menus and toolbars")
    color = options["Color"]
    if color is MISSING or isinstance(color, str) and color in ("w", "white"):
        color = (1., 1., 1.)
    color = graphics_rgb(color)
    return StagedFigure(color)


def staged_axes(*pairs, **named):
    if pairs and isinstance(pairs[0], StagedFigure):
        pairs = ("Parent", *pairs)
    options = named_arguments(pairs, named, ("Parent", "Units", "Position"))
    figure = options["Parent"]
    if not isinstance(figure, StagedFigure) or figure.closed:
        raise Unsupported("Staged axes require a live hidden parent")
    position = options["Position"]
    if options["Units"] not in (MISSING, "pixels") or position is not MISSING and options["Units"] != "pixels":
        raise Unsupported("Explicit staged axes positions require pixel units")
    axis = GraphicsAxis(figure=figure, pixel_position=None if position is MISSING else pixel_rectangle(position))
    if figure.axes and (axis.pixel_position is None or any(item.pixel_position is None for item in figure.axes)):
        raise Unsupported("Multi-panel figures require explicit pixel positions for all axes")
    figure.axes.append(axis)
    return axis


def copy_plot_child(child, owner):
    if isinstance(child, GraphicsBoxChart):
        return replace(child, owner=owner, parts=tuple(copy_plot_child(part, owner) for part in child.parts))
    values = {item.name: deepcopy(getattr(child, item.name)) for item in fields(child)
              if item.name not in ("owner", "data_tip_template")}
    if hasattr(child, "owner"):
        values["owner"] = owner
    return type(child)(**values)


def copy_graphics_object(source, parent):
    if isinstance(source, GraphicsAxis):
        if source.right_y is not None:
            raise Unsupported("copyobj does not support dual Y rulers")
        if not is_graphics(source) or not isinstance(parent, StagedFigure) or parent.closed or parent.axes:
            raise Unsupported("copyobj requires a valid axes and an empty staged figure")
        context = {"figure", "panel", "geometry", "linked_x_axes", "linked_y_axes", "y_limit_listeners",
                   "toolbar", "default_interactivity", "interactions", "layout",
                   "legend", "legend_handles", "legend_handle", "colorbar", "vectors", "paint_order",
                   "annotations", "guides", "raster_handle", "labels", "rulers", "resize_callback"}
        values = {item.name: deepcopy(getattr(source, item.name)) for item in fields(source)
                  if item.name not in context}
        copied = GraphicsAxis(figure=parent, **values)
        children = {id(child): copy_plot_child(child, copied) for child in source.paint_order}
        for chart in source.paint_order:
            if isinstance(chart, GraphicsBoxChart):
                children.update((id(old), new) for old, new in zip(chart.parts, children[id(chart)].parts, strict=True))
        for field_name in ("paint_order", "vectors", "annotations", "guides"):
            setattr(copied, field_name, [children[id(child)] for child in getattr(source, field_name)])
        if source.raster_handle is not None:
            copied.raster_handle = copy_plot_child(source.raster_handle, copied)
        parent.axes.append(copied)
        return copied

    if not isinstance(parent, GraphicsAxis) or not is_graphics(parent):
        raise Unsupported("copyobj requires a valid destination axes for plot children")
    vector = isinstance(source, GraphicsHandles)
    items = source if vector else (source,)
    if len({id(item) for item in items}) != len(items) or not all(
            isinstance(item, (GraphicsLine, GraphicsPatch, GraphicsBar, GraphicsArea, GraphicsBoxChart,
                              AxesAnnotation, GraphicsSurface, GraphicsImage)) and is_graphics(item)
            for item in items):
        raise Unsupported("copyobj links distinct supported plot handles")
    images = [item for item in items if isinstance(item, GraphicsImage)]
    if images and (len(images) != 1 or images[0] is not items[-1]
                   or parent.raster_handle is not None or parent.paint_order):
        raise Unsupported("copyobj links one bottom image layer into an empty axes")
    copied = [copy_plot_child(item, parent) for item in items]
    if images:
        original, = images
        raster = copied[-1]
        parent.raster_handle = raster
        parent.raster = deepcopy(original.owner.raster)
        parent.raster_domain = original.owner.raster_domain
        if raster.data.ndim == 2:
            limits = None if raster.mapping == "direct" else (
                parent.surface_color_limits or automatic_image_limits(raster.data))
            parent.indexed_raster = (raster.data, limits)
    # MATLAB child handles are front-to-back while the renderer paints back-to-front.
    paint_order = list(reversed(copied[:-1] if images else copied))
    parent.paint_order.extend(paint_order)
    for child in paint_order:
        parent.vectors.extend(part for part in (child.parts if isinstance(child, GraphicsBoxChart) else (child,))
                              if isinstance(part, GraphicsLine))
    parent.annotations.extend(child for child in paint_order if isinstance(child, AxesAnnotation))
    return GraphicsHandles(copied, column=source.column) if vector else copied[0]


def open_figure(path, visibility):
    from fig_runtime import read_hidden_figure

    return read_hidden_figure(path, visibility)


def save_figure(figure, path):
    from fig_export import write_editable_figure

    write_editable_figure(figure, path)


def close_figure(figure):
    if isinstance(figure, VideoHandle):
        figure.close()
        return
    if not isinstance(figure, StagedFigure):
        raise Unsupported("close requires a linked hidden figure")
    for axis in figure.axes:
        graphics_clear(axis)
    figure.closed = True
    figure.axes.clear()
    return True


def graphics_axis(axis):
    if not isinstance(axis, GraphicsAxis):
        raise NumericalError("A graphics call requires a declared axes handle")
    return axis


def graphics_image(axis, *args):
    axis = graphics_axis(axis)
    coordinates = None
    mapping = "direct"
    if len(args) == 1:
        value = args[0]
    elif len(args) == 3:
        x, y, value = args
        coordinates = x, y
    else:
        names = ("CData", "XData", "YData", "HitTest", "PickableParts", "CDataMapping")
        settings = named_arguments(args, {}, names)
        value = settings["CData"]
        if (settings["HitTest"] not in (MISSING, "off")
                or settings["PickableParts"] not in (MISSING, "none")):
            raise Unsupported("Positioned images require passive graphics controls")
        if settings["XData"] is not MISSING or settings["YData"] is not MISSING:
            coordinates = settings["XData"], settings["YData"]
        if settings["CDataMapping"] is not MISSING:
            mapping = settings["CDataMapping"]
    if mapping not in ("direct", "scaled"):
        raise Unsupported("image requires direct or scaled CData mapping")
    if np.ndim(value) == 2 and mapping == "scaled":
        return graphics_scaled_image(axis, *(coordinates or ()), value)
    data = np.array(value, copy=True, order="C")
    raster = image_raster(data, mapping)
    domain = None
    if coordinates is not None:
        rows, columns = data.shape[:2]
        x, y = coordinates
        domain = (*raster_edges(x, columns), *raster_edges(y, rows))
    prepare_raster(axis, data.shape[:2])
    rows, columns = data.shape[:2]
    axis.raster_domain = domain or (0.5, columns + 0.5, 0.5, rows + 0.5)
    if domain is not None and not axis.held:
        axis.x_bounds, axis.y_bounds = domain[:2], domain[2:]
    axis.raster = raster
    axis.raster_handle = GraphicsImage(data, axis, coordinates=coordinates, mapping=mapping)
    if raster is None:
        axis.indexed_raster = (data, None)
    return axis.raster_handle


def image_raster(data, mapping):
    if mapping not in ("direct", "scaled"):
        raise Unsupported("image requires direct or scaled CData mapping")
    if data.ndim == 3:
        return image_pixels(data)
    accepted = "buf" if mapping == "direct" else "iuf"
    if (data.ndim != 2 or not data.size or data.dtype.kind not in accepted or not np.isfinite(data).all()):
        raise Unsupported("Image CData requires a finite matrix in the selected mapping mode")
    return None


def prepare_raster(axis, shape):
    if axis.held:
        if axis.raster_handle is not None or axis.paint_order:
            raise Unsupported("A held image must be the bottom layer of an empty axes")
        return
    graphics_clear(axis)
    height, width = shape
    axis.reverse_y = True
    axis.boxed = True
    axis.x_bounds, axis.y_bounds = (0.5, width + 0.5), (0.5, height + 0.5)


def graphics_color_limits(values):
    limits = np.asarray(values)
    if (limits.shape not in ((2,), (1, 2), (2, 1)) or limits.dtype.kind not in "iuf"
            or not np.isfinite(limits).all() or limits.flat[0] >= limits.flat[1]):
        raise NumericalError("Color limits must be finite and increasing.")
    return tuple(map(float, limits.flat))


def raster_edges(values, count):
    centers = np.asarray(values)
    if (centers.shape not in ((2,), (1, 2), (2, 1)) or centers.dtype.kind not in "iuf"
            or not np.isfinite(centers).all() or count < 2):
        raise Unsupported("Positioned images require increasing coordinate endpoints and at least two samples")
    low, high = map(float, centers.flat)
    if low >= high:
        raise Unsupported("Positioned image endpoints must be increasing")
    half_step = (high - low) / (2 * (count - 1))
    return low - half_step, high + half_step


def automatic_image_limits(data):
    if np.isnan(data).all():
        return (0., 1.)
    low, high = float(np.nanmin(data)), float(np.nanmax(data))
    return (low, high) if low < high else graphics_color_limits([low - 1, high + 1])


def graphics_scaled_image(axis, *args):
    axis = graphics_axis(axis)
    coordinates = len(args) == 3
    if coordinates:
        x, y, value = args
    else:
        value = args[0]
    data = np.asarray(value)
    if data.ndim != 2 or not data.size or data.dtype.kind not in "iuf" or np.isinf(data).any():
        raise Unsupported("imagesc requires nonempty real matrices without infinities")
    limits = graphics_color_limits(args[1]) if len(args) == 2 else automatic_image_limits(data)
    if coordinates:
        x_bounds, y_bounds = raster_edges(x, data.shape[1]), raster_edges(y, data.shape[0])
    if axis.held and coordinates:
        if any(isinstance(item, (GraphicsLine, GraphicsPatch, GraphicsBar)) for item in axis.paint_order) or axis.raster is not None or axis.indexed_raster is not None:
            raise Unsupported("Held image layers are not linked")
    else:
        prepare_raster(axis, data.shape)
    if coordinates:
        axis.raster_domain = (*x_bounds, *y_bounds)
        if axis.x_bounds is None or not axis.held:
            axis.x_bounds = x_bounds
        if axis.y_bounds is None or not axis.held:
            axis.y_bounds = y_bounds
    axis.raster_handle = GraphicsImage(data.copy(), axis, coordinates=(x, y) if coordinates else None,
                                       mapping="scaled")
    axis.indexed_raster = (axis.raster_handle.data, limits)
    if axis.colormap is None:
        # The Python target supplies a neutral default ramp. Explicit App maps
        # take precedence and are used unchanged.
        axis.colormap = np.broadcast_to(np.linspace(0, 1, 256)[:, None], (256, 3))


    return axis.raster_handle


def graphics_set_color_limits(axis, limits):
    axis = graphics_axis(axis)
    limits = graphics_color_limits(limits)
    if axis.indexed_raster is not None and axis.indexed_raster[1] is not None:
        axis.indexed_raster = (axis.indexed_raster[0], limits)
    else:
        axis.surface_color_limits = limits


def graphics_colormap(axis, colors=MISSING):
    axis = graphics_axis(axis)
    if colors is MISSING:
        if axis.colormap is None:
            raise NumericalError("No color map is available for the selected axes.",
                                 identifier="labkit:python:ColormapUnavailable")
        return axis.colormap.copy()
    data = np.asarray(colors)
    if (data.ndim != 2 or not len(data) or data.shape[1] != 3 or data.dtype.kind not in "iuf"
            or not np.all((data >= 0) & (data <= 1))):
        raise NumericalError("Expected a nonempty colormap of RGB values in [0, 1].")
    axis.colormap = data.copy()
    return axis.colormap.copy()


def graphics_colorbar(axis, mode=None):
    axis = graphics_axis(axis)
    if mode == "off":
        axis.colorbar = None
        return None
    if mode is not None and (not isinstance(mode, str) or mode not in COLORBAR_LOCATIONS):
        raise Unsupported("Unsupported colorbar location")
    if axis.colorbar is None:
        axis.colorbar = GraphicsColorbar(axis, mode or "eastoutside")
    elif mode is not None:
        axis.colorbar.location = mode
    return axis.colorbar


def mapped_raster(axis):
    if axis.indexed_raster is None or axis.colormap is None:
        raise Unsupported("Indexed images require an explicit numeric colormap")
    data, limits = axis.indexed_raster
    return image_pixels(map_colors(axis, data, limits))


def map_colors(axis, data, limits):
    if limits is None:
        offset = 1 if data.dtype.kind == "f" else 0
        index = np.clip(np.trunc(data) - offset, 0, len(axis.colormap) - 1).astype(np.intp)
    else:
        if axis.color_scale == "log":
            if limits[0] <= 0:
                raise NumericalError("Logarithmic color limits must be positive")
            data = np.log(np.maximum(data, limits[0]))
            limits = np.log(limits)
        fraction = np.nan_to_num(np.clip((data - limits[0]) / (limits[1] - limits[0]), 0, 1))
        index = np.minimum((fraction * len(axis.colormap)).astype(np.intp), len(axis.colormap) - 1)
    return axis.colormap[index]


def graphics_box(axis, mode):
    graphics_mode(axis, "boxed", mode)


def graphics_rectangle(axis, *options):
    axis = graphics_axis(axis)
    names = options[::2]
    if (len(options) % 2 or len(set(names)) != len(names)
            or set(names) - {"Position", "Curvature", "EdgeColor", "LineWidth", "LineStyle", "Tag", "HitTest", "PickableParts", "HandleVisibility"}):
        raise Unsupported("Unsupported rectangle graphics options")
    settings = dict(zip(names, options[1::2], strict=True))
    rect = np.asarray(settings.get("Position", (0, 0, 1, 1)))
    if (rect.dtype.kind not in "iuf" or rect.size != 4 or not np.isfinite(rect).all()
            or settings.get("HitTest", "off") != "off" or settings.get("PickableParts", "none") != "none"):
        raise Unsupported("Graphics rectangle requires a finite position and passive rendering")
    x, y, width, height = rect.ravel()
    if min(width, height) <= 0:
        raise Unsupported("Graphics rectangle extent must be positive")
    curvature = np.asarray(settings.get("Curvature", [0, 0]))
    if (curvature.dtype.kind not in "iuf" or curvature.shape not in ((), (2,), (1, 2))
            or not np.all((curvature >= 0) & (curvature <= 1))):
        raise NumericalError("Rectangle Curvature requires one or two fractions between zero and one")
    rx, ry = np.broadcast_to(curvature.ravel(), (2,)) * (width, height) / 2
    if rx == 0 or ry == 0:
        x_data = [x, x + width, x + width, x, x]
        y_data = [y, y, y + height, y + height, y]
    else:
        # Each corner is one quarter of an ellipse. The intervening edges
        # connect the tangent points, including for asymmetric curvature.
        angles = np.linspace(0, np.pi / 2, 33) + np.arange(4)[:, None] * np.pi / 2
        cx = np.array([x + width - rx, x + rx, x + rx, x + width - rx])
        cy = np.array([y + height - ry, y + height - ry, y + ry, y + ry])
        xs = (cx[:, None] + rx * np.cos(angles)).ravel()
        ys = (cy[:, None] + ry * np.sin(angles)).ravel()
        x_data = np.append(xs, xs[0])
        y_data = np.append(ys, ys[0])
    line = graphics_line(axis, x_data, y_data,
                         "Color", settings.get("EdgeColor", "k"), "LineWidth", settings.get("LineWidth", .5),
                         "LineStyle", settings.get("LineStyle", "-"), "Tag", settings.get("Tag", ""),
                         "HandleVisibility", settings.get("HandleVisibility", "on"))
    line.kind = "rectangle"
    return line


def graphics_plot(axis, x, y, *options, advance_color=True):
    axis = graphics_axis(axis)
    if isinstance(x, dict) and hasattr(x, "geometry"):
        settings = named_arguments((y, *options), {}, ("FaceColor", "EdgeColor", "FaceAlpha"))
        edge, face = settings["EdgeColor"], settings["FaceColor"]
        handles = GraphicsHandles()
        if not isinstance(face, str) or face != "none":
            alpha = 1 if settings["FaceAlpha"] is MISSING else settings["FaceAlpha"]
            for triangle in x.triangles():
                handles.append(graphics_patch(axis, triangle[:, 0], triangle[:, 1], face, "FaceAlpha", alpha))
        for ring in x.boundaries():
            handles.append(graphics_line(axis, ring[:, 0], ring[:, 1], "Color", edge))
        return handles
    if np.ndim(y) == 2 and min(np.shape(y)) > 1 and np.size(x) == np.shape(y)[0]:
        held = axis.held
        if not held:
            graphics_clear_active(axis)
        axis.held = True
        try:
            return GraphicsHandles([graphics_plot(axis, x, col, *options) for col in y.T])
        finally:
            axis.held = held
    style, marker, color = "-", "", None
    if len(options) % 2:
        specification, *options = options
        match = (re.fullmatch(r"([krw])?(?:(--|-\.|:|-)?([os.x+])?|([os.x+])(--|-\.|:|-))", specification)
                 if isinstance(specification, str) else None)
        if match is None or not any(match.groups()):
            raise Unsupported("Unsupported plot LineSpec")
        color = match[1]
        marker = match[3] or match[4] or ""
        style = match[2] or match[5] or ("none" if marker else "-")
    names = options[::2]
    valid = {"LineWidth", "Color", "Tag", "MarkerFaceColor", "MarkerEdgeColor", "MarkerSize", "HandleVisibility", "DisplayName", "Visible", "Marker", "LineStyle", "HitTest", "PickableParts", "Clipping"}
    if any(not isinstance(name, str) or name not in valid for name in names) or len(set(names)) != len(names):
        raise Unsupported("Unsupported or duplicate plot option")
    settings = dict(zip(names, options[1::2], strict=True))
    if settings.get("HitTest", "off") != "off" or settings.get("PickableParts", "none") != "none":
        raise Unsupported("Staged lines support only passive hit testing")
    if settings.get("Clipping", "on") != "on":
        raise Unsupported("Staged lines require rectangular axes clipping")
    width = settings.get("LineWidth", .5)
    tag = settings.get("Tag", "")
    display_name = settings.get("DisplayName", "")
    if not isinstance(tag, str) or not isinstance(display_name, str):
        raise NumericalError("Expected scalar line tag and display name text")
    color = graphics_rgb(settings.get("Color", color))
    marker_size = settings.get("MarkerSize", 6)
    width, marker_size = graphics_line_sizes(width, marker_size)
    face_value = settings.get("MarkerFaceColor")
    face = None if isinstance(face_value, str) and face_value == "none" else graphics_rgb(face_value)
    edge = graphics_rgb(settings.get("MarkerEdgeColor"))
    visibility = settings.get("HandleVisibility", "on")
    if not isinstance(visibility, str) or visibility not in ("on", "off"):
        raise Unsupported("Plot HandleVisibility requires on or off")
    visible = settings.get("Visible", "on")
    marker = settings.get("Marker", marker or "none")
    style = settings.get("LineStyle", style)
    if visible not in ("on", "off") or marker not in ("none", "o", "s", ".", "x", "+") or style not in ("-", "--", "-.", ":", "none"):
        raise Unsupported("Unlinked plot visibility, marker or line style")
    x_values, y_values = graphics_line_vectors(x, y)
    color_slot = None
    if color is None:
        if axis.held:
            color_slot = axis.color_order_index - 1 if axis.color_order is not None else len(axis.paint_order)
        else:
            color_slot = 0
        if axis.color_order is not None:
            color = graphics_series_color(axis)
    if not axis.held:
        graphics_clear_active(axis)
    axis.line_width = width
    appearance = LineAppearance(style, "" if marker == "none" else marker, marker_size, face, edge)
    line = GraphicsLine(x_values, y_values, color, width, str(tag), axis,
                        appearance, visibility == "on", display_name, visible == "on", y_side=axis.active_y_side,
                        color_order_slot=color_slot)
    axis.vectors.append(line)
    axis.paint_order.append(line)
    if advance_color:
        advance_graphics_color(axis)
    return line


def advance_graphics_color(axis):
    if axis.color_order is not None:
        axis.color_order_index = axis.color_order_index % len(axis.color_order) + 1


def graphics_line(axis, x, y, *options, primitive=True):
    if isinstance(x, str) and x in ("XData", "YData"):
        pairs = (x, y, *options)
        names = pairs[::2]
        if (len(pairs) % 2 or any(not isinstance(name, str) for name in names)
                or len(set(names)) != len(names) or not {"XData", "YData"}.issubset(names)):
            raise Unsupported("Line data properties require both XData and YData")
        data = dict(zip(names, pairs[1::2], strict=True))
        x, y = data.pop("XData"), data.pop("YData")
        options = tuple(item for pair in data.items() for item in pair)
    axis = graphics_axis(axis)
    held, width = axis.held, axis.line_width
    axis.held = True
    try:
        line = graphics_plot(axis, x, y, *options, advance_color=False)
        line.primitive_line = primitive
        return line
    finally:
        axis.held, axis.line_width = held, width


SCATTER_OPTIONS = ("MarkerFaceAlpha", "MarkerEdgeColor", "MarkerEdgeAlpha",
                   "LineWidth", "HitTest", "DisplayName")


def graphics_scatter(axis, x, y, *options):
    axis = graphics_axis(axis)
    positional = list(options)
    area = positional.pop(0) if positional and not isinstance(positional[0], str) else 36
    color = positional.pop(0) if positional and not isinstance(positional[0], str) else None
    filled = bool(positional and isinstance(positional[0], str) and positional[0] == "filled")
    if filled:
        positional.pop(0)
    if np.asarray(area).size == 0:
        area = 36
    if not isinstance(area, Real) or not np.isfinite(area) or area <= 0:
        raise Unsupported("scatter links circles with one positive marker area")
    settings = named_arguments(positional, {}, SCATTER_OPTIONS)
    face_alpha, edge_alpha = (1 if settings[name] is MISSING else settings[name]
                             for name in ("MarkerFaceAlpha", "MarkerEdgeAlpha"))
    if any(not isinstance(alpha, Real) or not 0 <= alpha <= 1 for alpha in (face_alpha, edge_alpha)):
        raise NumericalError("Scatter marker alpha must be between zero and one")
    if color is None or np.asarray(color).size == 0:
        color = graphics_series_color(axis)
    if np.size(color) == np.size(x) and np.size(color) > 1 and np.shape(color) != (3,):
        if not axis.held:
            graphics_clear_active(axis)
        old_held = axis.held
        axis.held = True
        handles = GraphicsHandles()
        try:
            for px, py, c in zip(np.ravel(x), np.ravel(y), np.ravel(color), strict=True):
                if np.isfinite(c):
                    item = graphics_scatter(axis, px, py, area, np.zeros(3), *(["filled"] if filled else []), *positional)
                    item.color_value = c
                    handles.append(item)
        finally:
            axis.held = old_held
        return handles
    face = graphics_rgb(color)
    edge_option = settings["MarkerEdgeColor"]
    if edge_option is MISSING:
        edge = (*face, 0 if filled else edge_alpha)
    elif isinstance(edge_option, str) and edge_option == "none":
        edge = (*face, 0)
    else:
        edge = (*graphics_rgb(edge_option), edge_alpha)
    width = .5 if settings["LineWidth"] is MISSING else settings["LineWidth"]
    hit_test = "off" if settings["HitTest"] is MISSING else settings["HitTest"]
    label = "" if settings["DisplayName"] is MISSING else settings["DisplayName"]
    axes_width = axis.line_width
    line = graphics_plot(axis, x, y, "o", "Color", face, "MarkerSize", np.sqrt(area),
                         "LineWidth", width, "HitTest", hit_test, "DisplayName", label)
    axis.line_width = axes_width
    line.kind = "scatter"
    line.appearance = replace(line.appearance, marker_face=(*face, face_alpha) if filled else None,
                              marker_edge=edge)
    return line


@dataclass(eq=False)
class GraphicsBoxChart(GraphicsHandle):
    owner: GraphicsAxis
    x: tuple
    y: tuple
    parts: tuple
    display_name: str
    handle_visible: bool = True

    def __getitem__(self, key):
        if key in ("XData", "YData"):
            return np.asarray(self.x if key == "XData" else self.y)
        if key == "DisplayName":
            return Text(self.display_name)
        raise Unsupported(f"Unlinked boxchart property {key}")


BOXCHART_OPTIONS = ("BoxWidth", "BoxFaceColor", "BoxFaceAlpha", "BoxEdgeColor",
                    "BoxMedianLineColor", "WhiskerLineColor", "MarkerStyle",
                    "MarkerColor", "LineWidth", "HitTest", "DisplayName")


def graphics_boxchart(axis, x, y, *options):
    axis = graphics_axis(axis)
    if axis.right_y is not None:
        raise Unsupported("Box charts require a single Y ruler")
    groups, samples = map(np.asarray, graphics_line_vectors(x, y))
    if np.isinf(samples).any() or not np.isfinite(groups).all():
        raise Unsupported("boxchart requires finite groups and finite or NaN samples")
    unique_groups = np.unique(groups)
    color = graphics_series_color(axis)
    width = np.min(np.diff(unique_groups)) / 2 if unique_groups.size > 1 else .5
    supplied = {name: value for name, value in named_arguments(options, {}, BOXCHART_OPTIONS).items()
                if value is not MISSING}
    face = supplied.get("BoxFaceColor", color)
    edge = supplied.get("BoxEdgeColor", face)
    whisker = (33 / 255,) * 3
    defaults = (width, face, .2, edge, edge, whisker, "o", color, 1., "off", "")
    settings = dict(zip(BOXCHART_OPTIONS, defaults, strict=True)) | supplied
    width = settings["BoxWidth"]
    if not isinstance(width, Real) or not isfinite(width) or width <= 0:
        raise NumericalError("BoxWidth must be positive and finite")
    if settings["MarkerStyle"] not in ("o", "none") or settings["HitTest"] != "off":
        raise Unsupported("boxchart links passive circles or hidden outlier markers")
    alpha = settings["BoxFaceAlpha"]
    if not isinstance(alpha, Real) or not 0 <= alpha <= 1 or not isinstance(settings["DisplayName"], str):
        raise NumericalError("Box chart requires a valid BoxFaceAlpha and text DisplayName")
    graphics_line_sizes(settings["LineWidth"], 1)
    for name in ("BoxFaceColor", "BoxEdgeColor", "BoxMedianLineColor", "WhiskerLineColor", "MarkerColor"):
        settings[name] = graphics_rgb(settings[name])

    def stroke(x_data, y_data, color, style="-"):
        graphics_plot(axis, x_data, y_data, "Color", settings[color],
                      "LineWidth", settings["LineWidth"], "HandleVisibility", "off",
                      "LineStyle", style, "Marker", "o" if style == "none" else "none", advance_color=False)

    held, axis_width = axis.held, axis.line_width
    if not held:
        graphics_clear(axis)
    first_part = len(axis.paint_order)
    axis.held = True
    try:
        for group in unique_groups:
            values = samples[(groups == group) & ~np.isnan(samples)]
            if not values.size:
                continue
            lower, median, upper = np.quantile(values, [.25, .5, .75], method="hazen")
            fence = 1.5 * (upper - lower)
            inside = (values >= lower - fence) & (values <= upper + fence)
            low, high = values[inside].min(), values[inside].max()
            left, right = group - width / 2, group + width / 2
            cap = width / 4
            rectangle_x = [left, right, right, left, left]
            rectangle_y = [lower, lower, upper, upper, lower]
            graphics_patch(axis, rectangle_x, rectangle_y, settings["BoxFaceColor"],
                           "FaceAlpha", settings["BoxFaceAlpha"], "EdgeColor", "none", "HandleVisibility", "off")
            stroke(rectangle_x, rectangle_y, "BoxEdgeColor")
            stroke([left, right], [median, median], "BoxMedianLineColor")
            stroke([group, group, nan, group, group, nan, group-cap, group+cap, nan, group-cap, group+cap],
                   [low, lower, nan, upper, high, nan, low, low, nan, high, high], "WhiskerLineColor")
            if settings["MarkerStyle"] == "o" and not inside.all():
                stroke(np.full(np.count_nonzero(~inside), group), values[~inside], "MarkerColor", "none")
    finally:
        axis.held, axis.line_width = held, axis_width
    chart = GraphicsBoxChart(axis, tuple(groups), tuple(samples),
                             tuple(axis.paint_order[first_part:]), settings["DisplayName"])
    axis.paint_order[first_part:] = [chart]
    advance_graphics_color(axis)
    return chart


def graphics_errorbar(axis, x, y, lower, *options):
    coordinates = graphics_line_vectors(x, y)
    deltas = [lower]
    while options and not isinstance(options[0], str) and len(deltas) < 4:
        delta, *options = options
        deltas.append(delta)
    if len(deltas) == 1:
        deltas.append(lower)
    if len(deltas) not in (2, 4) or len(options) % 2:
        raise Unsupported("Expected one, two or four error delta vectors followed by name/value options")
    for name, value in zip(options[::2], options[1::2], strict=True):
        if name == "CapSize":
            cap_size = value
            break
    else:
        cap_size = 6
    if not isinstance(cap_size, Real) or not np.isfinite(cap_size) or cap_size < 0:
        raise NumericalError("CapSize must be finite and nonnegative")
    pairs = [(name, value) for name, value in zip(options[::2], options[1::2], strict=True) if name != "CapSize"]
    if len(pairs) < len(options) // 2 - 1:
        raise Unsupported("Duplicate CapSize option")
    arms = []
    for index, delta in enumerate(deltas):
        dimension = 1 if index < 2 else 0
        direction = -1 if index % 2 == 0 else 1
        array = np.asarray(delta)
        if not array.size:
            continue
        values, _ = graphics_line_vectors(array, coordinates[dimension])
        for offset, x_value, y_value in zip(values, *coordinates, strict=True):
            if not all(np.isfinite((offset, x_value, y_value))):
                continue
            if offset < 0:
                raise NumericalError("Error deltas must be nonnegative")
            if offset == 0:
                continue
            end = (x_value, y_value + direction * offset) if dimension else (x_value + direction * offset, y_value)
            arms.append(((x_value, y_value), end))
    line = graphics_plot(axis, x, y, *chain.from_iterable(pairs))
    line.error_arms = tuple(arms)
    line.error_deltas = tuple(tuple(np.asarray(delta).ravel(order="F")) for delta in deltas)
    line.cap_size = float(cap_size)
    return line


def graphics_line_sizes(width, marker_size):
    if any(not isinstance(value, Real) or not np.isfinite(value) or value <= 0
           for value in (width, marker_size)):
        raise NumericalError("LineWidth and MarkerSize must be finite positive numbers")
    return float(width), float(marker_size)


def graphics_line_vectors(x, y):
    values = [np.asarray(item) for item in (x, y)]
    if any(item.dtype.kind not in "iuf" or item.ndim > 2
           or (item.ndim == 2 and item.size and 1 not in item.shape) for item in values):
        raise NumericalError("Plot requires real vectors")
    if values[0].size != values[1].size:
        raise NumericalError("Plot vectors must have the same length")
    return tuple(item.flatten(order="F").tolist() for item in values)


def graphics_set(handle, *pairs):
    if isinstance(handle, GraphicsAxis):
        for key, value in zip(pairs[::2], pairs[1::2], strict=True):
            handle[key] = value
        return
    if isinstance(handle, GraphicsLabel):
        if len(pairs) != 2 or not isinstance(pairs[0], str):
            raise Unsupported("set on a staged text label requires one property and value")
        if not is_graphics(handle):
            raise NumericalError("set requires a live graphics label")
        name, value = pairs
        key = next((prop for prop in handle.properties if prop.casefold() == name.casefold()), name)
        handle[key] = value
        return
    graphics_set_lines(handle, *pairs)


def graphics_set_lines(handles, *pairs):
    if isinstance(handles, GraphicsLine):
        handles = (handles,)
    elif not isinstance(handles, GraphicsHandles):
        raise Unsupported("set requires staged line handles")
    names = pairs[::2]
    allowed = {"xdata", "ydata", "linewidth", "marker", "markersize", "color"}
    if len(pairs) % 2 or any(not isinstance(name, str) or name.lower() not in allowed for name in names):
        raise Unsupported("Unlinked line property for set")
    options = dict(zip((name.lower() for name in names), pairs[1::2], strict=True))
    if not all(isinstance(line, GraphicsLine) and is_graphics(line) for line in handles):
        raise NumericalError("set requires valid line handles")
    updates = []
    update_data = "xdata" in options or "ydata" in options
    for line in handles:
        width, marker_size = graphics_line_sizes(options.get("linewidth", line.width),
                                                 options.get("markersize", line.appearance.marker_size))
        marker = options.get("marker", line.appearance.marker or "none")
        if not isinstance(marker, str) or marker not in {"none", "o", "s", ".", "x", "+"}:
            raise Unsupported("Unlinked line marker")
        x, y = line.x, line.y
        if update_data:
            if line.cap_size is not None:
                raise Unsupported("Updating errorbar data requires its delta vectors")
            x, y = graphics_line_vectors(options.get("xdata", x), options.get("ydata", y))
        color = graphics_rgb(options["color"]) if "color" in options else line.color
        appearance = replace(line.appearance, marker="" if marker == "none" else marker, marker_size=marker_size)
        updates.append((line, x, y, width, color, appearance))
    for line, x, y, width, color, appearance in updates:
        line.x, line.y, line.width, line.color, line.appearance = x, y, width, color, appearance
        if "color" in options:
            line.color_order_slot = None


def graphics_objects(rows=0, columns=None):
    if columns is None:
        columns = rows
    if any(not isinstance(value, Real) or not np.isfinite(value) or int(value) != value or value < 0
           for value in (rows, columns)):
        raise NumericalError("Graphics array dimensions must be nonnegative integers.")
    if rows == columns == 0:
        return GraphicsHandles(empty_square=True)
    if rows != 1 and columns != 1:
        raise Unsupported("gobjects currently links row and column graphics vectors")
    return GraphicsHandles((GraphicsPlaceholder() for _ in range(int(rows * columns))),
                           column=columns == 1 and rows != 1)


def graphics_type(handle):
    if isinstance(handle, StagedFigure):
        return "figure"
    if isinstance(handle, GraphicsLine):
        return handle.kind if handle.cap_size is None else "errorbar"
    if isinstance(handle, GraphicsPatch):
        return "patch"
    if isinstance(handle, GraphicsSurface):
        return "surface"
    if isinstance(handle, GraphicsLegend):
        return "legend"
    if isinstance(handle, GraphicsColorbar):
        return "colorbar"
    if isinstance(handle, GraphicsArea):
        return "area"
    if isinstance(handle, GraphicsBar):
        return "bar"
    if isinstance(handle, GraphicsBoxChart):
        return "boxchart"
    if isinstance(handle, GraphicsPanel):
        return "uipanel"
    if isinstance(handle, GraphicsImage):
        return "image"
    if isinstance(handle, AxesGuide):
        return "constantline"
    if isinstance(handle, (AxesAnnotation, GraphicsLabel)):
        return "text"
    return "axes" if isinstance(handle, GraphicsAxis) else ""


def is_graphics(handles, kind=None):
    if isinstance(handles, GraphicsHandles):
        return np.asarray([is_graphics(handle, kind) for handle in handles], dtype=bool).reshape(handles.shape)
    if kind is not None and (not isinstance(kind, str) or graphics_type(handles) != kind.lower()):
        return False
    if isinstance(handles, GraphicsColorbar):
        return handles.owner.colorbar is handles and is_graphics(handles.owner)
    if isinstance(handles, GraphicsLegend):
        return handles.owner.legend_handle is handles and is_graphics(handles.owner)
    if isinstance(handles, GraphicsLabel):
        return is_graphics(handles.owner)
    if isinstance(handles, NumericRuler):
        return is_graphics(handles.axis)
    if isinstance(handles, AxesLimitListener):
        return handles in handles.owner.y_limit_listeners
    if isinstance(handles, GraphicsLine):
        return handles.owner is not None and handles in handles.owner.vectors
    if isinstance(handles, (GraphicsPatch, GraphicsBar, GraphicsArea, GraphicsBoxChart, GraphicsSurface)):
        return handles in handles.owner.paint_order
    if isinstance(handles, AxesGuide):
        return handles in handles.owner.guides and is_graphics(handles.owner)
    if isinstance(handles, GraphicsImage):
        return handles.owner.raster_handle is handles
    if isinstance(handles, AxesAnnotation):
        return handles.owner is not None and handles in handles.owner.annotations
    if isinstance(handles, StagedFigure):
        return not handles.closed
    if isinstance(handles, GraphicsAxis):
        return not isinstance(handles.figure, StagedFigure) or not handles.figure.closed
    return isinstance(handles, GraphicsPanel)


def valid_handle(handles):
    if isinstance(handles, RuntimeHandle):
        return handles.is_valid()
    if isinstance(handles, GraphicsHandles):
        return np.asarray([valid_handle(handle) for handle in handles], dtype=bool).reshape(handles.shape)
    if not isinstance(handles, GraphicsHandle):
        raise Unsupported("isvalid requires a staged graphics or timer handle")
    return isinstance(handles, GraphicsPlaceholder) or is_graphics(handles)


def graphics_appdata(handle, key):
    if not isinstance(handle, GraphicsHandle) or not is_graphics(handle):
        raise NumericalError("App data requires a valid staged graphics handle")
    if not isinstance(key, str) or not key:
        raise NumericalError("App data requires a nonempty scalar text key")
    return vars(handle).setdefault("appdata", {})


def has_graphics_appdata(handle, key):
    return key in graphics_appdata(handle, key)


def get_graphics_appdata(handle, key):
    return clone(graphics_appdata(handle, key).get(key, np.array([])))


def set_graphics_appdata(handle, key, value):
    graphics_appdata(handle, key)[key] = clone(value)


def remove_graphics_appdata(handle, key):
    state = graphics_appdata(handle, key)
    if key not in state:
        raise NumericalError("No application data exists for the requested key")
    del state[key]


def add_graphics_listener(axis, property_name, event, callback=None):
    if property_name == "MarkedClean" and callback is None and isinstance(event, AnonymousFunction):
        graphics_axis(axis).resize_callback = event
        return event
    axis = graphics_axis(axis)
    if (property_name != "YLim" or event != "PostSet"
            or not isinstance(callback, AnonymousFunction) or callback.arity != 2):
        raise Unsupported("addlistener links YLim PostSet and a two-input anonymous callback")
    listener = AxesLimitListener(axis, callback)
    axis.y_limit_listeners.append(listener)
    return listener


def graphics_ancestor(axis, kind):
    axis = graphics_axis(axis)
    if kind == "uipanel":
        parent = axis.panel
    elif kind == "figure":
        parent = axis.figure
    else:
        raise Unsupported("Only plot panel and staged figure ancestors are linked")
    return parent if parent is not None else np.array([])


def graphics_pixel_position(handle, recursive=False):
    if not isinstance(recursive, (bool, np.bool_)):
        raise Unsupported("getpixelposition requires a logical recursion flag")
    if isinstance(handle, StagedFigure) and is_graphics(handle):
        return handle["Position"]
    axis = graphics_axis(handle)
    if axis.geometry is not None:
        return axis.geometry(axis, False, "window" if recursive else "parent")
    return axis["Position"]


def disable_default_interactivity(axis):
    graphics_axis(axis).default_interactivity = False


def listfonts():
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    if not isinstance(QGuiApplication.instance(), QGuiApplication):
        raise NumericalError("Font discovery requires an active Qt application.")
    names = sorted(set(QFontDatabase.families()), key=lambda name: (name.casefold(), name))
    return Cell(names, shape=(len(names), 1))


def graphics_root_property(name):
    from PySide6.QtGui import QGuiApplication

    application = QGuiApplication.instance()
    if not isinstance(application, QGuiApplication):
        raise NumericalError("Graphics root properties require an active Qt application.")
    if name == "defaultfigurevisible":
        return "off" if application.platformName() in ("offscreen", "minimal") else "on"
    if name == "screenpixelsperinch":
        screen = application.primaryScreen()
        if screen is None:
            raise NumericalError("No primary screen is available for graphics DPI.")
        return screen.logicalDotsPerInch()
    raise Unsupported(f"Unlinked graphics root property {name}")


def graphics_children(axis):
    axis = graphics_axis(axis)
    children = tuple(reversed(axis.paint_order))
    if axis.raster_handle is not None:
        children += (axis.raster_handle,)
    return GraphicsChildren(axis, children)


def graphics_find_all(root, *options):
    return graphics_find(root, *options, include_hidden=True)


def graphics_find(root, *options, include_hidden=False):
    operation = "findall" if include_hidden else "findobj"
    if isinstance(root, StagedFigure):
        if len(options) != 2 or any(not isinstance(value, str) for value in options) or options[0].lower() != "type":
            raise Unsupported(f"{operation} on a staged figure requires a Type query")
        kind = options[1].lower()
        if kind == "axes":
            return GraphicsHandles(reversed(root.axes))
        if kind in ("legend", "colorbar"):
            property_name = "legend_handle" if kind == "legend" else "colorbar"
            return GraphicsHandles(handle for axis in reversed(root.axes)
                                   if (handle := getattr(axis, property_name)) is not None)
        raise Unsupported(f"Unlinked staged figure graphics type {kind!r}")
    direct = (len(options) >= 2 and isinstance(options[0], str) and options[0] == "-depth"
              and isinstance(options[1], Real) and options[1] == 0)
    if direct:
        options = options[2:]
    predicates = [[]]
    index = 0
    while index < len(options):
        key = options[index]
        if isinstance(key, str) and key == "-or" and predicates[-1]:
            predicates.append([])
            index += 1
            continue
        if (index + 1 >= len(options) or not isinstance(key, str) or key.lower() not in ("tag", "type", "handlevisibility", "-property")
                or not isinstance(options[index + 1], str)):
            raise Unsupported(f"{operation} requires supported graphics property clauses")
        expected = options[index + 1]
        if key.lower() == "type" and expected.lower() not in ("line", "patch", "area", "bar", "scatter", "boxchart", "errorbar", "image", "text", "surface", "constantline", "rectangle"):
            raise Unsupported(f"Unlinked {operation} graphics type {expected!r}")
        if key.lower() == "handlevisibility" and expected not in ("on", "off"):
            raise Unsupported(f"{operation} HandleVisibility requires on or off")
        predicates[-1].append((key.lower(), expected))
        index += 2
    if not predicates[-1]:
        raise Unsupported(f"{operation} requires at least one complete query")
    property_query = any(key == "-property" for group in predicates for key, _ in group)
    if isinstance(root, GraphicsAxis):
        children = () if direct else graphics_children(root).items
        candidates = (root, *children) if property_query else children
    elif isinstance(root, GraphicsHandles):
        candidates = root
    else:
        raise Unsupported(f"{operation} requires an axes or a vector of graphics handles")

    def matches(item, key, expected):
        if key == "-property":
            return graphics_has_property(item, expected)
        if key == "type":
            return expected.lower() == graphics_type(item)
        if key == "handlevisibility":
            return ("on" if getattr(item, "handle_visible", True) else "off") == expected
        return getattr(item, "tag", None) == expected

    matches_query = (item for item in candidates
                     if isinstance(item, (GraphicsAxis, GraphicsImage, GraphicsLine, GraphicsPatch, GraphicsArea,
                                          GraphicsBar, GraphicsBoxChart, AxesAnnotation, AxesGuide, GraphicsSurface))
                     and (property_query or not isinstance(item, GraphicsAxis))
                     and (include_hidden or getattr(item, "handle_visible", True))
                     and any(all(matches(item, *clause) for clause in group) for group in predicates))
    return GraphicsHandles(matches_query, column=property_query)


def delete(value):
    if isinstance(value, RuntimeHandle):
        value.delete()
        return
    if isinstance(value, str):
        if any(character in value for character in "*?"):
            raise Unsupported("delete links one literal file path")
        try:
            Path(value).unlink()
        except OSError as error:
            raise NumericalError("Unable to delete the requested file.") from error
        return
    graphics_delete(value)


def graphics_delete(handles):
    if isinstance(handles, GraphicsColorbar) and is_graphics(handles):
        handles.owner.colorbar = None
        return
    if isinstance(handles, GraphicsLegend) and is_graphics(handles):
        clear_graphics_legend(handles.owner)
        return
    if isinstance(handles, StagedFigure):
        close_figure(handles)
        return
    if isinstance(handles, AxesLimitListener):
        if handles in handles.owner.y_limit_listeners:
            handles.owner.y_limit_listeners.remove(handles)
        return
    if isinstance(handles, GraphicsChildren):
        graphics_clear(handles.axis)
        return
    if isinstance(handles, (GraphicsLine, GraphicsPatch, GraphicsImage, GraphicsArea, GraphicsBoxChart, AxesAnnotation, AxesGuide, GraphicsSurface)):
        handles = GraphicsHandles([handles])
    if not isinstance(handles, GraphicsHandles) or not all(is_graphics(line) for line in handles):
        raise Unsupported("delete requires valid staged graphics handles")
    for item in dict.fromkeys(handles):
        axis = item.owner
        if isinstance(item, GraphicsImage):
            axis.raster_handle = axis.raster = axis.indexed_raster = axis.raster_domain = None
        else:
            axis.paint_order.remove(item)
            if isinstance(item, GraphicsLine):
                axis.vectors.remove(item)
            elif isinstance(item, GraphicsBoxChart):
                axis.vectors[:] = [line for line in axis.vectors if line not in item.parts]
            elif isinstance(item, AxesAnnotation):
                axis.annotations.remove(item)
            elif isinstance(item, AxesGuide):
                axis.guides.remove(item)


def linear_axis_exponent(bounds):
    extent = max(abs(value) for value in bounds)
    if not isfinite(extent) or extent == 0:
        return 0
    order = floor(log10(extent))
    if order <= -3:
        return max(-308, order)
    return order - 1 if order >= 5 else 0


def linear_ruler_step(lower, upper, intervals):
    ideal = (upper - lower) / intervals
    if not isfinite(ideal) or ideal <= 0:
        return 0.
    decade = 10. ** floor(log10(ideal))
    return next((decade * factor for factor in (1, 2, 5, 10) if decade * factor >= ideal), decade * 10)


def tick_aligned_bounds(lower, upper):
    intervals = 10
    if lower == upper:
        padding = max(1., abs(lower) * np.finfo(float).eps)
        lower, upper = lower - padding, upper + padding
        intervals = 8
    step = linear_ruler_step(lower, upper, intervals)
    if step == 0:
        return lower, upper
    count = (upper - lower) / step
    if (abs(count - intervals) < 1e-12
            and abs(lower / step - round(lower / step)) > 1e-12):
        step = linear_ruler_step(lower, upper, intervals - 1)
    return floor(lower / step + 1e-12) * step, ceil(upper / step - 1e-12) * step


def bar_plot_bounds(bars, dimension):
    axis_limits = []
    values = [0.]
    for bar in bars:
        if not bar.x:
            continue
        if (dimension == 0) != bar.horizontal:
            padding = .8 * bar.spacing + bar.width / 2
            axis_limits.extend((0., min(bar.x) - padding, max(bar.x) + padding))
        else:
            values.extend(value for value in bar.y if isfinite(value))
    if len(values) > 1:
        axis_limits.extend(tick_aligned_bounds(min(values), max(values)))
    return (min(axis_limits), max(axis_limits)) if axis_limits else None


def padded_plot_bounds(values):
    low, high = min(values), max(values)
    padding = (high - low) * .05 if low != high else max(abs(low) * .05, .5)
    return low - padding, high + padding


def graphics_select_y(axis, side):
    axis = graphics_axis(axis)
    if not isinstance(side, str) or side not in ("left", "right"):
        raise Unsupported("yyaxis requires left or right")
    if axis.right_y is None:
        if axis.raster_handle is not None or any(not isinstance(item, GraphicsLine) for item in axis.paint_order):
            raise Unsupported("Dual Y rulers link ordinary line axes")
        # Creating native paired rulers selects the two UI axes colors independently
        # of ColorOrder. Later explicit Color assignments still belong to each ruler.
        axis.y_color = (17 / 255, 113 / 255, 190 / 255)
        axis.right_y = SecondaryY(y_color=(221 / 255, 84 / 255, 0.))
    axis.active_y_side = side


def guide_values(guides, dimension, logarithmic=False, side="left"):
    return [guide.value for guide in guides
            if guide.dimension == dimension and (dimension == "x" or guide.y_side == side)
            and np.isfinite(guide.value)
            and (not logarithmic or guide.value > 0)]


def graphics_get_limits(axis, name, side=None):
    axis = graphics_axis(axis)
    state = axis if name == "x_bounds" else axis.y_state(side)
    lines = axis.vectors
    if name == "y_bounds" and axis.right_y is not None:
        selected = axis.active_y_side if side is None else side
        lines = [line for line in lines if line.y_side == selected]
    limits = getattr(state, name)
    if limits is None:
        dimension = 0 if name == "x_bounds" else 1
        if axis.tight:
            limits = graphics_tight_bounds(lines)[dimension]
        else:
            points = [point for line in lines for point in zip(line.x, line.y, strict=True)
                      if all(np.isfinite(coordinate) for coordinate in point)]
            values = [point[dimension] for point in points]
            scale = axis.x_scale if dimension == 0 else state.y_scale
            values.extend(guide_values(axis.guides, "xy"[dimension], scale == "log",
                                       "left" if state is axis else "right"))
            if values:
                limits = tick_aligned_bounds(min(values), max(values)) if scale == "linear" else padded_plot_bounds(values)
            bars = [item for item in axis.paint_order if isinstance(item, GraphicsBar)]
            if bars and (bounds := bar_plot_bounds(bars, dimension)) is not None:
                limits = bounds if limits is None else (min(limits[0], bounds[0]), max(limits[1], bounds[1]))
    return np.asarray(limits if limits is not None else (0., 1.))


def graphics_tick_labels(axis, dimension, side=None):
    state = axis if dimension == "x" else axis.y_state(side)
    ticks = getattr(state, f"{dimension}_ticks")
    labels = getattr(state, f"{dimension}_tick_labels")
    if getattr(state, f"{dimension}_tick_label_mode") == "auto":
        logarithmic = getattr(state, f"{dimension}_scale") == "log"
        if not logarithmic and not ticks and not getattr(state, f"{dimension}_ticks_manual"):
            ticks = tuple(np.linspace(*graphics_get_limits(axis, f"{dimension}_bounds", side), 5))
        labels = tuple(format(tick, "g") for tick in ticks)
    return ticks, labels


def graphics_link_axes(axes, mode="xy"):
    if (not isinstance(axes, GraphicsHandles) or len(axes) < 2
            or any(not isinstance(axis, GraphicsAxis) or not is_graphics(axis) for axis in axes)
            or len({id(axis) for axis in axes}) != len(axes)
            or not isinstance(mode, str) or mode not in ("x", "y", "xy", "off")):
        raise Unsupported("linkaxes requires distinct live axes and x, y, xy or off mode")
    dimensions = () if mode == "off" else tuple(mode)
    if any(("x" in dimensions and axis.x_scale != "linear")
           or ("y" in dimensions and (axis.y_scale != "linear" or axis.right_y is not None))
           for axis in axes):
        raise Unsupported("linkaxes requires linear linked rulers and a single Y ruler")
    group = tuple(axes)
    limits = {}
    for dimension in dimensions:
        domains = [graphics_get_limits(axis, f"{dimension}_bounds") for axis in group]
        limits[dimension] = (min(domain[0] for domain in domains), max(domain[1] for domain in domains))
    for axis in group:
        for attribute in ("linked_x_axes", "linked_y_axes"):
            for peer in getattr(axis, attribute):
                setattr(peer, attribute, ())
    if dimensions:
        for axis in group:
            if axis.tight:
                axis.x_bounds, axis.y_bounds = graphics_tight_bounds(axis.vectors)
                axis.tight = False
    for dimension, bounds in limits.items():
        for axis in group:
            setattr(axis, f"linked_{dimension}_axes", group)
            setattr(axis, f"{dimension}_bounds", bounds)


def graphics_limits(axis, name, value, *, side=None):
    if isinstance(value, str) and value == "auto":
        limits = None
    else:
        array = np.asarray(value)
        if (array.shape not in ((2,), (1, 2), (2, 1)) or array.dtype.kind not in "iuf"
                or not np.isfinite(array).all() or array.flat[0] >= array.flat[1]):
            raise NumericalError("Expected finite increasing axes limits")
        limits = tuple(array.ravel().tolist())
    axis = graphics_axis(axis)
    targets = (axis.linked_y_axes if name == "y_bounds" else axis.linked_x_axes) or (axis,)
    for peer in targets:
        if peer.tight:
            peer.x_bounds, peer.y_bounds = graphics_tight_bounds(peer.vectors)
            peer.tight = False
        state = peer.y_state(side) if name == "y_bounds" else peer
        setattr(state, name, limits)
    if name == "y_bounds":
        for peer in targets:
            for listener in tuple(peer.y_limit_listeners):
                if listener in peer.y_limit_listeners:
                    invoke_anonymous(listener.callback, {"Name": Text("YLim")}, {"AffectedObject": peer})


@dataclass(eq=False)
class GraphicsLegend(GraphicsHandle):
    owner: GraphicsAxis
    visible: bool = True
    reverse: bool = False
    orientation: str = "vertical"
    columns: int | None = None
    font_size: float | None = None
    font_name: str = "Helvetica"
    item_token_size: tuple[float, float] = (30, 18)
    properties = frozenset({"String", "Visible", "Direction", "Location", "Box", "Interpreter", "AutoUpdate",
                            "Orientation", "NumColumns", "FontSize", "FontName", "ItemTokenSize"})

    def __getitem__(self, key):
        if not is_graphics(self):
            raise NumericalError("Expected a live legend")
        axis = self.owner
        values = {
            "String": np.asarray(self.owner.legend, dtype=str)[None, :],
            "Visible": Text("on" if self.visible else "off"),
            "Direction": Text("reverse" if self.reverse else "normal"),
            "Location": Text(self.owner.legend_location),
            "Orientation": Text(self.orientation),
            "NumColumns": self.columns or (max(1, len(self.owner.legend)) if self.orientation == "horizontal" else 1),
            "Box": Text("on" if self.owner.legend_box else "off"),
            "Interpreter": Text("none"),
            "AutoUpdate": Text("off"),
            "FontSize": (8.1 if axis.figure is None else 9) if self.font_size is None else self.font_size,
            "FontName": Text(self.font_name),
            "ItemTokenSize": np.array([self.item_token_size], dtype=float),
        }
        if key not in values:
            raise Unsupported(f"Unlinked legend property: {key}")
        return values[key]

    def __setitem__(self, key, value):
        if not is_graphics(self):
            raise NumericalError("Expected a live legend")
        axis = self.owner
        if key == "String":
            labels = legend_labels(value)
            if len(labels) != len(axis.legend):
                raise NumericalError("Expected one legend label per linked line")
            axis.legend = labels
        elif key == "Location" and isinstance(value, str) and value in LEGEND_LOCATIONS:
            axis.legend_location = value
        elif key == "Orientation" and value in ("vertical", "horizontal"):
            self.orientation = str(value)
        elif key == "NumColumns":
            self.columns = legend_columns(value)
        elif key == "FontSize":
            self.font_size = graphics_font_size(value)
        elif key == "FontName" and isinstance(value, str) and value.strip():
            self.font_name = str(value)
        elif key == "ItemTokenSize":
            size = np.asarray(value)
            if (size.shape not in ((2,), (1, 2), (2, 1)) or size.dtype.kind not in "iuf"
                    or not np.isfinite(size).all() or (size <= 0).any()):
                raise NumericalError("Legend ItemTokenSize requires two positive finite numbers")
            self.item_token_size = tuple(float(item) for item in size.ravel())
        elif key == "Box" and isinstance(value, str) and value in ("on", "off"):
            axis.legend_box = value == "on"
        elif key == "Visible" and isinstance(value, str) and value in ("on", "off"):
            self.visible = value == "on"
        elif key == "Direction" and isinstance(value, str) and value in ("normal", "reverse"):
            self.reverse = value == "reverse"
        elif (key == "Interpreter" and value == "none") or (key == "AutoUpdate" and value == "off"):
            return
        else:
            raise Unsupported(f"Unlinked legend property assignment: {key}")


LEGEND_LOCATIONS = (
    "best", "north", "south", "east", "west", "northeast", "northwest", "southeast", "southwest",
    "northoutside", "southoutside", "eastoutside", "westoutside",
    "northeastoutside", "northwestoutside", "southeastoutside", "southwestoutside",
)


def legend_columns(value):
    if not isinstance(value, Real) or not isfinite(value) or value < 1 or int(value) != value:
        raise NumericalError("Legend NumColumns requires a positive integer")
    return int(value)


def legend_labels(labels):
    if isinstance(labels, str):
        return (labels,)
    if isinstance(labels, Cell):
        labels = cell_spread(labels)
    elif isinstance(labels, np.ndarray) and labels.dtype.kind == "U" and (labels.ndim == 1 or 1 in labels.shape):
        labels = labels.ravel(order="F").tolist()
    if not isinstance(labels, (tuple, list)) or not all(isinstance(label, str) for label in labels):
        raise Unsupported("Legend labels must be a text vector")
    return tuple(labels)


def clear_graphics_legend(axis):
    axis.legend = ()
    axis.legend_handles = None
    axis.legend_handle = None


def graphics_legend(axis, labels=None, *options):
    axis = graphics_axis(axis)
    if isinstance(labels, str) and labels == "off" and not options:
        clear_graphics_legend(axis)
        return np.array([])
    showing = isinstance(labels, str) and labels == "show"
    current = axis.legend_handle if labels is None or showing else None
    settings = {"Interpreter": "none", "Location": "best", "Box": "on", "AutoUpdate": "off",
                "Orientation": "vertical", "NumColumns": None, "FontSize": None}
    handles = None
    if current is not None:
        settings.update(Location=axis.legend_location, Box="on" if axis.legend_box else "off",
                        Orientation=current.orientation, NumColumns=current.columns, FontSize=current.font_size)
        labels, handles = axis.legend, axis.legend_handles
        automatic = False
    else:
        automatic = showing or labels is None or isinstance(labels, str) and labels in settings and bool(options)
        if automatic:
            if labels is not None and not showing:
                options = (labels, *options)
            labels = GraphicsHandles(line for line in axis.vectors if line.handle_visible and line.kind != "rectangle")
    legend_types = (GraphicsLine, GraphicsPatch, AxesGuide)
    if isinstance(labels, legend_types):
        labels = GraphicsHandles([labels])
    if isinstance(labels, GraphicsHandles):
        handles = tuple(labels)
        if (not handles and not automatic) or not all(
            isinstance(item, legend_types) and item.owner is axis and is_graphics(item) for item in handles
        ):
            raise NumericalError("Expected live lines, patches or guides from the legend axes")
        labels = tuple(item.display_name or f"data{index}" for index, item in enumerate(handles, 1))
        if options and (isinstance(options[0], (Cell, np.ndarray))
                        or len(handles) == 1 and len(options) % 2 and isinstance(options[0], str)):
            labels, *options = options
    labels = legend_labels(labels)
    if len(labels) != len(handles if handles is not None else axis.vectors):
        raise NumericalError("Expected one legend label per staged line")

    names = options[::2]
    if len(options) % 2 or any(not isinstance(name, str) or name not in settings for name in names) or len(set(names)) != len(names):
        raise Unsupported("Unsupported or duplicate legend option")
    settings.update(zip(names, options[1::2], strict=True))
    if (settings["Interpreter"] != "none" or settings["Location"] not in LEGEND_LOCATIONS
            or settings["Box"] not in ("on", "off") or settings["AutoUpdate"] != "off"):
        raise Unsupported("Legend requires plain text, a linked placement, Box on or off, and AutoUpdate off")
    orientation = settings["Orientation"]
    if orientation not in ("horizontal", "vertical"):
        raise Unsupported("Legend Orientation must be horizontal or vertical")
    columns = legend_columns(settings["NumColumns"]) if settings["NumColumns"] is not None else None
    font_size = graphics_font_size(settings["FontSize"]) if settings["FontSize"] is not None else None
    axis.legend = tuple(labels)
    axis.legend_handles = handles
    axis.legend_location = settings["Location"]
    axis.legend_box = settings["Box"] == "on"
    if axis.legend_handle is None:
        axis.legend_handle = GraphicsLegend(axis)
    axis.legend_handle.orientation = orientation
    axis.legend_handle.columns = columns
    axis.legend_handle.font_size = font_size
    if showing:
        axis.legend_handle.visible = True
    return axis.legend_handle


def graphics_font_size(size):
    if not isinstance(size, Real) or not isfinite(size) or size <= 0:
        raise NumericalError("FontSize must be positive and finite")
    return float(size)


def graphics_text_lines(value):
    if (isinstance(value, np.ndarray) and value.dtype.kind == "U"
            and (value.ndim == 1 or value.ndim == 2 and 1 in value.shape)):
        return "\n".join(value.flat)
    if isinstance(value, Cell) and 1 in value.shape:
        parts = cell_spread(value)
        if all(isinstance(part, str) for part in parts):
            return "\n".join(parts)
    return value


def graphics_text(axis, name, text, *options):
    if name in ("title", "x_label", "y_label"):
        text = graphics_text_lines(text)
    if not isinstance(text, str):
        raise NumericalError("Axes labels must be scalar text")
    properties = ("Interpreter", "FontSize", "FontName", "FontWeight")
    if name == "title":
        properties += ("HorizontalAlignment",)
    settings = named_arguments(options, {}, properties)
    axis = graphics_axis(axis)
    side = axis.active_y_side if name == "y_label" else "left"
    label = axis.labels.setdefault((name, side), GraphicsLabel(axis, name, side))
    for key, value in settings.items():
        if value is not MISSING:
            label[key] = value
    label["String"] = text


def graphics_mode(axis, name, mode):
    if isinstance(mode, (Real, np.bool_)):
        enabled = bool(mode)
    elif isinstance(mode, str) and mode in ("on", "off"):
        enabled = mode == "on"
    else:
        raise Unsupported("Graphics mode requires on/off text or a real scalar")
    axis = graphics_axis(axis)
    if name == "grid":
        axis.x_grid = axis.y_grid = axis.z_grid = enabled
        if not enabled:
            # MATLAB grid off clears automatic and explicit minor grids.
            axis.x_minor_grid = axis.y_minor_grid = axis.z_minor_grid = False
    setattr(axis, name, enabled)


def graphics_clear(axis):
    axis = graphics_axis(axis)
    axis.color_order_index = 1
    axis.vectors.clear()
    axis.paint_order.clear()
    axis.annotations.clear()
    axis.guides.clear()
    axis.raster_handle = None
    axis.raster = None
    axis.indexed_raster = None
    axis.raster_domain = None


def graphics_reset(axis):
    axis = graphics_axis(axis)
    GraphicsAxis.__init__(axis, figure=axis.figure, pixel_position=axis.pixel_position,
                          layout=axis.layout, geometry=axis.geometry, panel=axis.panel)


def graphics_clear_active(axis):
    axis = graphics_axis(axis)
    if axis.right_y is None:
        graphics_clear(axis)
    else:
        axis.vectors[:] = [line for line in axis.vectors if line.y_side != axis.active_y_side]
        axis.paint_order[:] = [line for line in axis.paint_order if getattr(line, "y_side", "left") != axis.active_y_side]


def graphics_clear_axes(axis, *pairs):
    if len(pairs) % 2:
        raise NumericalError("Axes helper options must be name/value pairs.",
                             identifier="labkit:app:plot:InvalidOptions")
    settings = {"ResetScale": False, "ClearLegend": True}
    for name, value in zip(pairs[::2], pairs[1::2], strict=True):
        if not isinstance(name, str) or name not in settings:
            raise NumericalError(f'Unsupported axes helper option "{name}".',
                                 identifier="labkit:app:plot:InvalidOption")
        settings[name] = logical(value)
    if not isinstance(axis, GraphicsAxis):
        raise NumericalError("Expected a valid scalar axes handle.", identifier="labkit:app:plot:InvalidAxes")
    graphics_clear(axis)
    axis.held = False
    axis.x_bounds = None
    axis.y_bounds = None
    axis.tight = False
    if settings["ClearLegend"]:
        clear_graphics_legend(axis)
    if settings["ResetScale"]:
        axis.x_scale = axis.y_scale = "linear"


def graphics_data_bounds(lines, padding, x_scale, y_scale):
    def bounds(name, scale):
        logarithmic = scale == "log"
        values = [np.log10(value) if logarithmic else value
                  for line in lines for value in getattr(line, name)
                  if np.isfinite(value) and (not logarithmic or value > 0)]
        if not values:
            return None
        lo, hi = min(values), max(values)
        pad = (hi - lo) * padding if lo != hi else max(abs(lo), 1) * max(padding, 0.05)
        limits = lo - pad, hi + pad
        return tuple(10 ** limit for limit in limits) if logarithmic else limits

    return bounds("x", x_scale), bounds("y", y_scale)


def graphics_tight_bounds(lines):
    points = [(x, y) for line in lines for x, y in zip(line.x, line.y, strict=True)
              if np.isfinite(x) and np.isfinite(y)]
    if not points:
        return None, None
    bounds = tuple((min(values), max(values)) for values in zip(*points, strict=True))
    if any(low == high for low, high in bounds):
        raise Unsupported("axis tight on a constant dimension requires MATLAB tick expansion")
    return bounds


def graphics_fit_axes(axis, *args):
    if not isinstance(axis, GraphicsAxis):
        raise NumericalError("Expected a valid scalar axes handle.", identifier="labkit:app:plot:InvalidAxes")
    handles = axis.vectors
    if args and not isinstance(args[0], str):
        handles, *args = args
        if isinstance(handles, GraphicsLine):
            handles = [handles]
        elif not isinstance(handles, GraphicsHandles):
            if isinstance(handles, np.ndarray) and not handles.size:
                handles = []
            else:
                raise Unsupported("Axis fitting requires staged graphics handles")
    if len(args) % 2:
        raise NumericalError("Axes helper options must be name/value pairs.",
                             identifier="labkit:app:plot:InvalidOptions")
    options = {"Padding": 0.02, "EqualDataUnits": False}
    for name, value in zip(args[::2], args[1::2], strict=True):
        if not isinstance(name, str) or name not in options:
            raise NumericalError(f'Unsupported axes helper option "{name}".',
                                 identifier="labkit:app:plot:InvalidOption")
        options[name] = value
    equal, padding = options["EqualDataUnits"], options["Padding"]
    if not isinstance(equal, (bool, np.bool_)):
        raise NumericalError("EqualDataUnits must be a logical scalar.",
                             identifier="labkit:app:plot:InvalidOption")
    if not isinstance(padding, Real) or not np.isfinite(padding):
        raise Unsupported("Axis fitting requires finite scalar padding")
    x, y = graphics_data_bounds([line for line in handles if isinstance(line, GraphicsLine) and is_graphics(line)],
                                max(0, padding), axis.x_scale, axis.y_scale)
    axis.x_bounds, axis.y_bounds = x, y
    axis.equal_data_units = bool(equal)
    axis.tight = False
    return {"x": np.array(x if x is not None else []), "y": np.array(y if y is not None else [])}


def graphics_axis_mode(axis, mode, *modes):
    if modes:
        for setting in (mode, *modes):
            graphics_axis_mode(axis, setting)
        return
    axes = graphics_axis(axis)
    has_raster = axes.raster is not None or axes.indexed_raster is not None
    if mode in ("off", "on"):
        axes.axes_visible = mode == "on"
    elif mode == "normal":
        axes.equal_data_units = False
    elif mode == "equal":
        axes.equal_data_units = True
    elif mode == "auto":
        if not has_raster:
            axes.x_bounds = axes.y_bounds = None
        axes.tight = False
    elif mode == "image" and has_raster:
        axes.equal_data_units = True
        axes.tight = False
    elif mode == "tight" and not has_raster:
        axes.tight = True
        axes.x_bounds = axes.y_bounds = None
    else:
        raise Unsupported("Only axis tight for vectors and axis image for rasters are linked")


def _annotation(axis, x, y, message, color, vertical, *, units="normalized",
                horizontal="center", background=None, margin=0, handle_visible=True, bold=False,
                tag="", font_size=None, font_name=None, rotation=0, clipping=True, display_name=""):
    x, y = (item.item() if isinstance(item, np.ndarray) and item.size == 1 else item for item in (x, y))
    if not isinstance(message, str) or not all(isinstance(value, Real) and np.isfinite(value) for value in (x, y)):
        raise NumericalError("Expected scalar text and finite axes coordinates")
    item = AxesAnnotation(float(x), float(y), str(message), color, vertical,
                          units, horizontal, background, margin, handle_visible, bold, axis, tag,
                          font_size, font_name, rotation, clipping, display_name)
    axis.annotations.append(item)
    axis.paint_order.append(item)
    return item


def graphics_annotation(axis, x, y, message, *pairs):
    if np.size(x) > 1 and np.size(x) == np.size(y) == np.size(message):
        return GraphicsHandles([graphics_annotation(axis, a, b, str(label), *pairs)
                                for a, b, label in zip(np.ravel(x), np.ravel(y), np.ravel(message), strict=True)])
    axis = graphics_axis(axis)
    message = graphics_text_lines(message)
    supported = {"Units", "HorizontalAlignment", "VerticalAlignment", "Interpreter",
                 "Color", "BackgroundColor", "Margin", "HandleVisibility", "Clipping", "HitTest", "PickableParts", "FontWeight", "FontSize", "FontName", "Rotation", "Tag", "DisplayName"}
    names = pairs[::2]
    if (len(pairs) % 2 or any(not isinstance(key, str) or key not in supported for key in names)
            or len(set(names)) != len(names)):
        raise Unsupported("Unsupported or duplicate axes text option")
    options = dict(zip(names, pairs[1::2], strict=True))
    units = options.get("Units", "data")
    horizontal = options.get("HorizontalAlignment", "left")
    vertical = options.get("VerticalAlignment", "middle")
    interpreter = options.get("Interpreter", "tex")
    weight = options.get("FontWeight", "normal")
    tag = options.get("Tag", "")
    display_name = options.get("DisplayName", "")
    family = options.get("FontName", axis.tick_font_name)
    size = options.get("FontSize", axis.tick_font_size)
    rotation = options.get("Rotation", 0)
    clipping = options.get("Clipping", "off")
    if family is not None and (not isinstance(family, str) or not family):
        raise NumericalError("Axes text FontName must be nonempty scalar text")
    if not isinstance(rotation, Real) or not np.isfinite(rotation):
        raise NumericalError("Axes text Rotation must be a finite scalar")
    if (not isinstance(tag, str) or not isinstance(display_name, str)
            or weight not in ("normal", "bold") or units not in ("data", "normalized")
            or horizontal not in ("left", "center", "right")
            or vertical not in ("top", "middle", "bottom", "baseline")
            or options.get("HandleVisibility", "on") not in ("on", "off")
            or clipping not in ("on", "off") or options.get("HitTest", "off") != "off"
            or options.get("PickableParts", "none") != "none" or interpreter not in ("tex", "none")):
        raise Unsupported("Unsupported axes text placement or interpreter")
    if interpreter == "tex" and isinstance(message, str) and re.search(r"[\\_^{}]", message):
        raise Unsupported("TeX markup in axes text is not linked")
    if "FontSize" in options:
        size = graphics_font_size(size)
    margin = options.get("Margin", 3)
    if not isinstance(margin, Real) or not np.isfinite(margin) or margin < 0:
        raise NumericalError("Axes text margin must be finite and nonnegative")
    background = options.get("BackgroundColor", "none")
    if isinstance(background, str) and background in ("none", "w"):
        background = None if background == "none" else (1., 1., 1.)
    else:
        background = graphics_rgb(background)
    color = graphics_rgb(options.get("Color", (0., 0., 0.)))
    return _annotation(axis, x, y, message, color, vertical, units=units, horizontal=horizontal,
                       background=background, margin=float(margin),
                       handle_visible=options.get("HandleVisibility", "on") == "on", bold=weight == "bold", tag=tag,
                       font_size=size, font_name=family, rotation=float(rotation), clipping=clipping == "on",
                       display_name=display_name)


def graphics_show_message(axis, message, *pairs):
    if len(pairs) % 2:
        raise NumericalError("Axes helper options must be name/value pairs.",
                             identifier="labkit:app:plot:InvalidOptions")
    options = {"Title": "", "Color": (0.30, 0.30, 0.30)}
    for name, value in zip(pairs[::2], pairs[1::2], strict=True):
        if not isinstance(name, str) or name not in options:
            raise NumericalError(f'Unsupported axes helper option "{name}".',
                                 identifier="labkit:app:plot:InvalidOption")
        options[name] = value
    graphics_clear_axes(axis, "ResetScale", True)
    axis.x_bounds = axis.y_bounds = (0, 1)
    axis["XTick"] = axis["YTick"] = []
    graphics_text(axis, "title", string_array(options["Title"]))
    return _annotation(axis, 0.5, 0.5, message, options["Color"], "middle")


def argument(value):
    if isinstance(value, (RegularInterpolant, NearestScattered, np.random.RandomState)):
        return value
    if hasattr(value, "tocsc") or isinstance(value, dict) and hasattr(value, "geometry"):
        return clone(value)
    if isinstance(value, (CallbackContext, NumericalError, Snapshot, GraphicsHandle, GraphicsHandles,
                          AnonymousFunction, NestedFunction, Choice, RuntimeHandle, MatlabMap, InputParser)):
        return value
    if isinstance(value, (Timetable, SecondsDuration)):
        return clone(value)
    if isinstance(value, Table):
        return Table((key, table_column_storage(argument(item))) for key, item in value.items())
    if isinstance(value, dict):
        return {key: argument(item) for key, item in value.items()}
    if isinstance(value, CellRows):
        return CellRows(([argument(item) for item in row] for row in value), shape=value.shape)
    if isinstance(value, Cell):
        return type(value)((argument(item) for item in value), shape=value.shape)
    if isinstance(value, StructVector):
        return StructVector((argument(item) for item in value), fields=value.fields, column=value.column,
                            empty_square=value.empty_square)
    if isinstance(value, (tuple, list, np.ndarray)):
        array = np.asarray(value)
        if isinstance(value, TableColumn) and array.ndim == 1:
            array = array.reshape(-1, 1)
        missing_text = array.dtype.kind == "O" and all(
            item is None or isinstance(item, str) for item in array.flat)
        if array.ndim == 0 and array.dtype.kind in "bifuc":
            return array[()]
        numeric_tensor = array.ndim >= 3 and array.dtype.kind in "bifuc"
        if not numeric_tensor and (array.ndim not in (1, 2)
                                   or (array.dtype.kind not in "bifucU" and not missing_text)):
            raise Unsupported("Expected a numeric array or a text vector or matrix")
        return array.copy()
    if value is None or value is MISSING or isinstance(value, (Complex, str, np.bool_)) or is_datetime(value):
        return value
    raise Unsupported(f"Unsupported MATLAB argument {type(value).__name__}")


def missing_argument():
    raise NumericalError("Not enough input arguments.", identifier="MATLAB:minrhs")


class InputParser:
    """Name-value inputParser subset used by the public image facades."""

    def __init__(self):
        self.parameters = {}
        self.results = {}
        self.function_name = ""

    def __deepcopy__(self, memo):
        return self

    def __getitem__(self, key):
        if key == "Results":
            return clone(self.results)
        if key == "addParameter":
            return NestedFunction(self.add_parameter, 0)
        if key == "parse":
            return NestedFunction(self.parse, 0)
        raise Unsupported(f"Unlinked inputParser property: {key}")

    def __setitem__(self, key, value):
        if key != "FunctionName" or not isinstance(value, str):
            raise Unsupported(f"Unlinked inputParser assignment: {key}")
        self.function_name = value

    def fail(self, code, message):
        context = f"{self.function_name}: " if self.function_name else ""
        raise NumericalError(context + message, identifier=f"MATLAB:InputParser:{code}")

    def add_parameter(self, name, default, validator=None, *, _m_nargout=0):
        if not is_variable_name(name) or name.casefold() in self.parameters:
            raise Unsupported("inputParser requires distinct parameter names")
        if validator is not None and not isinstance(validator, (AnonymousFunction, NestedFunction)):
            raise Unsupported("inputParser requires a validation function handle")
        self.parameters[name.casefold()] = (name, clone(default), validator)

    def parse(self, *inputs, _m_nargout=0):
        results = {name: clone(default) for name, default, _ in self.parameters.values()}
        remaining = iter(inputs)
        for item in remaining:
            if isinstance(item, dict) and not isinstance(item, Table):
                for key, value in item.items():
                    self.store(results, key, value, allow_partial=False)
                continue
            value = next(remaining, MISSING)
            if value is MISSING:
                self.fail("ParamMissingValue", f"Missing value for parameter {item!r}.")
            self.store(results, item, value, allow_partial=True)
        self.results = dict(sorted(results.items()))

    def store(self, results, key, value, *, allow_partial):
        if not isinstance(key, str) or not key:
            self.fail("UnmatchedParameter", "Expected a text parameter name.")
        folded = key.casefold()
        if allow_partial and folded not in self.parameters:
            matches = [name for name in self.parameters if name.startswith(folded)]
            if len(matches) > 1:
                self.fail("AmbiguousParameter", f"Ambiguous parameter {key!r}.")
            if matches:
                folded = matches[0]
        if folded not in self.parameters:
            self.fail("UnmatchedParameter", f"Unrecognized parameter {key!r}.")
        name, _, validator = self.parameters[folded]
        if validator is not None:
            valid = np.asarray(invoke_handle(validator, 1, value))
            if valid.dtype.kind != "b" or valid.size != 1 or not valid.item():
                self.fail("ArgumentFailedValidation", f"Value failed validation for {name!r}.")
        results[name] = clone(value)


def function_input_count(handle):
    if isinstance(handle, AnonymousFunction):
        return handle.arity
    if isinstance(handle, NestedFunction):
        count = getattr(handle.function, "_m_inputs", None)
        if isinstance(count, int):
            return count
    raise Unsupported("nargin requires a linked function handle with known inputs")


def check_nargin(count, lower, upper):
    if any(not isinstance(bound, Real) or not np.isfinite(bound) or bound < 0 or int(bound) != bound
           for bound in (lower, upper)) or lower > upper:
        raise Unsupported("narginchk requires ordered nonnegative integer bounds")
    if count < lower:
        raise NumericalError("Not enough input arguments.", identifier="MATLAB:narginchk:notEnoughInputs")
    if count > upper:
        raise NumericalError("Too many input arguments.", identifier="MATLAB:narginchk:tooManyInputs")


def named_arguments(positional, named, keys):
    supplied = {}
    if len(positional) % 2:
        raise NumericalError("Named arguments require name/value pairs.")
    pairs = zip(positional[::2], positional[1::2], strict=True)
    for key, value in chain(pairs, named.items()):
        if not isinstance(key, str) or key not in keys or key in supplied:
            raise NumericalError("Unexpected or repeated named argument.")
        supplied[key] = argument(value)
    return {key: supplied.get(key, MISSING) for key in keys}


def validate_attributes(value, classes, attributes, function="", argument=""):
    if not isinstance(function, str) or not isinstance(argument, str):
        raise Unsupported("validateattributes diagnostic names must be scalar text")
    prefix = f"MATLAB:{function}:" if function else "MATLAB:"
    label = f"Input {argument}" if argument else "Input"
    if not isinstance(classes, Cell) or not isinstance(attributes, Cell):
        raise Unsupported("validateattributes requires cell lists of classes and attributes")
    class_names = list(cell_spread(classes))
    if not class_names or any(not isinstance(name, str) or name not in (
            "numeric", "logical", *NUMERIC_DTYPES) for name in class_names):
        raise Unsupported("validateattributes links numeric and logical classes")
    values = np.asarray(value)
    supported = isinstance(value, (Real, np.bool_, np.ndarray))
    numeric = supported and values.dtype.kind in "iuf"
    actual = ("double" if type(value) in (int, float)
              else values.dtype.name if supported else "")
    actual = {"float64": "double", "float32": "single", "bool": "logical"}.get(actual, actual)
    if actual not in class_names and not (numeric and "numeric" in class_names):
        raise NumericalError(f"{label} does not match the requested classes.", identifier=prefix + "invalidType")

    checks = {
        "integer": (lambda: np.isfinite(values).all() and (values == np.trunc(values)).all(), "expectedInteger", "integer-valued"),
        "nonempty": (lambda: values.size > 0, "expectedNonempty", "nonempty"),
        "scalar": (lambda: values.size == 1, "expectedScalar", "a scalar"),
        "finite": (lambda: np.isfinite(values).all(), "expectedFinite", "finite"),
        "nonnegative": (lambda: (values >= 0).all(), "expectedNonnegative", "nonnegative"),
        "positive": (lambda: (values > 0).all(), "expectedPositive", "positive"),
        "real": (lambda: np.isrealobj(values), "expectedReal", "real"),
        "nonsparse": (lambda: supported, "expectedNonsparse", "nonsparse"),
    }
    attributes = iter(cell_spread(attributes))
    for name in attributes:
        if name == "size":
            sizes = np.asarray(next(attributes, None)).ravel()
            shape = matlab_shape(value)
            if len(sizes) != len(shape) or not np.all((sizes == shape) | np.isnan(sizes)):
                raise NumericalError("Unexpected array size", identifier=prefix + "incorrectSize")
            continue
        if name in (">=", "<="):
            bound = next(attributes, None)
            if not isinstance(bound, Real) or not isfinite(bound):
                raise Unsupported(f"validateattributes {name} requires a finite real scalar bound")
            if not (values <= bound if name == "<=" else values >= bound).all():
                raise NumericalError(f"Expected input to have value {name} {bound}.",
                                     identifier=prefix + ("notLessEqual" if name == "<=" else "notGreaterEqual"))
            continue
        if not isinstance(name, str) or name not in checks:
            raise Unsupported(f"Unlinked validateattributes attribute: {name!r}")
        check, identifier, expectation = checks[name]
        if not check():
            raise NumericalError(f"Expected {label.lower()} to be {expectation}.", identifier=prefix + identifier)


def validate_argument(value, cls, shape, validators):
    if value is MISSING:
        missing_argument()

    def invalid(message):
        raise NumericalError(message, identifier="MATLAB:validation:IncompatibleType")

    if cls in ("double", "logical", "string"):
        array = np.asarray(value)
        if cls == "string":
            if array.dtype.kind == "U":
                array = array.astype(str)
            elif array.dtype.kind in "bifu":
                array = np.vectorize(format_argument_string, otypes=[str])(array)
            else:
                invalid("Cannot convert value to string")
        elif array.dtype.kind in "bifu":
            array = array.astype(float) if cls == "double" else np.asarray(logical_array(value))
        else:
            invalid(f"Cannot convert value to {cls}")
        value = (Text(str(array.item())) if cls == "string" else array.item()) if array.ndim == 0 else array
    elif cls:
        classes = {"struct": (dict, StructVector), "table": (Table,),
                   "function_handle": (AnonymousFunction, NestedFunction),
                   "labkit.app.CallbackContext": (CallbackContext,), "labkit.app.event.ListSelection": (dict,),
                   "labkit.app.event.TableCellSelection": (dict,), "labkit.app.event.TableCellEdit": (dict,),
                   "labkit.app.event.IntervalScroll": (dict,)}
        if not isinstance(value, classes[cls]) or (cls == "struct" and isinstance(value, Table)) or (
                cls.startswith("labkit.app.event.") and value.get("type") != cls.rsplit(".", 1)[-1]):
            invalid(f"Expected {cls}")

    if shape:
        if isinstance(value, np.ndarray):
            if value.ndim == 1:
                value = value.reshape(1, -1)
            dimensions = value.shape
        elif isinstance(value, Table):
            dimensions = (table_height(value), len(value))
        elif isinstance(value, (StructVector, Cell)):
            dimensions = (end_index(value, 1), end_index(value, 2))
        elif type(value) is str:
            dimensions = (1, strlength(value))
        else:
            dimensions = (1, 1)

        def matches(dims):
            return len(dims) == 2 and all(expected is None or expected == actual
                                          for expected, actual in zip(shape, dims, strict=True))

        if not matches(dimensions):
            if (isinstance(value, np.ndarray) and 1 in dimensions and matches(dimensions[::-1])):
                value = value.T
            elif dimensions == (1, 1) and all(size is not None for size in shape) and (
                    isinstance(value, (str, Real)) or isinstance(value, np.ndarray)):
                value = np.full(shape, np.asarray(value).item())
            else:
                raise NumericalError("Argument does not match the declared shape.",
                                     identifier="MATLAB:validation:IncompatibleSize")
        if shape == (1, 1):
            if isinstance(value, np.ndarray):
                item = value.item()
                value = Text(item) if cls == "string" else item
            elif cls == "struct" and isinstance(value, StructVector):
                value = value[0]

    for validator in validators:
        if validator == "mustBeNonempty":
            accepted = not empty(value)
        else:
            values = np.asarray(value)
            if values.dtype.kind not in "bifu":
                invalid("Expected real numeric values for numeric validator")
            if validator == "mustBeFinite":
                accepted = np.all(np.isfinite(values))
            elif validator == "mustBePositive":
                accepted = np.all(values > 0)
            elif validator == "mustBeNonnegative":
                accepted = np.all(values >= 0)
            elif validator == "mustBeInteger":
                accepted = np.all(np.isfinite(values) & (values == np.trunc(values)))
            else:
                accepted = True
        if not accepted:
            raise NumericalError(f"Argument failed {validator}.", identifier=f"MATLAB:validators:{validator}")
    return value


def format_argument_string(value):
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value)).lower()
    return csv_value(value)


def datetime_now(mode, *pairs, **options):
    settings = named_arguments(pairs, options, ("TimeZone", "Format"))
    if mode != "now":
        raise Unsupported("datetime currently links only the scalar now constructor")
    zone = settings["TimeZone"]
    display = settings["Format"]
    if zone not in (MISSING, "", "local", "UTC"):
        raise Unsupported("datetime now links local, UTC and unzoned values")
    if display not in (MISSING, "dd-MMM-uuuu HH:mm:ss", *FIXED_DATETIME_FORMATS):
        raise Unsupported("datetime now requires a supported fixed display format")
    value = datetime.now(UTC)
    if zone == "local":
        try:
            value = value.astimezone(ZoneInfo(local_timezone_name()))
        except (ValueError, ZoneInfoNotFoundError):
            value = value.astimezone()
    elif zone != "UTC":
        value = value.astimezone().replace(tzinfo=None)
    return DateTimeValue(value, "dd-MMM-uuuu HH:mm:ss" if display is MISSING else display)


def not_a_time(*arguments, **options):
    first_option = next((i for i, value in enumerate(arguments) if isinstance(value, str)), len(arguments))
    settings = named_arguments(arguments[first_option:], options, ("TimeZone", "Format"))
    shape = array_dimensions(arguments[:first_option] or (1, 1))
    zone, display = settings["TimeZone"], settings["Format"]
    if zone not in (MISSING, "", "UTC", "local"):
        raise Unsupported("NaT links UTC, local and unzoned values")
    if display not in (MISSING, "dd-MMM-uuuu HH:mm:ss", *FIXED_DATETIME_FORMATS):
        raise Unsupported("NaT requires a supported fixed display format")
    if zone == "local":
        zone = local_timezone_name()
    return MissingDateTimes(shape, "" if zone is MISSING else zone,
                            "dd-MMM-uuuu HH:mm:ss" if display is MISSING else display)


def string_array(value):
    if is_datetime(value):
        return datetime_string(value)
    if isinstance(value, str):
        return Text(value)
    if isinstance(value, (Real, np.bool_)):
        return Text(format_argument_string(value))
    if isinstance(value, Cell):
        values = [item.item() if isinstance(item, np.ndarray) and item.size == 1 else item
                  for item in cell_spread(value)]
        if not all(isinstance(item, str) for item in values):
            raise Unsupported("string currently converts only cells of scalar text")
        return np.asarray(values, dtype=str).reshape(value.shape, order="F")
    if isinstance(value, np.ndarray) and value.dtype.kind == "O" and all(
            item is None or isinstance(item, str) for item in value.flat):
        return value.copy()
    if isinstance(value, np.ndarray) and value.dtype.kind in "bifuU":
        if value.dtype.kind == "U":
            return value.copy()
        return np.asarray([format_argument_string(item) for item in value.flat],
                          dtype=str).reshape(value.shape)
    raise Unsupported(f"Unsupported string conversion: {type(value).__name__}")


def newline():
    return "\n"


def join_strings(value, delimiter=" ", dimension=None):
    if not isinstance(delimiter, str):
        raise Unsupported("join requires a scalar text delimiter")
    if isinstance(value, Text) or value is None:
        values = np.asarray(value).reshape(1, 1)
    elif isinstance(value, np.ndarray) and value.ndim in (1, 2) and (
            value.dtype.kind == "U" or value.dtype.kind == "O"
            and all(item is None or isinstance(item, str) for item in value.flat)):
        values = np.atleast_2d(value)
    else:
        raise Unsupported("join currently links string scalars and matrices")
    if dimension is None:
        axis = 0 if values.shape[1] == 1 and values.shape[0] != 1 else 1
    elif isinstance(dimension, Real) and np.isfinite(dimension) and dimension >= 1 and int(dimension) == dimension:
        axis = int(dimension) - 1
    else:
        raise Unsupported("join requires a positive integer dimension")
    if axis >= values.ndim:
        return clone(value)
    lines = np.moveaxis(values, axis, -1)
    items = [delimiter.join(line) if len(line) and all(item is not None for item in line) else None
             for line in lines]
    if len(items) == 1:
        return Text(items[0]) if items[0] is not None else None
    joined = np.asarray(items, dtype=object if any(item is None for item in items) else str)
    return np.expand_dims(joined, axis)


def is_missing(value):
    if value is None:
        return True
    if is_datetime(value):
        return is_not_a_time(value)
    if type(value) is str:
        return char_units(value) == ord(" ")
    if not isinstance(value, (Text, Real, np.bool_, np.ndarray)):
        raise Unsupported("ismissing links numeric, logical and text values")
    data = np.asarray(value)
    if data.dtype.kind in "fc":
        result = np.isnan(data)
    elif data.dtype.kind in "biuU":
        result = np.zeros(data.shape, dtype=bool)
    elif data.dtype.kind == "O" and all(item is None or isinstance(item, str) for item in data.flat):
        result = np.fromiter((item is None for item in data.flat), dtype=bool).reshape(data.shape)
    else:
        raise Unsupported("ismissing links numeric, logical and text values")
    return result.item() if result.ndim == 0 else result


def decode_native_text(value, encoding):
    if not isinstance(encoding, str) or encoding.casefold() != "utf-8":
        raise Unsupported("native2unicode links an explicit UTF-8 encoding")
    data = np.asarray(value)
    if data.dtype != np.dtype("uint8") or data.ndim > 2 or (data.ndim == 2 and data.size and 1 not in data.shape):
        raise Unsupported("native2unicode requires a uint8 vector")
    return data.ravel(order="F").tobytes().decode("utf-8", errors="replace")


def split_text(value, delimiter=MISSING):
    if delimiter is not MISSING and (not isinstance(delimiter, str) or not delimiter):
        raise Unsupported("split requires a nonempty scalar text delimiter")
    def parts(line):
        return re.split(r"\s+", line) if delimiter is MISSING else line.split(delimiter)

    if isinstance(value, Text):
        return np.asarray(parts(value), dtype=str).reshape(-1, 1)
    if isinstance(value, np.ndarray) and value.dtype.kind == "U" and value.ndim == 2 and value.shape[1] == 1:
        rows = [parts(line) for line in value[:, 0]]
        if len({len(row) for row in rows}) > 1:
            raise NumericalError("String elements must have the same number of split parts",
                                 identifier="MATLAB:string:MustHaveSameNumberOf")
        return np.asarray(rows, dtype=str) if rows else np.empty((0, 1), dtype=str)
    raise Unsupported("split links a scalar string or a string column")


def join_text_vector(value, delimiter=" "):
    if not isinstance(delimiter, str):
        raise Unsupported("strjoin currently requires a scalar text delimiter")
    if isinstance(value, Cell) and (1 in value.shape or not value):
        items = cell_spread(value)
        if not all(type(item) is str for item in items):
            raise Unsupported("strjoin cell elements must be character rows")
        return delimiter.join(items)
    if isinstance(value, Text):
        return value
    if isinstance(value, np.ndarray) and value.dtype.kind == "U" and (
            not value.size or value.ndim == 1 or value.ndim == 2 and 1 in value.shape):
        return Text(delimiter.join(value.ravel(order="F")))
    raise Unsupported("strjoin currently links string and character-cell vectors")


def clone(value):
    if isinstance(value, GraphicsHandles):
        return GraphicsHandles(value)
    if value is MISSING or isinstance(value, (CallbackContext, NumericalError, GraphicsHandle, GraphicsChildren, NestedFunction)):
        return value
    return deepcopy(value)


def logical_matrix(value, *dimensions):
    """Fill a dense logical array. An explicit size vector must be a row."""
    if len(dimensions) == 1 and isinstance(dimensions[0], np.ndarray):
        row = dimensions[0]
        if row.shape == (0, 0) or row.shape == (0,):
            dimensions = (0, 0)
        elif row.ndim > 2 or (row.ndim == 2 and row.shape[0] != 1):
            raise NumericalError("Size vector must be a row.", identifier="MATLAB:NonIntegerInput")
        else:
            dimensions = tuple(row.flat)
    if len(dimensions) > 32:
        raise Unsupported("Logical constructors link at most 32 dimensions")
    sizes = []
    for n in dimensions:
        if isinstance(n, np.ndarray) and n.size == 1:
            n = n.item()
        if isinstance(n, Real) and not np.isfinite(n):
            raise NumericalError("Sizes must be finite.", identifier="MATLAB:nonaninf")
        if not isinstance(n, Real) or n > 0 and int(n) != n:
            raise NumericalError("Sizes must be real integers.", identifier="MATLAB:NonIntegerInput")
        sizes.append(max(0, n))
    return np.full(array_dimensions(sizes or (1, 1)), value, dtype=bool)


def condition_truth(value):
    flags = np.asarray(logical_array(value))
    return bool(flags.size and flags.all())


def short_circuit_truth(value):
    if numel(value) != 1:
        raise NumericalError("Short-circuit operands must be scalar.",
                             identifier="MATLAB:nonLogicalConditional")
    return bool(np.asarray(logical_array(value)).item())


def strings(rows=1, columns=None):
    shape = array_dimensions((rows,) if columns is None else (rows, columns))
    if len(shape) != 2:
        raise Unsupported("strings currently links two dimensions")
    if shape == (1, 1):
        return Text("")
    return np.full(shape, "", dtype=str)


def empty_strings(*dimensions):
    if not dimensions:
        dimensions = (0, 0)
    elif len(dimensions) == 1 and isinstance(dimensions[0], np.ndarray):
        dimensions = tuple(dimensions[0].flat)
    if len(dimensions) != 2:
        raise Unsupported("string.empty currently links two dimensions")
    if any(not isinstance(value, Real) or not np.isfinite(value)
           or value < 0 or int(value) != value for value in dimensions):
        raise NumericalError("Empty array dimensions must be nonnegative integers.")
    if 0 not in dimensions:
        raise NumericalError("At least one dimension must be zero.")
    return np.empty(tuple(map(int, dimensions)), dtype=str)


def logical(value):
    if isinstance(value, np.ndarray) and value.size == 1:
        value = value.item()
    if np.ndim(value) != 0 or not isinstance(value, (Real, np.bool_)):
        raise Unsupported("Expected scalar numeric truth value")
    return bool(value)


def struct(*pairs, **named):
    if (len(pairs) == 1 and not named and isinstance(pairs[0], np.ndarray)
            and not pairs[0].size and pairs[0].dtype.kind in "biuf"):
        return StructVector()
    if len(pairs) % 2 or not all(isinstance(key, str) for key in pairs[::2]):
        raise Unsupported("Expected scalar struct field/value pairs")
    fields = dict(zip(pairs[::2], pairs[1::2])) | named
    cells = [value for value in fields.values() if isinstance(value, Cell)]
    if any(not numel(value) for value in cells):
        if any(numel(value) > 1 for value in cells):
            raise Unsupported("Struct construction requires compatible cell dimensions")
        return StructVector(fields=fields)
    if any(numel(value) != 1 for value in cells):
        shape = next(v.shape for v in cells if numel(v) != 1)
        if 1 not in shape or any(numel(v) != 1 and v.shape != shape for v in cells):
            raise NumericalError("Expected compatible cell vectors")
        return StructVector(({name: cell_index(value, 1 if numel(value) == 1 else index)
                              if isinstance(value, Cell) else clone(value) for name, value in fields.items()}
                             for index in range(1, max(shape)+1)), column=shape[1] == 1)
    return {name: cell_index(value, 1) if isinstance(value, Cell) else value
            for name, value in fields.items()}


def read_text_file(path):
    if not isinstance(path, str):
        raise Unsupported("fileread requires a scalar path")
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            return stream.read()
    except (OSError, UnicodeError) as error:
        raise NumericalError(f"Unable to read text file: {error}") from error


def read_text_lines(path, *, EmptyLineRule="read"):
    if EmptyLineRule not in ("read", "skip"):
        raise Unsupported("readlines links the read and skip EmptyLineRule options")
    lines = read_text_file(path).splitlines()
    if EmptyLineRule == "skip":
        lines = [line for line in lines if line.strip(TRIM_WHITESPACE)]
    return np.asarray(lines, dtype=str).reshape(-1, 1)


def json_decode(source):
    if not isinstance(source, str):
        raise Unsupported("jsondecode requires scalar text")

    def invalid_constant(token):
        raise ValueError(f"Invalid JSON number: {token}")

    def object_fields(pairs):
        result = {}
        for key, value in pairs:
            field_name = make_valid_name(key)
            if field_name in result:
                raise ValueError("Conflicting JSON field names")
            result[field_name] = value
        return result

    def convert(value):
        if value is None:
            return np.empty((0, 0))
        if isinstance(value, dict):
            return {key: convert(item) for key, item in value.items()}
        if not isinstance(value, list):
            return float(value) if type(value) is int else value
        if not value:
            return np.empty((0, 0))
        if all(type(item) is bool for item in value):
            return np.asarray(value, dtype=bool)[:, None]
        if any(type(item) in (int, float) for item in value) and all(
                item is None or type(item) in (int, float) for item in value):
            return np.asarray(value, dtype=float)[:, None]
        items = [convert(item) for item in value]
        if all(isinstance(item, dict) for item in items) and all(item.keys() == items[0].keys() for item in items):
            names = tuple(items[0])
            return StructVector(({key: item[key] for key in names} for item in items), column=True)
        if all(isinstance(item, np.ndarray) and item.ndim == 2 and item.shape[1] == 1
               and item.shape == items[0].shape and item.dtype == items[0].dtype for item in items):
            return np.stack([item[:, 0] for item in items])
        return Cell(items, shape=(len(items), 1))

    try:
        value = json.loads(source, object_pairs_hook=object_fields, parse_constant=invalid_constant)
        return convert(value)
    except (ValueError, OverflowError, RecursionError) as error:
        raise NumericalError(f"Invalid JSON: {error}") from error


def json_encode(value, *pairs, **named):
    if len(pairs) % 2 or any(not isinstance(key, str) for key in pairs[::2]):
        raise Unsupported("jsonencode requires option name/value pairs")
    options = [*zip(pairs[::2], pairs[1::2]), *named.items()]
    settings = {"convertinfandnan": True, "prettyprint": False}
    seen = set()
    for name, setting in options:
        key = name.lower()
        if key not in settings or key in seen or not isinstance(setting, (Real, np.bool_)) or setting not in (0, 1):
            raise Unsupported(f"Unsupported jsonencode option: {name}")
        seen.add(key)
        settings[key] = bool(setting)

    def convert(item):
        if isinstance(item, Table):
            raise Unsupported("jsonencode does not yet link tables")
        if isinstance(item, dict) and all(isinstance(key, str) for key in item):
            return {key: convert(field) for key, field in item.items()}
        if isinstance(item, CellRows):
            return [convert(field) for column in zip(*item, strict=True) for field in column]
        if isinstance(item, StructVector) and len(item) == 1:
            return convert(item[0])
        if isinstance(item, (Cell, StructVector)):
            return [convert(field) for field in item]
        if isinstance(item, np.ndarray) and item.dtype.kind in "biufU" and item.ndim <= 2:
            if item.size == 1:
                return convert(item.item())
            if not item.size or item.ndim == 1 or 1 in item.shape:
                return [convert(field) for field in item.flat]
            if item.dtype.kind == "U":
                raise Unsupported("jsonencode does not yet link string matrices")
            return [[convert(field) for field in row] for row in item]
        if isinstance(item, (bool, np.bool_)):
            return bool(item)
        if isinstance(item, str):
            return str(item)
        if isinstance(item, MissingDateTimes):
            if item.shape == (1, 1):
                return None
            raise Unsupported("jsonencode currently links scalar NaT")
        if isinstance(item, DateTimeValue):
            return str(string_array(item))
        if isinstance(item, Integral):
            return int(item)
        if isinstance(item, Real):
            number = float(item)
            if not np.isfinite(number):
                return None if settings["convertinfandnan"] else number
            return int(number) if number.is_integer() and abs(number) < 1e21 else number
        raise Unsupported(f"Unsupported jsonencode value: {type(item).__name__}")

    pretty = settings["prettyprint"]
    return json.dumps(convert(value), ensure_ascii=False, indent=2 if pretty else None,
                      separators=(",", ": " if pretty else ":"), allow_nan=not settings["convertinfandnan"])


def numel(value):
    if isinstance(value, (DateTimeColumn, MissingDateTimes)):
        return prod(value.shape)
    if isinstance(value, GraphicsChildren):
        return len(value.handles())
    if isinstance(value, CellRows):
        return len(value) * (len(value[0]) if value else 0)
    if isinstance(value, (Cell, StructVector, GraphicsHandles, DataTipRows)):
        return len(value)
    if type(value) is str:
        return strlength(value)
    return np.size(value)


def end_index(value, axis=None, rank=None):
    if axis is None:
        return numel(value)
    if isinstance(value, Cell):
        return value.shape[axis - 1]
    if isinstance(value, StructVector):
        return matlab_shape(value)[axis - 1] if axis in (1, 2) else 1
    if axis == rank and (rank >= 3 or rank == 2 and isinstance(value, np.ndarray) and value.ndim > 2):
        return prod(matlab_shape(value)[axis - 1:])
    return size(value, axis)


def subscript(vector, key):
    if not isinstance(vector, np.ndarray) or vector.ndim != 1:
        raise Unsupported("Expected vector for indexing")
    if isinstance(key, slice) and key == slice(None):
        return key
    if isinstance(key, (bool, np.bool_)):
        if key and not vector.size:
            raise NumericalError("Logical index outside the available range")
        return slice(0, int(key))
    if isinstance(key, np.ndarray) and key.dtype.kind == "b":
        indices = np.flatnonzero(key.ravel(order="F"))
        if indices.size and indices[-1] >= vector.size:
            raise NumericalError("Logical index outside the available range", identifier="MATLAB:badsubscript")
        return indices
    if isinstance(key, np.ndarray) and key.dtype.kind in "iuf":
        if (not np.all(np.isfinite(key)) or np.any(key != np.trunc(key))
                or np.any(key < 1) or np.any(key > len(vector))):
            raise NumericalError("Vector index outside the available range", identifier="MATLAB:badsubscript")
        return key.astype(np.intp) - 1
    if isinstance(key, Real) and 1 <= key <= len(vector) and int(key) == key:
        return int(key) - 1
    raise NumericalError("Index must be a positive in-range integer or a matching mask",
                         identifier="MATLAB:badsubscript")


def array_fun(function, *inputs, _outputs=1, **named):
    if isinstance(function, AnonymousFunction):
        count = function.arity
        callback = function.function
    elif isinstance(function, NestedFunction) and _outputs <= function.outputs:
        count = getattr(function.function, "_m_inputs", 0)

        def callback(*values):
            return invoke_nested(function, _outputs, *values)
    else:
        raise Unsupported("arrayfun requires a linked function and compatible outputs")
    if count is None or count < 1:
        raise Unsupported("arrayfun requires a fixed positive input count")
    arrays, pairs = inputs[:count], inputs[count:]
    uniform = map_uniform_option(pairs, named)
    if not arrays or len(arrays) != count:
        raise Unsupported("arrayfun input count must match the function")

    def elements(array):
        if isinstance(array, GraphicsHandles):
            return array.shape, array
        if isinstance(array, StructVector):
            return matlab_shape(array), array
        if isinstance(array, dict) and not isinstance(array, Table):
            return (1, 1), [array]
        if isinstance(array, str) and not isinstance(array, Text):
            raise Unsupported("arrayfun does not link raw character vectors")
        if isinstance(array, (Text, Real, np.bool_)):
            return (1, 1), [array]
        if not isinstance(array, np.ndarray) or array.ndim not in (1, 2) or array.dtype.kind not in "bifuU":
            raise Unsupported("arrayfun requires numeric, logical, string, or structure arrays")
        shape = (1, array.size) if array.ndim == 1 else array.shape
        flat = array.ravel(order="F")
        return shape, [Text(item) for item in flat] if array.dtype.kind == "U" else flat

    shaped = [elements(array) for array in arrays]
    shape = shaped[0][0]
    if any(other != shape for other, _ in shaped):
        raise NumericalError("arrayfun inputs must have the same size")
    results = [callback(*values) for values in zip(*(flat for _, flat in shaped), strict=True)]
    if _outputs == 1:
        return mapped_values(results, shape, uniform)
    return tuple(mapped_values([result[index] for result in results], shape, uniform)
                 for index in range(_outputs))


def cell_fun(function, *inputs, **named):
    if isinstance(function, str) and function == "isempty":
        function = AnonymousFunction(empty, 1)
    count = next((index for index, value in enumerate(inputs) if not isinstance(value, Cell)), len(inputs))
    arrays, pairs = inputs[:count], inputs[count:]
    if not arrays:
        raise Unsupported("cellfun requires at least one cell array")
    if isinstance(function, AnonymousFunction) and function.arity == count:
        callback = function.function
    elif isinstance(function, NestedFunction) and function.outputs == 1:
        callback = function.function
    else:
        raise Unsupported("cellfun requires a linked callback returning one result")
    shape = arrays[0].shape
    if any(array.shape != shape for array in arrays):
        raise NumericalError("cellfun inputs must have the same size")
    uniform = map_uniform_option(pairs, named)
    results = [callback(*values) for values in zip(*(cell_spread(array) for array in arrays), strict=True)]
    return mapped_values(results, shape, uniform)


def map_uniform_option(pairs, named):
    if len(pairs) % 2:
        raise Unsupported("Function mapping expects option name/value pairs")
    options = {}
    for name, value in zip(pairs[::2], pairs[1::2], strict=True):
        if not isinstance(name, str) or name in options:
            raise Unsupported("Invalid or duplicate Function mapping option")
        options[name] = value
    if set(options) & set(named):
        raise Unsupported("Duplicate Function mapping option")
    options.update(named)
    uniform = options.pop("UniformOutput", True)
    if options or not isinstance(uniform, (bool, np.bool_)):
        raise Unsupported("Function mapping supports only logical UniformOutput")
    return uniform


def mapped_values(results, shape, uniform):
    if not uniform:
        if 1 in shape or not results:
            return Cell(results, shape=shape)
        rows, columns = shape
        return CellRows([results[r::rows] for r in range(rows)], shape=(rows, columns))
    if not results or all(isinstance(item, (Real, np.bool_)) for item in results):
        return np.asarray(results).reshape(shape, order="F")
    if all(isinstance(item, Text) for item in results):
        return np.asarray(results, dtype=str).reshape(shape, order="F")
    if 1 in shape and all(isinstance(item, GraphicsHandle) for item in results):
        return GraphicsHandles(results, column=shape[1] == 1)
    raise NumericalError("UniformOutput requires supported scalar results")


class MatlabMap:
    """Typed MATLAB handle with value copies at the entry boundary."""

    def __init__(self, key_type, value_type):
        if key_type not in ("char", "int32", "double") or value_type not in ("char", "double", "any"):
            raise Unsupported("Map links char, int32 and double keys with char, double or any values")
        self.key_type = key_type
        self.value_type = value_type
        self.entries = {}

    def __deepcopy__(self, memo):
        return self

    def key(self, value):
        if self.key_type == "char" and isinstance(value, str):
            return str(value)
        if isinstance(value, Real) and not isinstance(value, bool):
            if self.key_type == "int32":
                return int(cast_numeric(value, "int32"))
            if self.key_type == "double":
                key = float(value)
                if np.isnan(key):
                    raise NumericalError("Map keys cannot be NaN.", identifier="MATLAB:Containers:NaNNotAllowed")
                return key
        raise NumericalError("Map key does not match KeyType.", identifier="MATLAB:Containers:TypeMismatch")

    def lookup(self, key):
        try:
            return argument(self.entries[self.key(key)])
        except KeyError as error:
            raise NumericalError("The specified key is not present in this Map.",
                                 identifier="MATLAB:Containers:Map:NoKey") from error

    def store(self, key, value):
        if self.value_type == "any":
            entry = argument(value)
        elif self.value_type == "char" and isinstance(value, str):
            entry = str(value)
        elif self.value_type == "double" and isinstance(value, Real) and not isinstance(value, bool):
            entry = float(value)
        else:
            raise NumericalError("Map value does not match ValueType.", identifier="MATLAB:Containers:TypeMismatch")
        self.entries[self.key(key)] = entry

    def has_key(self, key):
        try:
            return self.key(key) in self.entries
        except NumericalError:
            return False


def create_map(*pairs, **named):
    if len(pairs) == 2 and all(isinstance(value, Cell) for value in pairs) and not named:
        keys, values = map(cell_spread, pairs)
        if (not keys or len(keys) != len(values) or any(1 not in value.shape for value in pairs)
                or not all(isinstance(key, str) for key in keys)):
            raise Unsupported("Paired Map initialization requires nonempty cell vectors with text keys")
        value_type = ("double" if all(isinstance(value, Real) and not isinstance(value, bool) for value in values)
                      else "char" if all(isinstance(value, str) for value in values) else "any")
        result = MatlabMap("char", value_type)
        for key, value in zip(keys, values, strict=True):
            result.store(key, value)
        return result
    options = named_arguments(pairs, named, ("KeyType", "ValueType"))
    return MatlabMap("char" if options["KeyType"] is MISSING else options["KeyType"],
                     "any" if options["ValueType"] is MISSING else options["ValueType"])


def map_keys(mapping):
    if not isinstance(mapping, MatlabMap):
        raise Unsupported("keys requires a Map")
    if mapping.key_type == "char":
        keys = sorted(mapping.entries, key=lambda value: value.encode("utf-16-be", errors="surrogatepass"))
    elif mapping.key_type == "int32":
        keys = [np.int32(key) for key in sorted(mapping.entries)]
    else:
        keys = sorted(mapping.entries)
    return Cell(keys, shape=(1, len(keys)))


def map_remove(mapping, keys):
    if not isinstance(mapping, MatlabMap):
        raise Unsupported("remove requires a Map")
    identifier = "MATLAB:Containers:Map:NoKeyToRemove"
    for key in cell_spread(keys) if isinstance(keys, Cell) else (keys,):
        if mapping.has_key(key):
            del mapping.entries[mapping.key(key)]
        elif warning_state("query", identifier)["state"] == "on":
            warn("The specified key is not present in this container.", stacklevel=2)


def map_has_key(mapping, keys):
    if not isinstance(mapping, MatlabMap):
        raise Unsupported("isKey requires a Map")
    if isinstance(keys, Cell):
        return np.asarray([mapping.has_key(key) for key in cell_spread(keys)], dtype=bool).reshape(keys.shape, order="F")
    return mapping.has_key(keys)


def index(value, key, *, outputs=1):
    if isinstance(value, DateTimeColumn):
        indices = np.arange(len(value.values))
        return value[indices[subscript(indices, key)]]
    if isinstance(value, MatlabMap):
        return value.lookup(key)
    if isinstance(value, AnonymousFunction):
        return invoke_handle(value, outputs, key)
    if isinstance(value, GraphicsChildren):
        value = value.handles()
    if isinstance(value, NestedFunction):
        return invoke_nested(value, outputs, key)
    if isinstance(value, dict):
        value = StructVector([value])
    if type(value) is str:
        units = char_units(value)
        return char_from_units(units[subscript(units, key)])
    if isinstance(value, Text):
        indices = subscript(np.arange(1), key)
        if isinstance(indices, int):
            return value
        return np.asarray([str(value)])[indices]
    if isinstance(value, Cell):
        return index_cell(value, key)
    if isinstance(value, GraphicsHandle):
        value = GraphicsHandles((value,))
    if isinstance(value, (StructVector, GraphicsHandles)):
        positions = np.arange(len(value))
        offsets = subscript(positions, flatten(key) if isinstance(key, np.ndarray) else key)
        if isinstance(offsets, int):
            return value[offsets]
        selected = [value[i] for i in positions[offsets].ravel(order="F")]
        if isinstance(value, StructVector):
            return StructVector(selected, fields=value.fields,
                                column=value.column or isinstance(key, slice) and key == slice(None))
        return GraphicsHandles(selected, column=value.column or isinstance(key, slice) and key == slice(None))
    # A scalar has no preferred vector orientation. Repeated numeric
    # subscripts reproduce the index shape even for a stored 1-by-1 array.
    if isinstance(value, (Real, complex, np.complexfloating, np.bool_)):
        value = np.asarray([value])
    if isinstance(value, np.ndarray) and value.size == 1:
        data = value.reshape(1)
        result = data[subscript(data, key)]
        if isinstance(result, np.ndarray) and np.asarray(key).dtype.kind == "b":
            return result.reshape((1, 1) if result.size else (0, 0))
        if value.ndim >= 2 and isinstance(result, np.ndarray) and result.ndim == 1:
            return result.reshape(1, -1)
        return Text(result) if isinstance(result, np.str_) else result
    if isinstance(value, np.ndarray) and value.ndim >= 2:
        selected = index(flatten(value), flatten(key) if np.ndim(key) else key)
        if isinstance(selected, np.ndarray):
            indices = np.asarray(key)
            vector_key = indices.ndim < 2 or indices.ndim == 2 and 1 in indices.shape
            if value.ndim == 2 and 1 in value.shape and vector_key:
                return selected.reshape(-1, 1) if value.shape[1] == 1 else selected.reshape(1, -1)
            if indices.dtype.kind == "b":
                return selected.reshape(-1, 1)
            if indices.ndim >= 2:
                return selected.reshape(indices.shape, order="F")
        return selected
    # A compact row indexed by a column vector keeps the source orientation.
    if (isinstance(value, np.ndarray) and value.ndim == 1
            and isinstance(key, np.ndarray) and key.ndim == 2 and 1 in key.shape):
        key = flatten(key)
    selected = value[subscript(value, key)]
    return Text(selected) if isinstance(selected, np.str_) else selected


def index_cell(value, key):
    positions = np.arange(numel(value))
    array_key = np.asarray(key)
    logical_key = array_key.dtype.kind == "b"
    if logical_key:
        offsets = np.flatnonzero(array_key.ravel(order="F"))
        if offsets.size and offsets[-1] >= positions.size:
            raise NumericalError("Logical index outside the available range")
    else:
        validated = subscript(positions, array_key.ravel(order="F") if array_key.ndim else key)
        offsets = np.atleast_1d(positions[validated])
    selected = [cell_index(value, int(offset) + 1) for offset in offsets]
    length = len(selected)
    rows, columns = value.shape
    if isinstance(key, slice):
        shape = (length, 1)
    elif rows == 1 and columns != 1 and (array_key.ndim < 2 or 1 in array_key.shape):
        shape = (1, length)
    elif columns == 1 and rows != 1 and (array_key.ndim < 2 or 1 in array_key.shape):
        shape = (length, 1)
    elif logical_key:
        shape = (0, 0) if not length and value.shape == (1, 1) else (length, 1)
    else:
        shape = array_key.shape if array_key.ndim == 2 else (1, length)
    if not length or 1 in shape:
        return Cell(selected, shape=shape)
    return CellRows([selected[r::shape[0]] for r in range(shape[0])], shape=shape)


def is_append(key, length):
    return isinstance(key, Real) and key == length + 1


def assign_scalar_field(record, key, value):
    # MATLAB permits the first field assignment into an empty numeric,
    # logical or cell array. Nonempty data and string arrays keep their type.
    if (record is MISSING or isinstance(record, Cell) and numel(record) == 0
            or isinstance(record, np.ndarray) and record.size == 0 and record.dtype.kind in "biufc"):
        record = {}
    if not isinstance(record, (dict, GraphicsHandle, RuntimeHandle, InputParser)):
        raise NumericalError("Dot assignment requires a scalar structure or compatible object")
    record[key] = clone(value)
    return record


def indexed_field(parent, field):
    return parent.get(field, MISSING) if isinstance(parent, dict) else parent[field]


def indexed_values(value, replacement):
    """Numeric indexed assignment converts to the existing array class."""
    data = np.asarray(replacement)
    if data.dtype == value.dtype:
        return value.dtype, data
    if value.dtype.kind in "fc" and data.dtype.kind in "biufc":
        dtype = np.result_type(value.dtype, np.complex64) if data.dtype.kind == "c" else value.dtype
        return dtype, data
    if (value.dtype.kind == "b" or value.dtype in NUMERIC_DTYPES.values()) and data.dtype.kind in "biufc":
        return value.dtype, np.asarray(cast_like(data, value))
    return np.result_type(value.dtype, data.dtype), data


def assignment_scalar(value):
    """Normalize MATLAB scalars without choosing the axis of growth."""
    if isinstance(value, (Complex, np.bool_)):
        return np.asarray(value, dtype=float if type(value) is int else None)
    if isinstance(value, np.ndarray) and value.shape in ((), (1, 1)) and value.dtype.kind in "biufc":
        return value
    return None


def assign_index(value, key, replacement):
    # A numeric scalar grows along the row with a single subscript.
    source = assignment_scalar(value)
    if source is not None:
        updated = assign_index(source.reshape(1), key, replacement)
        return updated[0] if updated.size == 1 else updated.reshape(1, -1)
    if value is MISSING and isinstance(replacement, dict):
        value = StructVector(({k: np.empty((0, 0)) for k in replacement} for _ in range(int(key)-1)))
    if isinstance(value, MatlabMap):
        value.store(key, replacement)
        return value
    if value is MISSING:
        dtype = np.asarray(replacement).dtype
        if dtype.kind not in "biufc":
            raise Unsupported("Uninitialized indexed assignment requires numeric or logical values")
        value = np.empty(0, dtype=dtype)
    if isinstance(value, DataTipRows):
        if not isinstance(replacement, DataTipRow):
            raise Unsupported("DataTipRows require a data tip row")
        if is_append(key, len(value)):
            return DataTipRows((*value, replacement))
        offset = scalar_list_offset(value, key)
        return DataTipRows((*value[:offset], replacement, *value[offset + 1:]))
    if isinstance(value, dict) and not isinstance(value, Table):
        updated = assign_index(StructVector([value]), key, replacement)
        return updated[0] if len(updated) == 1 else updated
    if isinstance(value, Text):
        updated = assign_index(np.asarray([value], dtype=str), key, replacement)
        return Text(updated.item()) if updated.size == 1 else updated
    if type(value) is str:
        units = char_units(value)
        if isinstance(replacement, np.ndarray) and not replacement.size:
            return char_from_units(np.delete(units, np.arange(units.size)[subscript(units, key)]))
        if type(replacement) is not str:
            raise Unsupported("Character assignment requires character text")
        source = char_units(replacement)
        if is_append(key, units.size) and source.size == 1:
            return value + replacement
        indices = subscript(units, key)
        count = np.size(units[indices])
        if source.size not in (1, count):
            raise NumericalError("Character assignment must match the selected length")
        updated = units.copy()
        updated[indices] = source.item() if source.size == 1 else source
        return char_from_units(updated)
    if isinstance(value, GraphicsHandles):
        if isinstance(replacement, np.ndarray) and not replacement.size:
            positions = np.arange(len(value))
            offsets = subscript(positions, flatten(key) if isinstance(key, np.ndarray) else key)
            keep = np.ones(len(value), dtype=bool)
            keep[offsets] = False
            return GraphicsHandles((value[i] for i in positions[keep]), column=value.column)
        if not isinstance(replacement, GraphicsHandle):
            raise Unsupported("Graphics arrays accept scalar staged graphics handles or an empty deletion value")
        updated = GraphicsHandles(value)
        updated[scalar_list_offset(value, key)] = replacement
        return updated
    if isinstance(value, (Cell, StructVector)) and not isinstance(value, CellRows):
        updated = (StructVector(value, fields=value.fields) if isinstance(value, StructVector)
                   else type(value)(value))
        if isinstance(replacement, np.ndarray) and replacement.size == 0:
            offsets = subscript(np.arange(len(value)), key)
            removed = set(np.atleast_1d(np.arange(len(value))[offsets]).tolist())
            remaining = [item for i, item in enumerate(value) if i not in removed]
            if isinstance(value, Cell):
                shape = ((len(remaining), 1) if value.shape[0] > 1
                         else (1, len(remaining)))
                return Cell(remaining, shape=shape)
            return StructVector(remaining, fields=value.fields, column=value.column,
                                empty_square=isinstance(key, slice) and key == slice(None) or value.empty_square)
        if isinstance(value, Cell) and isinstance(replacement, Cell):
            positions = np.arange(len(value))
            offsets = np.atleast_1d(positions[subscript(positions, flatten(key) if np.ndim(key) else key)])
            count = numel(replacement)
            if count not in (1, len(offsets)):
                raise NumericalError("Cell assignment must match the selected element count")
            for number, offset in enumerate(offsets, 1):
                updated[offset] = clone(cell_index(replacement, 1 if count == 1 else number))
            updated.shape = value.shape
            return updated
        if isinstance(value, StructVector) and isinstance(replacement, dict):
            if value.fields and value.fields != tuple(replacement):
                raise NumericalError("Cannot assign a record with different fields")
            if is_append(key, len(value)):
                updated.append(clone(replacement))
            else:
                updated[scalar_list_offset(value, key)] = clone(replacement)
            return updated
        raise Unsupported("Unlinked cell or struct array assignment")
    if isinstance(value, np.ndarray) and value.ndim >= 2:
        if isinstance(replacement, np.ndarray) and replacement.size == 0 and 1 not in value.shape:
            if isinstance(key, np.ndarray) and key.dtype.kind == "b" and not np.any(key):
                return value.copy()
            raise NumericalError("Unable to assign arrays with a different number of elements.",
                                 identifier="MATLAB:matrix:singleSubscriptNumelMismatch")
        updated = assign_index(flatten(value), flatten(key) if np.ndim(key) else key, replacement)
        if updated.size == value.size:
            return updated.reshape(value.shape, order="F")
        if value.ndim > 2 or 1 not in value.shape:
            raise Unsupported("Linear growth requires a vector")
        if value.shape == (1, 1) and updated.size == 0:
            return updated.reshape(1, 0)
        return updated.reshape(-1, 1) if value.shape[1] == 1 else updated.reshape(1, -1)
    if not isinstance(value, np.ndarray) or value.ndim != 1:
        raise Unsupported("Assignment requires an indexed array")
    if isinstance(replacement, np.ndarray) and replacement.size == 0:
        indices = subscript(value, key)
        return np.delete(value, np.arange(len(value))[indices])
    if isinstance(key, Real) and isinstance(replacement, np.ndarray) and replacement.size == 1:
        replacement = replacement.item()
    if is_append(key, len(value)) and np.ndim(replacement) == 0:
        dtype, data = indexed_values(value, replacement)
        return np.concatenate((value, data.reshape(1)), dtype=dtype)
    numeric_key = np.asarray(key)
    if (value.dtype.kind in "biufc" and numeric_key.dtype.kind in "iuf"
            and numeric_key.size and np.any(numeric_key > value.size)):
        if (not np.isfinite(numeric_key).all() or np.any(numeric_key < 1)
                or np.any(numeric_key != np.trunc(numeric_key))):
            raise NumericalError("Vector growth indices must be positive integers.")
        grown = np.zeros(int(numeric_key.max()), dtype=value.dtype)
        grown[:value.size] = value
        value = grown
    # Linear assignment consumes the index and the values in the same
    # column-major order, independently of the shape of the index array.
    indices = subscript(value, flatten(key) if np.ndim(key) > 1 else key)
    if isinstance(replacement, np.ndarray) and replacement.ndim > 1:
        replacement = flatten(replacement)
    if np.size(replacement) not in (1, np.size(value[indices])):
        raise NumericalError("Unable to assign arrays with a different number of elements.",
                             identifier="MATLAB:matrix:singleSubscriptNumelMismatch")
    dtype, data = indexed_values(value, replacement)
    updated = value.astype(dtype, copy=True)
    updated[indices] = data.item() if data.size == 1 else data
    return updated


def colon(first, last, stride=1):
    # MATLAB numeric literals and dimensions are doubles, even when
    # represented by Python ints. A typed scalar bound or step selects
    # the class of the entire row, including a zero-length interval.
    values = tuple(v.flat[0] if isinstance(v, np.ndarray) and v.size == 1 else v
                   for v in (first, last, stride))
    if any(not isinstance(v, Real) or not np.isfinite(v) for v in values):
        raise Unsupported("Range bounds and step must be finite real scalars")
    typed = {v.dtype for v in values if isinstance(v, np.generic)
             and v.dtype in NUMERIC_DTYPES.values() and v.dtype != np.float64}
    if len(typed) > 1:
        raise NumericalError("Range operands must share one non-double class.",
                             identifier="MATLAB:colon:mixedNonDoubleOperands")
    dtype = next(iter(typed), np.dtype(float))
    first, last, stride = (v.item() if isinstance(v, np.generic) else v for v in values)
    integral = all(int(v) == v for v in (first, last, stride))
    if dtype.kind in "iu":
        if not integral:
            raise NumericalError("Integer ranges require whole numbers.",
                                 identifier="MATLAB:colon:scalarDoubleMustBeIntegerValued")
        limits = np.iinfo(dtype)
        if min(first, last) < limits.min or max(first, last) > limits.max:
            raise NumericalError("Range bounds exceed the integer class.", identifier="MATLAB:colon:OutOfRange")
    if stride == 0:
        return np.empty(0, dtype=dtype)
    if integral:
        stop = int(last) + (1 if stride > 0 else -1)
        return np.arange(int(first), stop, int(stride), dtype=dtype)
    quotient = (last - first) / stride
    if quotient < 0:
        return np.empty(0, dtype=dtype)
    closest = round(quotient)
    candidate = first + closest * stride
    tolerance = 2 * np.spacing(dtype.type(max(abs(first), abs(last))))
    reaches_end = closest > 0 and abs(candidate - last) <= tolerance
    steps = closest if reaches_end else int(np.floor(quotient))
    end = last if reaches_end else first + steps * stride
    offsets = np.arange(steps + 1)
    return np.where(2 * offsets <= steps, first + offsets * stride,
                    end - (steps - offsets) * stride).astype(dtype, copy=False)


def concatenate_dimension(dimension, *values):
    axis = np.asarray(dimension)
    if (axis.size != 1 or axis.dtype.kind not in "iuf" or not np.isfinite(axis.item())
            or axis.item() < 1 or int(axis.item()) != axis.item()):
        raise NumericalError("Dimension must be a positive integer scalar.",
                             identifier="MATLAB:catenate:invalidDimension")
    dimension = int(axis.item())
    # Keep the request within the portable rank limit before padding the shapes.
    if dimension > 32:
        raise Unsupported("cat links dimensions up to 32")
    arrays = [np.asarray(value) for value in values]
    if any(array.dtype.kind not in "biufc" for array in arrays):
        raise Unsupported("cat requires dense numeric or logical arrays")
    if not arrays:
        return np.empty((0, 0))
    # [] is neutral. A typed empty page (e.g. 3-by-2-by-0) still has a shape.
    arrays = [item for item in arrays if item.shape != (0, 0)] or arrays[:1]
    # Complex storage changes neither the MATLAB class nor its precision.
    # Logical data joins the numeric class without increasing precision.
    classes = {array.real.dtype for array in arrays if array.dtype.kind != "b"}
    if len(classes) > 1 and not classes <= {np.dtype(int), np.dtype(float)}:
        raise Unsupported("cat requires matching explicit numeric classes")
    # A reduction can retain storage axes of length one. Only the MATLAB
    # shape and the explicitly selected direction determine the result rank.
    shapes = [matlab_shape(array) for array in arrays]
    dimensions = max(2, dimension, *(len(shape) for shape in shapes))
    shaped = [array.reshape((*shape, *((1,) * (dimensions - len(shape)))))
              for array, shape in zip(arrays, shapes, strict=True)]
    try:
        return np.concatenate(shaped, axis=dimension - 1)
    except ValueError as error:
        raise NumericalError("Dimensions of arrays being concatenated are not consistent.",
                             identifier="MATLAB:catenate:dimensionMismatch") from error


GRAPHICS_CLASSES = {
    "figure": "matlab.ui.Figure",
    "axes": "matlab.graphics.axis.Axes",
    "line": "matlab.graphics.chart.primitive.Line",
    "scatter": "matlab.graphics.chart.primitive.Scatter",
    "errorbar": "matlab.graphics.chart.primitive.ErrorBar",
    "area": "matlab.graphics.chart.primitive.Area",
    "bar": "matlab.graphics.chart.primitive.Bar",
    "boxchart": "matlab.graphics.chart.primitive.BoxChart",
    "constantline": "matlab.graphics.chart.decoration.ConstantLine",
    "rectangle": "matlab.graphics.primitive.Rectangle",
    "text": "matlab.graphics.primitive.Text",
    "surface": "matlab.graphics.primitive.Surface",
    "image": "matlab.graphics.primitive.Image",
    "patch": "matlab.graphics.primitive.Patch",
    "legend": "matlab.graphics.illustration.Legend",
    "colorbar": "matlab.graphics.illustration.ColorBar",
    "uipanel": "matlab.ui.container.Panel",
}


def class_of_value(value):
    if isinstance(value, GraphicsAxis) and value.geometry is not None:
        return "matlab.ui.control.UIAxes"
    if isinstance(value, GraphicsLine) and value.kind == "line" and value.primitive_line:
        return "matlab.graphics.primitive.Line"
    if isinstance(value, NumericRuler):
        return "matlab.graphics.axis.decorator.NumericRuler"
    if isinstance(value, GraphicsHandle):
        kind = graphics_type(value)
        if kind in GRAPHICS_CLASSES:
            return GRAPHICS_CLASSES[kind]
        raise Unsupported("class requires a linked graphics handle type")
    return class_of_numeric(value)


def integer_gcd(first, second):
    if not all(isinstance(value, Real) and isfinite(value) and value == int(value)
               and abs(value) <= 2**53 for value in (first, second)):
        raise Unsupported("gcd requires two exactly representable real integer scalars")
    return float(gcd(int(first), int(second)))


def zeros(*arguments):
    dimensions = arguments
    dtype = None
    if len(arguments) >= 3 and isinstance(arguments[-2], str) and arguments[-2] == "like":
        dimensions, dtype = arguments[:-2], np.asarray(arguments[-1]).dtype
    elif len(arguments) >= 2 and isinstance(arguments[-1], str):
        dimensions = arguments[:-1]
        dtype = NUMERIC_DTYPES.get(arguments[-1])
        if dtype is None:
            raise Unsupported("zeros requires a linked numeric class or a like prototype")
    shape = array_dimensions(dimensions)
    if dtype is None and len(shape) == 2 and shape[0] == 1 and shape[1] and all(
            isinstance(value, Real) for value in dimensions) and len(dimensions) <= 2:
        # Unadorned numeric rows use the runtime's compact row representation.
        shape = (shape[1],)
    return np.zeros(shape, dtype=dtype)


def array_dimensions(dimensions):
    dimensions = tuple(n.item() if isinstance(n, np.ndarray) and n.size == 1 else n for n in dimensions)
    if len(dimensions) == 1:
        shape = dimensions[0]
        dimensions = tuple(shape.flat) if isinstance(shape, np.ndarray) else (shape, shape)
    if len(dimensions) < 2 or any(
            not isinstance(n, Real) or not np.isfinite(n) or int(n) != n or n < 0 for n in dimensions):
        raise Unsupported("Array dimensions must be nonnegative integers")
    while len(dimensions) > 2 and dimensions[-1] == 1:
        dimensions = dimensions[:-1]
    return tuple(map(int, dimensions))


def ones(*dimensions):
    if dimensions and isinstance(dimensions[-1], str):
        return np.ones_like(zeros(*dimensions))
    return np.ones(array_dimensions(dimensions))


def for_columns(value):
    if isinstance(value, GraphicsChildren):
        value = value.handles()
    if isinstance(value, GraphicsHandles):
        rows, columns = value.shape
        if rows == 1:
            yield from value
        elif columns:
            yield clone(value)
        return
    if isinstance(value, GraphicsHandle):
        yield value
        return
    if isinstance(value, StructVector):
        if value.column:
            yield clone(value)
        else:
            yield from (clone(record) for record in value)
        return
    if isinstance(value, dict) and not isinstance(value, Table):
        yield clone(value)
        return
    if isinstance(value, Text):
        yield value
        return
    if type(value) is str:
        for unit in char_units(value):
            yield char_from_units(unit)
        return
    if isinstance(value, (Complex, np.bool_)):
        yield value
        return
    if not isinstance(value, np.ndarray) or value.ndim not in (1, 2) or value.dtype.kind not in "bifucU":
        raise Unsupported("for currently requires a numeric, logical, text, struct or graphics handle array")
    rows = np.atleast_2d(value)
    for column in rows.T:
        if column.size == 1:
            yield Text(column[0]) if column.dtype.kind == "U" else column[0]
        else:
            yield column.reshape(-1, 1).copy()


def array_length(value):
    shape = matlab_shape(value)
    return max(shape) if all(shape) else 0


def cross_correlation(first, second, maximum_lag):
    x, y = (vector(np.atleast_1d(value)).astype(float) for value in (first, second))
    if not x.size or not y.size or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise Unsupported("xcorr requires finite nonempty real vectors")
    if (not isinstance(maximum_lag, Real) or not np.isfinite(maximum_lag)
            or maximum_lag < 0 or int(maximum_lag) != maximum_lag):
        raise NumericalError("Maximum correlation lag must be a nonnegative integer.")
    lag = int(maximum_lag)
    lags = np.arange(-lag, lag + 1)
    positions = lags + y.size - 1
    valid = (positions >= 0) & (positions < x.size + y.size - 1)
    correlation = np.zeros(lags.size)
    correlation[valid] = np.correlate(x, y, "full")[positions[valid]]
    if np.ndim(first) == 2 and np.shape(first)[1] == 1:
        correlation = correlation[:, None]
    return correlation, lags


def discretize_values(value, edges):
    data = np.asarray(value)
    bounds = vector(edges)
    if data.dtype.kind not in "biuf" or bounds.size < 2:
        raise Unsupported("discretize requires real numeric data and explicit bin edges")
    if np.isnan(bounds).any() or np.any(bounds[1:] < bounds[:-1]):
        raise NumericalError("Bin edges must be nondecreasing and cannot contain NaN.")
    indices = np.searchsorted(bounds, data, side="right")
    inside = (data >= bounds[0]) & (data <= bounds[-1])
    return np.where(inside, np.minimum(indices, bounds.size - 1), nan)[()]


def accumulate_values(indices, values, shape=None, function=None):
    offsets = vector(np.atleast_1d(indices))
    weights = vector(np.atleast_1d(values))
    if (not np.isfinite(offsets).all() or np.any(offsets < 1)
            or np.any(offsets != np.trunc(offsets))):
        raise NumericalError("Accumulation indices must be positive integers.")
    required = int(offsets.max(initial=0))
    if shape is None or not np.size(shape):
        rows = required
    else:
        dimensions = vector(shape)
        if (dimensions.size != 2 or dimensions[1] != 1 or not np.isfinite(dimensions[0])
                or int(dimensions[0]) != dimensions[0] or dimensions[0] < required):
            raise NumericalError("Accumulation size must be a compatible column shape.")
        rows = int(dimensions[0])
    if weights.size not in (1, offsets.size):
        raise NumericalError("Accumulation values must be scalar or match the index count.")
    if isinstance(function, AnonymousFunction) and function.function in (minimum, maximum):
        # Seed only occupied groups. Empty groups keep the zero of the
        # input class, even when there is no observation at all.
        indices = offsets.astype(np.intp) - 1
        result = np.zeros(rows, dtype=weights.dtype)
        result[indices] = weights
        reduce = np.fmin if function.function is minimum else np.fmax
        reduce.at(result, indices, weights)
        return result[:, None]
    if function is not None:
        groups = [[] for _ in range(rows)]
        for idx, value in zip(offsets, np.broadcast_to(weights, offsets.shape), strict=True):
            groups[int(idx)-1].append(value)
        result = [invoke_anonymous(function, np.asarray(group)[:, None]) if group else Cell([np.empty((0, 0))])
                  for group in groups]
        if all(not group or (not isinstance(v, Cell) and np.size(v) == 1 and np.asarray(v).dtype.kind in "iufb")
               for group, v in zip(groups, result)) and any(groups):
            return np.asarray([np.asarray(v).item() if group else 0 for group, v in zip(groups, result)])[:, None]
        if not all(isinstance(v, Cell) and len(v) == 1 for v in result):
            raise Unsupported("Expected one cell per group")
        return Cell([v[0] for v in result], shape=(rows, 1))
    result = np.zeros((rows, 1))
    np.add.at(result[:, 0], offsets.astype(np.intp) - 1, weights)
    return result


def sort_vector_with_indices(x, dimension_or_direction="ascend", direction=None):
    if isinstance(dimension_or_direction, Real) and not isinstance(dimension_or_direction, (bool, np.bool_)):
        dimension = dimension_or_direction
        if not np.isfinite(dimension) or dimension < 1 or int(dimension) != dimension:
            raise NumericalError("Sort dimension must be a positive integer")
        direction = "ascend" if direction is None else direction
        if direction not in ("ascend", "descend"):
            raise Unsupported("Sort direction must be ascending or descending")
        values = np.asarray(x)
        if values.dtype.kind not in "bifu":
            raise Unsupported("Explicit sort dimensions currently link real numeric and logical arrays")
        shaped = np.atleast_2d(values)
        axis = int(dimension) - 1
        if axis >= shaped.ndim:
            return values.copy(), np.ones(values.shape, dtype=np.intp)
        if direction == "ascend":
            indices = np.argsort(shaped, axis=axis, stable=True)
        else:
            reversed_indices = np.argsort(np.flip(shaped, axis), axis=axis, stable=True)
            indices = shaped.shape[axis] - 1 - np.flip(reversed_indices, axis)
        ordered = np.take_along_axis(shaped, indices, axis=axis)
        return ordered.reshape(values.shape), (indices + 1).reshape(values.shape)
    if direction is not None:
        raise Unsupported("A second sort direction requires an explicit dimension")
    direction = dimension_or_direction
    if isinstance(x, Cell):
        if isinstance(x, CellRows) or not all(type(value) is str for value in x):
            raise Unsupported("Cell sorting requires a vector of character rows")
        values = np.asarray(x, dtype=str)
    elif isinstance(x, Text) or isinstance(x, np.ndarray) and x.dtype.kind == "U":
        data = np.asarray(x)
        if data.ndim > 2 or data.ndim == 2 and data.size and 1 not in data.shape:
            raise Unsupported("String sort requires a vector")
        values = data.ravel(order="F")
    else:
        values = vector(x)
    if direction not in ("ascend", "descend"):
        raise Unsupported("Only an explicit ascending or descending vector sort is linked")
    if direction == "ascend":
        indices = np.argsort(values, stable=True)
    else:
        indices = len(values) - 1 - np.argsort(values[::-1], stable=True)[::-1]
    if isinstance(x, Cell):
        return Cell(values[indices].tolist(), shape=x.shape), (indices + 1).reshape(x.shape)
    return values[indices].reshape(np.shape(x)), (indices + 1).reshape(np.shape(x))


def sort_rows(value, columns=None, *, outputs=1):
    data = np.asarray(value)
    if data.ndim > 2 or data.dtype.kind not in "bifu":
        raise Unsupported("sortrows links real numeric and logical matrices")
    matrix = np.atleast_2d(data)
    keys = np.arange(1, matrix.shape[1] + 1) if columns is None else np.asarray(columns)
    if (keys.ndim > 2 or keys.ndim == 2 and keys.size and 1 not in keys.shape
            or keys.dtype.kind not in "iuf" or not np.isfinite(keys).all()
            or np.any(keys != np.trunc(keys)) or np.any(keys == 0)
            or np.any(np.abs(keys) > matrix.shape[1])):
        raise NumericalError("Sort columns must be signed nonzero in-range integers")
    order = np.arange(matrix.shape[0])
    for key in reversed(keys.astype(np.intp).ravel()):
        column = matrix[order, abs(key) - 1]
        direction = "ascend" if key > 0 else "descend"
        _, permutation = sort_vector_with_indices(column, direction)
        order = order[permutation - 1]
    result = matrix[order].reshape(data.shape)
    return (result, (order + 1)[:, None]) if outputs == 2 else result


def validate_choice(value, options):
    if not isinstance(value, str) or not all(isinstance(option, str) for option in options):
        raise Unsupported("validatestring requires text and a list of text options")
    matches = [option for option in options if option.casefold().startswith(value.casefold())]
    if matches:
        shortest = min(matches, key=len)
        if all(item.casefold().startswith(shortest.casefold()) for item in matches):
            return shortest
    raise NumericalError("Invalid or ambiguous option")


def unique_values(value, order="sorted", *options):
    return unique_with_indices(value, order, *options)[0]


def unique_with_indices(value, order="sorted", *options):
    return unique_groups(value, order, *options)[:2]


def unique_groups(value, order="sorted", *options):
    if order == "rows" or options == ("rows",):
        policy = (options or ("sorted",))[0] if order == "rows" else order
        data = np.asarray(value)
        if (len(options) > 1 or policy not in ("sorted", "stable")
                or data.ndim > 2 or data.dtype.kind not in "bifu" or np.isnan(data).any()):
            raise Unsupported("unique rows links real numeric or logical matrices without NaN")
        matrix = np.atleast_2d(data)
        _, first, groups = np.unique(matrix, axis=0, return_index=True, return_inverse=True)
        if policy == "stable":
            permutation = np.argsort(first)
            groups = np.argsort(permutation)[groups]
            first = first[permutation]
        return matrix[first], (first + 1)[:, None], (groups.reshape(-1, 1) + 1).astype(float)
    if options:
        raise Unsupported("Unlinked unique options")
    if not isinstance(order, str) or order not in ("sorted", "stable"):
        raise Unsupported("unique currently links sorted or stable vector results")
    data = np.asarray(value)
    if (data.ndim > 2 or (data.ndim == 2 and data.size and 1 not in data.shape)
            or data.dtype.kind not in "bifuU"):
        raise Unsupported("unique requires a numeric, logical, or string vector")
    flat = data.ravel(order="F")
    # MATLAB treats separate NaN entries as distinct missing values.
    values, first, groups = np.unique(flat, return_index=True, return_inverse=True, equal_nan=False)
    if order == "stable":
        permutation = np.argsort(first)
        groups = np.argsort(permutation)[groups]
        first = first[permutation]
        values = flat[first]
    if data.ndim == 2:
        values = values.reshape(-1, 1) if data.shape[1] == 1 else values.reshape(1, -1)
    return values, (first + 1)[:, None], (groups.reshape(-1, 1) + 1).astype(float)


def sort_vector(x, dimension_or_direction="ascend", direction=None):
    return sort_vector_with_indices(x, dimension_or_direction, direction)[0]


def diff_values(value, count=1, dimension=None):
    if hasattr(value, "tocsc") and count == 1 and dimension in (None, 1):
        return value[1:, :] - value[:-1, :]
    data = np.asarray(value)
    if data.dtype.kind not in "bifuc" or not isinstance(count, Real) or count < 0 or int(count) != count:
        raise Unsupported("diff requires numeric or logical input and a nonnegative integer count")
    if not data.ndim:
        data = np.atleast_1d(data)
    if dimension is None:
        axis = next((i for i, extent in enumerate(data.shape) if extent != 1), 0)
    elif isinstance(dimension, Real) and 1 <= dimension <= data.ndim and int(dimension) == dimension:
        axis = int(dimension) - 1
    else:
        raise Unsupported("Expected an existing array dimension for diff")
    if data.dtype.kind == "b":
        data = data.astype(float)
    return np.diff(data, n=int(count), axis=axis)


def interp1(x, y, query, mode="linear", outside=None):
    if np.iscomplexobj(y):
        return interp1(x, np.real(y), query, mode, outside) + 1j * interp1(x, np.imag(y), query, mode, outside)
    if np.ndim(y) == 2 and np.shape(y)[1] > 1 and np.shape(y)[0] == np.size(x):
        return np.column_stack([interp1(x, v, query, mode, outside) for v in np.asarray(y).T])
    x, y = vector(x), vector(y)
    outside_nan = isinstance(outside, Real) and np.isnan(outside)
    if mode != "linear" or (outside not in (None, "extrap") and not outside_nan):
        raise Unsupported("Only linear interpolation with NaN fill or extrapolation is linked")
    query = np.asarray(query)
    if query.dtype.kind not in "fiu":
        raise Unsupported("Interpolation requires real numeric query points")
    if len(x) != len(y) or len(x) < 2 or len(np.unique(x)) != len(x):
        raise NumericalError("Interpolation requires corresponding distinct sample points")
    order = np.argsort(x)
    x, y = x[order], y[order]
    values = np.interp(query, x, y, left=nan, right=nan)
    if outside == "extrap":
        for first, second, mask in ((0, 1, query < x[0]), (-1, -2, query > x[-1])):
            slope = (y[second] - y[first]) / (x[second] - x[first])
            values = np.where(mask, y[first] + (query - x[first]) * slope, values)
    return values.item() if query.ndim == 0 and isinstance(values, np.ndarray) else values


def identity_matrix(rows, columns=None):
    if columns is None:
        columns = rows
    if any(not isinstance(n, Real) or not np.isfinite(n) or int(n) != n or n < 0
           for n in (rows, columns)):
        raise Unsupported("eye requires nonnegative integer dimensions")
    return np.eye(int(rows), int(columns))


def euclidean_norm(value, order=2):
    matrix = real_double_matrix(value)
    if order not in (2, "fro"):
        raise Unsupported("norm currently links Euclidean, spectral and Frobenius norms")
    if not matrix.size:
        return 0.
    if order == "fro" or 1 in matrix.shape:
        return float(np.linalg.norm(matrix.ravel()))
    return float(np.linalg.norm(matrix, ord=2))


def determinant(value):
    matrix = real_double_matrix(value)
    if matrix.shape[0] != matrix.shape[1]:
        raise NumericalError("Determinant requires a square matrix")
    return float(np.linalg.det(matrix))


def singular_values(value, mode=None, *, outputs=1):
    matrix = real_double_matrix(value)
    if mode not in (None, "econ", 0):
        raise Unsupported("svd requires the default, econ or zero mode")
    reduced = mode == "econ" or (mode == 0 and matrix.shape[0] > matrix.shape[1])
    if not np.isfinite(matrix).all():
        raise NumericalError("SVD requires finite inputs")
    try:
        if outputs <= 1:
            return np.linalg.svd(matrix, compute_uv=False).reshape(-1, 1)
        left, values, right_transposed = np.linalg.svd(matrix, full_matrices=not reduced)
    except np.linalg.LinAlgError as error:
        raise NumericalError("SVD failed to converge") from error
    diagonal = np.zeros((left.shape[1], right_transposed.shape[0]))
    indices = np.arange(len(values))
    diagonal[indices, indices] = values
    return (left, diagonal, right_transposed.T)[:outputs]


def sample_covariance(value):
    data = real_double_matrix(value)
    if data.size == 0:
        raise Unsupported("Empty covariance input is not linked")
    if 1 in data.shape:
        samples = data.ravel()
        return float(np.var(samples, ddof=int(samples.size > 1)))
    centered = data - np.mean(data, axis=0)
    return (centered.T @ centered) / (data.shape[0] - 1)


def symmetric_matrix_sqrt(value):
    data = np.atleast_2d(value)
    if data.dtype != np.float32:
        data = real_double_matrix(value)
    if (data.ndim != 2 or data.shape[0] != data.shape[1] or not np.all(np.isfinite(data))
            or not np.array_equal(data, data.T)):
        raise Unsupported("A matrix square root requires a finite real symmetric matrix")
    eigenvalues, basis = np.linalg.eigh(data)
    if np.any(eigenvalues < 0):
        raise Unsupported("Matrix square roots with negative eigenvalues are not linked")
    return (basis * np.sqrt(eigenvalues)) @ basis.T


def times(left, right):
    if hasattr(left, "tocsc") or hasattr(right, "tocsc"):
        if np.isscalar(left) or np.isscalar(right):
            return left * right
        return left @ right
    if np.asarray(left).dtype.kind == np.asarray(right).dtype.kind == "b":
        left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if np.size(left) == 1 or np.size(right) == 1:
        return left * right
    # Reductions retain storage axes. MATLAB ignores trailing singleton
    # dimensions for matrix products, while an actual page stays a page.
    left = np.asarray(left).reshape(matlab_shape(left))
    right = np.asarray(right).reshape(matlab_shape(right))
    single = np.asarray(left).dtype == np.float32 and np.asarray(right).dtype == np.float32
    if single or np.iscomplexobj(left) or np.iscomplexobj(right):
        if left.ndim != 2 or right.ndim != 2:
            raise Unsupported("Matrix multiplication requires two matrices")
    else:
        left, right = real_double_matrix(left), real_double_matrix(right)
    if left.shape[1] != right.shape[0]:
        raise NumericalError("Inner matrix dimensions must agree")
    return left @ right


def right_divide(left, right):
    divisor = np.asarray(right)
    if divisor.size == 1:
        return np.divide(left, divisor.item())
    if divisor.dtype == np.float32 and np.asarray(left).dtype == np.float32:
        left, divisor = np.atleast_2d(left, divisor)
        if left.ndim != 2 or divisor.ndim != 2:
            raise Unsupported("Matrix right division requires two matrices")
    else:
        left, divisor = real_double_matrix(left), real_double_matrix(divisor)
    if divisor.shape[0] != divisor.shape[1] or left.shape[1] != divisor.shape[1]:
        raise Unsupported("Matrix right division requires a square divisor with matching columns")
    try:
        return np.linalg.solve(divisor.T, left.T).T
    except np.linalg.LinAlgError as error:
        raise Unsupported("Singular matrix right division is not linked") from error


def dense_division_matrix(value):
    data = np.atleast_2d(value)
    if data.ndim == 2 and data.dtype == np.complex128:
        return data
    return real_double_matrix(data)


def left_divide(left, right):
    if hasattr(left, "tocsc"):
        from scipy.sparse.linalg import splu

        matrix = left.tocsc()
        rhs = real_double_matrix(right)
        rows, columns = matrix.shape
        if (not rows or rows != columns or matrix.dtype != np.float64
                or not np.isfinite(matrix.data).all() or not np.isfinite(rhs).all()):
            raise Unsupported("Sparse left division requires a finite real double square system")
        if rows != rhs.shape[0]:
            raise NumericalError("Matrix left division requires matching row counts")
        try:
            return splu(matrix).solve(rhs)
        except RuntimeError as error:
            raise Unsupported("Singular sparse left division is not linked") from error
    divisor = np.asarray(left)
    if divisor.size == 1:
        return np.divide(right, divisor.item())
    divisor, right = dense_division_matrix(divisor), dense_division_matrix(right)
    rows, columns = divisor.shape
    if rows != right.shape[0]:
        raise NumericalError("Matrix left division requires matching row counts")
    if not columns or rows < columns or not np.isfinite(divisor).all() or not np.isfinite(right).all():
        raise Unsupported("Matrix left division requires finite, nonempty square or tall matrices")
    try:
        if rows == columns:
            return np.linalg.solve(divisor, right)
        solution, _, rank, _ = np.linalg.lstsq(divisor, right, rcond=None)
    except np.linalg.LinAlgError as error:
        raise Unsupported("Matrix left division could not solve the system") from error
    if rank != columns:
        raise Unsupported("Rank-deficient least squares is not linked")
    return solution


def pairwise(op, left, right):
    if op == "subtract" and isinstance(left, np.ndarray) and left.dtype.kind == "U" and type(right) is str:
        return left.view(np.uint32).astype(float) - ord(right)
    if hasattr(left, "tocsc") or hasattr(right, "tocsc"):
        if op == "multiply":
            return left.multiply(right) if hasattr(left, "tocsc") else right.multiply(left)
        if op == "add":
            return left + right
        if op == "subtract":
            return left - right
        if op == "divide":
            return np.divide(left, right.toarray()) if hasattr(right, "tocsc") else left / right
    if isinstance(left, TableColumn) and left.ndim == 1:
        left = np.asarray(left).reshape(-1, 1)
    if isinstance(right, TableColumn) and right.ndim == 1:
        right = np.asarray(right).reshape(-1, 1)
    if op == "add" and (isinstance(left, Text) or isinstance(right, Text)):
        if isinstance(left, (str, Real, np.bool_)) and isinstance(right, (str, Real, np.bool_)):
            return Text(string_array(left) + string_array(right))
        if any(isinstance(value, np.ndarray) and value.dtype.kind == "U" for value in (left, right)):
            return np.char.add(string_array(left), string_array(right))
        raise Unsupported("String addition requires scalar text, numbers, or text arrays")
    if op == "add" and isinstance(left, str) and isinstance(right, str):
        raise Unsupported("Numeric addition of char rows is outside the experiment")
    if (op in ("add", "subtract") and isinstance(left, np.integer)
            and type(left) is type(right) and left.dtype != np.dtype(int)):
        limits = np.iinfo(left.dtype)
        result = int(left) + int(right) if op == "add" else int(left) - int(right)
        return type(left)(max(limits.min, min(limits.max, result)))
    left, right = aligned_operands(left, right)
    # MATLAB arithmetic on two logical arrays counts both operands.
    # NumPy instead treats boolean addition as a logical union.
    if (op in ("add", "subtract", "multiply")
            and np.asarray(left).dtype.kind == np.asarray(right).dtype.kind == "b"):
        return getattr(np, op)(left, right, dtype=float)
    if op == "divide":
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.divide(left, right)
    return getattr(np, op)(left, right)


def row(values):
    if values and all(isinstance(item, (GraphicsHandle, GraphicsHandles, GraphicsChildren)) for item in values):
        parts = [item.handles() if isinstance(item, GraphicsChildren) else item for item in values]
        if len(parts) == 1 and isinstance(parts[0], GraphicsHandles):
            return GraphicsHandles(parts[0])
        if any(isinstance(part, GraphicsHandles) and len(part) > 1 and part.column for part in parts):
            raise Unsupported("Horizontal graphics concatenation currently links row vectors")
        return GraphicsHandles(chain.from_iterable(part if isinstance(part, GraphicsHandles) else (part,)
                                                  for part in parts), column=False)
    if any(isinstance(item, Cell) for item in values):
        # Unfilled positions in an expanded cell list contribute numeric [].
        # They do not turn a row of cells into an array of Python objects.
        values = [item for item in values if not (
            isinstance(item, np.ndarray) and item.dtype.kind in "biufc" and not item.size)]
    if values and all(isinstance(item, Cell) for item in values):
        nonempty = any(all(item.shape) for item in values)
        parts = [item for item in values if all(item.shape) or not nonempty and item.shape != (0, 0)]
        if not parts:
            return Cell()
        height = parts[0].shape[0]
        if any(item.shape[0] != height for item in parts):
            raise NumericalError("Cell array row counts must match.",
                                 identifier="MATLAB:catenate:dimensionMismatch")
        width = sum(item.shape[1] for item in parts)
        flat = list(chain.from_iterable(cell_spread(item) for item in parts))
        if height <= 1 or width <= 1:
            return Cell(flat, shape=(height, width))
        rows = [[flat[row + height * col] for col in range(width)] for row in range(height)]
        return CellRows(rows, shape=(height, width))
    if any(isinstance(item, (dict, StructVector)) for item in values):
        records = []
        fields = None
        for item in values:
            if isinstance(item, Table):
                raise Unsupported("Horizontal table concatenation is not linked")
            if isinstance(item, np.ndarray) and not item.size and item.dtype.kind in "biuf":
                continue
            if isinstance(item, dict):
                item = (item,)
            elif not isinstance(item, StructVector):
                raise Unsupported("Structure concatenation requires structure operands")
            elif item.fields:
                if fields is None:
                    fields = item.fields
                elif set(fields) != set(item.fields):
                    raise NumericalError("Structure concatenation requires matching fields",
                                         identifier="MATLAB:catenate:structFieldBad")
            for record in item:
                if fields is None:
                    fields = tuple(record)
                elif set(fields) != set(record):
                    raise NumericalError("Structure concatenation requires matching fields",
                                         identifier="MATLAB:catenate:structFieldBad")
                records.append(record if type(record) is not dict else {name: record[name] for name in fields})
        return StructVector(records, fields=fields)
    if (any(type(item) is str for item in values)
            and all(type(item) is str or (isinstance(item, Real) and isfinite(item)
                                         and int(item) == item and 0 <= item <= 0xffff)
                    for item in values)):
        return "".join(item if type(item) is str else chr(int(item)) for item in values)
    if all(np.ndim(value) == 0 for value in values):
        # MATLAB integer literals are doubles. Preserve explicitly cast classes.
        if all(type(value) in (int, float) for value in values):
            return np.array(values, dtype=float)
        return np.array(values)
    if any(np.ndim(value) > 1 for value in values):
        arrays = [np.atleast_2d(value) for value in values]
        if any(item.ndim > 2 for item in arrays):
            # Horizontal page concatenation shares cat's class and dimension checks.
            return concatenate_dimension(2, *arrays)
        populated = [item for item in arrays if item.size]
        typed = populated or [item for item in arrays if item.shape != (0, 0)] or arrays[:1]
        if any(item.dtype.kind == "c" for item in typed):
            if not all(item.dtype in (np.dtype("float64"), np.dtype("complex128")) for item in typed):
                raise Unsupported("Complex matrix concatenation requires double operands")
        elif not all(item.dtype.kind == "U" for item in typed) and any(
                item.dtype.kind not in "biuf" for item in typed):
            raise Unsupported("Matrix concatenation requires homogeneous text or numeric arrays")
        if not populated:
            shaped = [item.shape for item in arrays if item.shape != (0, 0)]
            if all(height == 0 for height, _ in shaped):
                shape = (0, sum(width for _, width in shaped))
            elif all(width == 0 for _, width in shaped):
                shape = (max(height for height, _ in shaped), 0)
            else:
                shape = (0, 0)
            return np.empty(shape, dtype=np.result_type(*(item.dtype for item in typed)))
        if len({item.shape[0] for item in populated}) != 1:
            raise NumericalError("Matrices must have the same row count for horizontal concatenation.",
                                 identifier="MATLAB:catenate:dimensionMismatch")
        return np.concatenate(populated, axis=1)
    return np.concatenate([np.atleast_1d(value) for value in values])


def concatenate_column_operand(value):
    if isinstance(value, (StructVector, Cell, GraphicsHandles)):
        return value
    return np.asarray(value).reshape(-1, 1)


def column(values):
    if any(isinstance(value, (DateTimeColumn, DateTimeValue, MissingDateTimes)) for value in values):
        return datetime_column(values)
    if values and all(isinstance(value, (GraphicsHandle, GraphicsHandles, GraphicsChildren)) for value in values):
        return vertcat(*values)
    if values and all(isinstance(value, (StructVector, dict)) and not isinstance(value, Table)
                      for value in values):
        records = row(values)
        return StructVector(records, fields=records.fields, column=True)
    if values and all(isinstance(value, Table) for value in values):
        return vertcat(*values)
    if values and all(isinstance(value, Cell) for value in values):
        nonempty = [value for value in values if value.shape != (0, 0)]
        if not nonempty:
            return Cell()
        width = nonempty[0].shape[1]
        if any(value.shape[1] != width for value in nonempty):
            raise NumericalError("Cell row widths must match for vertical concatenation",
                                 identifier="MATLAB:catenate:dimensionMismatch")
        rows = []
        for value in nonempty:
            if isinstance(value, CellRows):
                rows.extend(value)
            elif width == 1:
                rows.extend([item] for item in value)
            elif value.shape[0]:
                rows.append(list(value))
        return cell_literal_rows(rows) if rows and width else Cell(shape=(sum(value.shape[0] for value in nonempty), width))
    return concatenate_rows(values)


def matrix(rows):
    if all(isinstance(value, np.ndarray) and value.ndim <= 2 and value.dtype.kind in "biuf"
           for value in rows):
        try:
            return column(rows)
        except ValueError as error:
            raise NumericalError("Matrices must have the same column count for vertical concatenation.",
                                 identifier="MATLAB:catenate:dimensionMismatch") from error
    return np.stack(rows)


def matlab_shape(value):
    if isinstance(value, GraphicsHandles):
        return value.shape
    return data_shape(value)


def values_equal(first, second, *rest, missing_equal=False):
    return all(_equal_pair(first, other, missing_equal) for other in (second, *rest))


def _equal_pair(left, right, missing_equal):
    if isinstance(left, Table) or isinstance(right, Table):
        raise Unsupported("Table equality is not linked")
    if isinstance(left, StructVector) or isinstance(right, StructVector):
        if not all(isinstance(value, (StructVector, dict)) for value in (left, right)):
            return False
        a, b = (value if isinstance(value, StructVector) else StructVector([value])
                for value in (left, right))
        return (matlab_shape(a) == matlab_shape(b) and set(a.fields) == set(b.fields)
                and all(_equal_pair(x, y, missing_equal) for x, y in zip(a, b, strict=True)))
    if isinstance(left, dict) or isinstance(right, dict):
        return (isinstance(left, dict) and isinstance(right, dict) and left.keys() == right.keys()
                and all(_equal_pair(value, right[key], missing_equal) for key, value in left.items()))
    if isinstance(left, Cell) or isinstance(right, Cell):
        return (isinstance(left, Cell) and isinstance(right, Cell) and left.shape == right.shape
                and all(_equal_pair(a, b, missing_equal)
                        for a, b in zip(cell_spread(left), cell_spread(right), strict=True)))
    handle_types = (GraphicsHandle, GraphicsHandles, GraphicsChildren)
    if isinstance(left, handle_types) or isinstance(right, handle_types):
        if not all(isinstance(value, handle_types) for value in (left, right)):
            return False

        def handles(value):
            if isinstance(value, GraphicsChildren):
                return value.handles()
            return value if isinstance(value, GraphicsHandles) else GraphicsHandles([value])

        first, second = handles(left), handles(right)
        return first.shape == second.shape and all(
            a is b or isinstance(a, GraphicsPlaceholder) and isinstance(b, GraphicsPlaceholder)
            for a, b in zip(first, second, strict=True))
    if left is None or right is None:
        return missing_equal and left is right
    if isinstance(left, str) and isinstance(right, str):
        return left == right

    def array(value):
        if type(value) is str:
            return char_units(value).reshape(matlab_shape(value))
        if not isinstance(value, (np.ndarray, Real, np.bool_, Text)):
            raise Unsupported("Unsupported MATLAB equality operand")
        data = np.asarray(value)
        if data.dtype.kind not in "bifuUO" or (data.dtype.kind == "O" and not all(
                item is None or isinstance(item, str) for item in data.flat)):
            raise Unsupported("Unsupported MATLAB equality array")
        return data.reshape((0, 0) if data.shape == (0,) else matlab_shape(data))

    # A char row compares with a scalar string as text and with numeric arrays
    # as UTF-16 code units. An explicit string array retains its shape.
    if type(left) is str and isinstance(right, np.ndarray) and right.dtype.kind in "UO":
        left = Text(left)
    if type(right) is str and isinstance(left, np.ndarray) and left.dtype.kind in "UO":
        right = Text(right)
    a, b = array(left), array(right)
    if a.shape != b.shape:
        return False
    if a.dtype.kind in "UO" or b.dtype.kind in "UO":
        return (a.dtype.kind in "UO" and b.dtype.kind in "UO"
                and all((missing_equal and x is y) if x is None or y is None else x == y
                        for x, y in zip(a.flat, b.flat, strict=True)))
    if np.result_type(a, b).kind == "f" and (a.dtype.kind in "iu" or b.dtype.kind in "iu"):
        # Avoid rounding an integer before comparing it to a floating-point value.
        return np.array_equal(a.astype(object), b.astype(object))
    return np.array_equal(a, b, equal_nan=missing_equal)


def num_dimensions(value):
    return len(matlab_shape(value))


def is_matrix(value):
    return num_dimensions(value) == 2


def size(value, dimension=None, *more, outputs=1):
    shape = matlab_shape(value)
    if dimension is None:
        if outputs == 1:
            return np.asarray(shape)
        prefix = (*shape[:outputs - 1], *((1,) * max(0, outputs - 1 - len(shape))))
        return (*prefix, int(np.prod(shape[outputs - 1:], dtype=np.intp)))
    # Only an unqualified size collapses trailing dimensions. Explicit
    # indices preserve order and repetitions, including trailing singletons.
    if more:
        if any(np.size(arg) != 1 for arg in (dimension, *more)):
            raise NumericalError("Separate size dimensions must be scalar.")
        dims = [np.asarray(d).item() for d in (dimension, *more)]
    else:
        vector = np.asarray(dimension)
        if vector.ndim > 2 or vector.ndim == 2 and 1 not in vector.shape and vector.shape != (0, 0):
            raise NumericalError("Size dimensions must be a vector.")
        dims = vector.ravel()
    if outputs > 1 and len(dims) != outputs:
        raise NumericalError("Expected one output per dimension.", identifier="MATLAB:size:NumOutNotEqualNumDims")
    if any(not isinstance(d, Real) or not np.isfinite(d) or d < 1 or int(d) != d for d in dims):
        raise NumericalError("Array dimension must be a positive integer.")
    lengths = tuple(shape[int(d) - 1] if d <= len(shape) else 1 for d in dims)
    if outputs > 1:
        return lengths
    return lengths[0] if len(lengths) == 1 else np.asarray(lengths)


def linear_space(first, last, count=100):
    first, last, count = (x.item() if isinstance(x, np.ndarray) and x.size == 1 else x
                          for x in (first, last, count))
    if not all(isinstance(value, Real) for value in (first, last, count)) or not np.isfinite(count):
        raise Unsupported("linspace requires real scalar endpoints and a finite count")
    count = max(0, int(count))
    values = np.array([last], dtype=float) if count == 1 else np.linspace(first, last, count)
    return values.reshape(1, -1)


def integer_limits(name):
    if not isinstance(name, str) or name not in ("int8", "int16", "int32", "int64",
                                                  "uint8", "uint16", "uint32", "uint64"):
        raise Unsupported("Integer bounds require an explicit integer class name")
    return np.iinfo(np.dtype(name))


def integer_max(name):
    limits = integer_limits(name)
    return limits.dtype.type(limits.max)


def integer_min(name):
    limits = integer_limits(name)
    return limits.dtype.type(limits.min)


def reshape(value, *dimensions):
    if len(dimensions) == 1 and isinstance(dimensions[0], np.ndarray):
        dimensions = tuple(dimensions[0].flat)
    if len(dimensions) < 2 or isinstance(value, Cell) and len(dimensions) != 2:
        raise Unsupported("reshape currently supports matrices and numeric tensors")
    shape = []
    for dimension in dimensions:
        if isinstance(dimension, np.ndarray) and dimension.size == 0:
            shape.append(-1)
        elif (isinstance(dimension, Real) and np.isfinite(dimension)
              and 0 <= dimension == int(dimension)):
            shape.append(int(dimension))
        else:
            raise NumericalError("Size arguments must be nonnegative integers.")
    if shape.count(-1) > 1:
        raise NumericalError("Only one dimension can be unspecified.")
    if isinstance(value, Cell):
        values = cell_spread(value)
        data = np.empty(len(values), dtype=object)
        for index, item in enumerate(values):
            data[index] = item
    elif isinstance(value, StructVector) or isinstance(value, dict):
        rows, cols = np.empty(numel(value)).reshape(shape).shape
        if 1 not in (rows, cols):
            raise Unsupported("Expected a structure vector")
        return StructVector([value] if isinstance(value, dict) else value, column=cols == 1,
                            fields=tuple(value) if isinstance(value, dict) else value.fields)
    elif type(value) is str and len(value) != 1:
        data = np.asarray(list(value))
    else:
        data = np.asarray(value)
    if -1 in shape and 0 in shape and not data.size:
        shape[shape.index(-1)] = 0
    try:
        result = data.reshape(tuple(shape), order="F")
    except ValueError as error:
        raise NumericalError("Number of elements must not change.") from error
    if isinstance(value, Cell):
        if 1 in result.shape or not result.size:
            return Cell(result.ravel(order="F"), shape=result.shape)
        return CellRows(result.tolist(), shape=result.shape)
    if isinstance(value, GraphicsHandles):
        if result.ndim != 2 or 1 not in result.shape and result.shape != (0, 0):
            raise Unsupported("reshape links row and column graphics vectors")
        return GraphicsHandles(value, column=result.shape[1] == 1, empty_square=result.shape == (0, 0))
    return result


def flatten(value):
    if isinstance(value, GraphicsChildren):
        value = value.handles()
    if isinstance(value, GraphicsHandles):
        return GraphicsHandles(value, column=True, empty_square=False)
    return np.asarray(value).ravel(order="F")


def linear_column(value):
    if isinstance(value, DateTimeColumn):
        return value
    if isinstance(value, (StructVector, dict)):
        return StructVector([value] if isinstance(value, dict) else value, column=True,
                            fields=tuple(value) if isinstance(value, dict) else value.fields)
    if isinstance(value, Cell):
        items = cell_spread(value)
        return Cell(items, shape=(len(items), 1))
    if type(value) is str:
        return np.array([char_from_units(unit) for unit in char_units(value)], dtype=str)[:, None]
    result = flatten(value)
    return result[:, None] if isinstance(result, np.ndarray) else result


def squeeze_array(value):
    data = np.asarray(value)
    if data.ndim <= 2:
        return clone(value)
    shape = tuple(extent for extent in data.shape if extent != 1)
    return data.reshape((*shape, *((1,) * max(0, 2 - len(shape))))).copy()


def transpose_vector(value, *, conjugate=False):
    if hasattr(value, "tocsc"):
        return value.conjugate().T if conjugate else value.T
    if isinstance(value, Cell):
        height, width = value.shape
        if isinstance(value, CellRows):
            return CellRows(zip(*value, strict=True), shape=(width, height))
        return Cell(value, shape=(width, height))
    data = np.asarray(value)
    if data.ndim > 2 or (data.dtype.kind not in "bifuc" and not (data.dtype.kind == "U" and type(value) is not str)):
        raise Unsupported("Transpose requires a real numeric, logical or string array")
    if conjugate and data.dtype.kind == "c":
        data = data.conj()
        value = data[()] if data.ndim == 0 else data
    return data.reshape(matlab_shape(value)).T if data.ndim else value


def matrix_indices(value, row, column):
    if not isinstance(value, np.ndarray) or value.ndim != 2:
        raise Unsupported("Two indices require a rectangular matrix")
    def offset(key, dimension):
        if isinstance(key, slice) and key == slice(None):
            return key
        # Each Cartesian subscript contributes a single axis in column
        # order, including matrix-shaped, empty and scalar index arrays.
        if isinstance(key, np.ndarray):
            key = key.ravel(order="F")
        return subscript(np.arange(value.shape[dimension]), key)

    rows, columns = offset(row, 0), offset(column, 1)
    if isinstance(rows, np.ndarray) and isinstance(columns, np.ndarray):
        return np.ix_(rows, columns)
    return rows, columns


def index2(value, row, column):
    if hasattr(value, "tocsc"):
        rows, cols = tensor_indices(value.shape, row, column)
        return value.tocsr()[rows.ravel(), :][:, cols.ravel()]
    if isinstance(value, Cell):
        rows, columns = tensor_indices(value.shape, row, column)
        flat = cell_spread(value)
        height = value.shape[0]
        cells = [[flat[r + height * c] for c in columns.flat] for r in rows.flat]
        if not rows.size or not columns.size:
            return Cell(shape=(rows.size, columns.size))
        return cell_literal_rows(cells)
    if isinstance(value, AnonymousFunction):
        return invoke_anonymous(value, row, column)
    if isinstance(value, Table):
        names = tuple(value)
        columns = range(len(names)) if isinstance(column, slice) and column == slice(None) else table_variable_positions(names, column)
        if len(set(columns)) != len(columns):
            raise NumericalError("Table variables must be unique")
        axis = np.arange(table_height(value))
        key = flatten(row) if isinstance(row, np.ndarray) else row
        indices = np.atleast_1d(axis[subscript(axis, key)])
        result = Table()
        for position in columns:
            name = names[position]
            data = value[name]
            result[name] = Cell(clone(data[i]) for i in indices) if isinstance(data, Cell) else data[indices]
        return result
    if isinstance(value, NestedFunction):
        return invoke_nested(value, 1, row, column)
    if isinstance(value, (NearestScattered, RegularInterpolant)):
        return value.evaluate(row, column)
    if isinstance(value, np.ndarray) and value.ndim > 2:
        result = index_tensor(value, row, column)
        if result.size == 1 and isinstance(row, Real) and isinstance(column, Real):
            return result[0, 0]
        return result
    # Repeated row and column subscripts also apply to scalars. Use
    # the usual Cartesian selector so logical masks and bounds agree.
    if isinstance(value, (Real, complex, np.complexfloating, np.bool_)):
        value = np.asarray(value).reshape(1, 1)
    elif isinstance(value, np.ndarray) and value.ndim == 0 and value.dtype.kind in "bifuc":
        value = value.reshape(1, 1)
    elif isinstance(value, np.ndarray) and value.ndim == 1:
        value = value[:, None] if isinstance(value, TableColumn) else value[None, :]
    rows, columns = matrix_indices(value, row, column)
    result = value[rows, columns]
    if isinstance(result, np.str_):
        return Text(result)
    if isinstance(columns, (int, np.integer)) and not isinstance(rows, (int, np.integer)):
        return result.reshape(-1, 1)
    return result


def tensor_indices(shape, *keys):
    positions = []
    for extent, key in zip(shape, keys, strict=True):
        axis = np.arange(extent)
        positions.append(np.ravel(axis[key if isinstance(key, slice) else subscript(axis, key)], order="F"))
    return np.ix_(*positions)


def tensor_view(value, count):
    if isinstance(value, (Real, complex, np.complexfloating, np.bool_)):
        value = np.asarray(float(value) if type(value) is int else value)
    if not isinstance(value, np.ndarray) or value.dtype.kind not in "bifuc":
        raise Unsupported("Tensor indexing requires a numeric or logical array")
    shape = matlab_shape(value)
    if len(shape) < count:
        shape = (*shape, *((1,) * (count - len(shape))))
    else:
        shape = (*shape[:count - 1], prod(shape[count - 1:]))
    return value.reshape(shape, order="F")


def index_tensor(value, *indices):
    if isinstance(value, AnonymousFunction):
        return invoke_anonymous(value, *indices)
    if isinstance(value, NestedFunction):
        return invoke_nested(value, 1, *indices)
    tensor = tensor_view(value, len(indices))
    result = tensor[tensor_indices(tensor.shape, *indices)]
    return result.reshape(matlab_shape(result))


def assign_tensor(value, replacement, *indices):
    tensor = tensor_view(value, len(indices))
    if (len(indices) == 3 and all(isinstance(key, slice) and key == slice(None) for key in indices[:2])
            and isinstance(indices[2], Real) and 0 < indices[2] == int(indices[2])
            and (tensor.size == 0 or indices[2] > tensor.shape[2])):
        rows, columns = tensor.shape[:2] if tensor.size else matlab_shape(replacement)[:2]
        grown = np.zeros((rows, columns, int(indices[2])), dtype=tensor.dtype)
        if tensor.size:
            grown[:, :, :tensor.shape[2]] = tensor
        value = tensor = grown
    keys = tensor_indices(tensor.shape, *indices)
    shape = tuple(key.size for key in keys)
    data = np.asarray(replacement)
    if tensor.dtype.kind in "biu" and data.dtype != tensor.dtype:
        raise Unsupported("Assignment into integer or logical tensors requires matching classes")
    selected_shape = tuple(extent for extent in shape if extent != 1)
    replacement_shape = tuple(extent for extent in data.shape if extent != 1)
    if data.size != 1 and replacement_shape != selected_shape:
        raise NumericalError("The indexed tensor and replacement must have matching nonsingleton dimensions.")
    dtype, data = indexed_values(tensor, data)
    updated = tensor.astype(dtype, copy=True)
    updated[keys] = data.reshape(shape, order="F") if data.size != 1 else data.item()
    return updated.reshape(np.shape(value) or (1, 1), order="F")


def grow_matrix(value, row, column, replacement):
    """Extend at a scalar position or along an entire row or column."""
    shape = list(value.shape)
    across = None
    target = []
    for axis, key in enumerate((row, column)):
        if isinstance(key, slice) and key == slice(None):
            across = axis
            target.append(key)
        elif isinstance(key, Real) and not isinstance(key, bool) and np.isfinite(key) and int(key) == key and key > 0:
            shape[axis] = max(shape[axis], int(key))
            target.append(int(key) - 1)
        else:
            return None
    if tuple(shape) == value.shape:
        return None
    dtype, data = indexed_values(value, replacement)
    # Only [] infers the extent behind a colon from the replacement.
    # A shaped empty (e.g. 2-by-0) retains that extent, including zero.
    if across is not None and value.shape == (0, 0):
        shape[across] = data.size
    count = 1 if across is None else shape[across]
    if data.size != 1 and (data.size != count or not count or sum(d > 1 for d in data.shape) > 1):
        raise NumericalError("Replacement must match the indexed length.", identifier="MATLAB:subsassigndimmismatch")
    result = np.zeros(shape, dtype=dtype)
    result[:value.shape[0], :value.shape[1]] = value
    result[tuple(target)] = data.item() if data.size == 1 else data.ravel(order="F")
    return result


def assign_index2(value, row, column, replacement):
    if hasattr(value, "tocsc") and np.isscalar(replacement) and replacement == 0:
        rows, cols = tensor_indices(value.shape, row, column)
        entries = value.tocoo(copy=True)
        selected = np.isin(entries.row, rows) & np.isin(entries.col, cols)
        entries.data[selected] = 0
        entries.eliminate_zeros()
        return entries.tocsc()
    if isinstance(value, Text):
        value = np.asarray([[value]], dtype=str)
    if isinstance(value, Cell):
        if not isinstance(replacement, Cell):
            raise Unsupported("Parenthesis assignment to a cell array requires a cell array")
        positions = []
        for extent, key in zip(value.shape, (row, column), strict=True):
            indices = np.arange(extent)
            positions.append(indices if isinstance(key, slice) else np.atleast_1d(indices[subscript(indices, key)]))
        rows, columns = positions
        replacements = cell_spread(replacement)
        shape = (len(rows), len(columns))
        if 0 in shape and replacement.shape == (0, 0):
            return clone(value)
        vector_assignment = (1 in shape and 1 in replacement.shape
                             and len(replacements) == len(rows) * len(columns))
        if len(replacements) != 1 and replacement.shape != shape and not vector_assignment:
            raise NumericalError("The sizes of the indexed cells and replacement must match")
        updated = clone(value)
        for index, (r, c) in enumerate((r, c) for c in columns for r in rows):
            item = clone(replacements[0] if len(replacements) == 1 else replacements[index])
            if isinstance(updated, CellRows):
                updated[r][c] = item
            else:
                updated[r + updated.shape[0] * c] = item
        return updated
    if isinstance(value, (dict, StructVector)) and not isinstance(value, Table):
        records = value if isinstance(value, StructVector) else StructVector([value])
        height, width = records.shape
        if not all(isinstance(key, Real) and np.isfinite(key) and key >= 1 and int(key) == key
                   for key in (row, column)):
            raise Unsupported("Structure vector assignment requires positive scalar row and column indices")
        if column == 1 and width <= 1:
            index_value, is_column = int(row), row > 1 or records.column or height == 0 and width == 1
        elif row == 1 and height <= 1:
            index_value, is_column = int(column), False
        else:
            raise Unsupported("Assignment that grows a structure vector into a matrix is not linked")
        if not isinstance(replacement, dict):
            raise Unsupported("Structure vector assignment requires a scalar record")
        if records.fields != tuple(replacement):
            raise NumericalError("Cannot assign a record with different fields")
        updated = StructVector(records, fields=records.fields, column=is_column, empty_square=False)
        while len(updated) < index_value - 1:
            updated.append({name: np.empty((0, 0)) for name in records.fields})
        if index_value > len(updated):
            updated.append(clone(replacement))
        else:
            updated[index_value - 1] = clone(replacement)
        return updated
    if isinstance(value, np.ndarray) and value.ndim > 2:
        return assign_tensor(value, replacement, row, column)
    source = assignment_scalar(value)
    if source is not None:
        value = source.reshape(1, 1)
    elif isinstance(value, np.ndarray) and value.ndim == 1:
        value = value[:, None] if isinstance(value, TableColumn) else value[None, :]
    if isinstance(value, np.ndarray) and value.ndim == 2:
        if value.dtype.kind in "biufc":
            # A(end+1,1) grows a column even when A(end+1) would grow a row.
            extended = grow_matrix(value, row, column, replacement)
            if extended is not None:
                return extended
        elif isinstance(column, Real) and column == 1 and is_append(row, len(value)):
            if value.shape[1] == 1:
                return assign_index(value, row, replacement)
            if value.shape == (1, 0) and value.dtype.kind in "UO" and isinstance(replacement, str):
                return np.array([[None], [replacement]], dtype=object)
    if isinstance(value, np.ndarray) and value.ndim == 2 and isinstance(column, slice) and column == slice(None):
        if isinstance(replacement, np.ndarray) and not replacement.size:
            selected = subscript(np.arange(value.shape[0]), row)
            return np.delete(value, np.arange(value.shape[0])[selected], axis=0)
        if is_append(row, value.shape[0]):
            appended = np.asarray(replacement)
            if appended.shape not in ((value.shape[1],), (1, value.shape[1])):
                raise NumericalError("Appended row must have the same width.")
            dtype, data = indexed_values(value, appended)
            return np.concatenate((value, data.reshape(1, -1)), axis=0, dtype=dtype)
    indices = matrix_indices(value, row, column)
    dtype, data = indexed_values(value, replacement)
    result = value.astype(dtype, copy=True)
    target_shape = result[indices].shape
    if data.size == 1:
        data = data.item()
    elif len(target_shape) == 1 and data.ndim == 2 and 1 in data.shape and data.size == target_shape[0]:
        data = data.ravel(order="F")
    result[indices] = data
    return result


def member_locations(query, reference, option=None):
    if option is not None:
        a, b = np.atleast_2d(query), np.atleast_2d(reference)
        if option != "rows" or any(v.ndim != 2 or v.dtype.kind not in "biuf" for v in (a, b)):
            raise Unsupported("Row membership requires two real numeric matrices")
        if a.shape[1] != b.shape[1]:
            raise NumericalError("Matrices must have equal column counts")
        lookup = {}
        for i, row in enumerate(b, 1):
            lookup.setdefault(tuple(row), i)
        locations = np.asarray([lookup.get(tuple(row), 0) for row in a], dtype=float)[:, None]
        return locations > 0, locations
    if isinstance(query, (GraphicsHandle, GraphicsHandles, GraphicsChildren)) or isinstance(
            reference, (GraphicsHandle, GraphicsHandles, GraphicsChildren)):
        def handles(value):
            if isinstance(value, GraphicsChildren):
                value = value.handles()
            if isinstance(value, GraphicsHandle):
                return (value,), ()
            if isinstance(value, GraphicsHandles):
                return value, value.shape
            if isinstance(value, np.ndarray) and not value.size:
                return (), value.shape
            raise Unsupported("Graphics membership requires staged handles")

        entries, shape = handles(query)
        candidates, _ = handles(reference)
        locations = {}
        for i, item in enumerate(candidates, 1):
            locations.setdefault(id(item), i)
        indices = np.fromiter((locations.get(id(item), 0) for item in entries), dtype=int,
                              count=len(entries)).reshape(shape)
        return indices != 0, indices
    if type(query) is str and type(reference) is str:
        query, reference = char_units(query), char_units(reference)
    query, reference = np.asarray(query), np.asarray(reference)
    if query.ndim > 2 or reference.ndim > 2 or any(data.dtype.kind not in "biufcU" for data in (query, reference)):
        raise Unsupported("ismember currently requires numeric, logical or string arrays up to two dimensions")
    locations = {}
    for i, value in enumerate(reference.ravel(order="F"), 1):
        if value == value:
            locations.setdefault(value, i)
    indices = np.array([locations.get(key, 0) for key in query.flat], dtype=int).reshape(query.shape)
    return indices != 0, indices


def is_member(query, reference, option=None):
    return member_locations(query, reference, option)[0]


def set_difference(first, second, order="sorted"):
    unique = unique_values(first, order)
    values = np.asarray(unique)
    keep = ~is_member(values, second)
    result = values[keep]
    if values.ndim == 2:
        return result.reshape(-1, 1) if values.shape[1] == 1 and values.shape[0] != 1 else result.reshape(1, -1)
    return result


def set_intersection(first, second, order="sorted", *, outputs=1):
    if isinstance(first, dict) and hasattr(first, "intersection") and outputs == 1:
        return first.intersection(second)
    if not isinstance(order, str) or order not in ("sorted", "stable"):
        raise Unsupported("intersect links sorted and stable vector order")
    if not all(isinstance(value, (np.ndarray, Text, Real, np.bool_)) for value in (first, second)):
        raise Unsupported("intersect links numeric, logical and string vectors")
    left, right = np.asarray(first), np.asarray(second)
    if (any(item.ndim > 2 or item.ndim == 2 and item.size and 1 not in item.shape
            or item.dtype.kind not in "bifuU" for item in (left, right))
            or (left.dtype.kind == "U") != (right.dtype.kind == "U")):
        raise Unsupported("intersect requires compatible numeric, logical or string vectors")
    values, first_indices = unique_with_indices(left, order)
    values = np.asarray(values).ravel(order="F")
    keep, second_indices = member_locations(values, right)
    row = all(data.ndim < 2 or data.shape[0] == 1 for data in (left, right))
    result = values[keep].reshape(1, -1) if row else values[keep].reshape(-1, 1)
    if outputs == 1:
        return result
    return (result, first_indices[keep], second_indices[keep, None])[:outputs]


def sind(values):
    angle = np.fmod(values, 360)
    result = np.sin(np.deg2rad(angle))
    return np.where(np.remainder(angle, 180) == 0, 0.0, result)


def cosd(values):
    angle = np.fmod(values, 360)
    result = np.cos(np.deg2rad(angle))
    return np.where(np.remainder(angle, 180) == 90, 0.0, result)


def acosd(values):
    data = np.asarray(values)
    if data.dtype.kind not in "iuf" or np.any(np.abs(data.astype(float)) > 1):
        raise Unsupported("acosd currently requires inputs with real outputs")
    return np.rad2deg(np.arccos(data))


def atan2d(y, x):
    return np.rad2deg(np.arctan2(y, x))



def scalar(value):
    if is_datetime(value):
        return numel(value) == 1
    if value is None or isinstance(value, (Real, np.bool_, Text, AnonymousFunction, NestedFunction, GraphicsHandle)):
        return True
    if type(value) is str:
        return strlength(value) == 1
    return isinstance(value, (np.ndarray, StructVector, Cell, dict, GraphicsHandles)) and not isinstance(value, Table) and numel(value) == 1


def is_logical(value):
    return isinstance(value, (bool, np.bool_)) or isinstance(value, np.ndarray) and value.dtype.kind == "b"


def empty(value):
    if isinstance(value, Table):
        return table_height(value) == 0
    if isinstance(value, dict) or type(value) is str:
        return len(value) == 0
    return numel(value) == 0


def hex2dec(value):
    if isinstance(value, np.ndarray) and value.ndim == 2 and value.dtype.kind == "U":
        return np.array([int("".join(row), 16) for row in value], dtype=float)[:, None]
    if not isinstance(value, str):
        raise Unsupported("Expected one hexadecimal scalar string")
    return int(value, 16)


def is_char(value):
    return type(value) is str


def is_vector(value):
    shape = matlab_shape(value)
    return len(shape) == 2 and 1 in shape


def is_row(value):
    shape = matlab_shape(value)
    return len(shape) == 2 and shape[0] == 1


def is_column(value):
    shape = matlab_shape(value)
    return len(shape) == 2 and shape[1] == 1


def char(value):
    if isinstance(value, np.ndarray) and value.dtype.kind == "U" and value.size == 1:
        value = value.item()
    if isinstance(value, str):
        return str(value)
    if isinstance(value, Real) and int(value) == value and 0 <= value <= 0xffff:
        return chr(int(value))
    if (isinstance(value, np.ndarray) and value.dtype.kind in "iuf"
            and (value.ndim == 1 or (value.ndim == 2 and value.shape[0] == 1))
            and np.all((value >= 0) & (value <= 0xffff) & (value == np.trunc(value)))):
        return value.astype("<u2").tobytes().decode("utf-16-le", errors="surrogatepass")
    raise Unsupported("Expected a row of integer code units or scalar text for char")


def field(value):
    if not isinstance(value, str):
        raise Unsupported("Dynamic field requires one text key")
    return str(value)


def field_values(value, key):
    if isinstance(value, StructVector):
        if key not in value.fields:
            raise NumericalError(f"Unrecognized field name {key!r}")
        return [record[key] for record in value]
    return [value[key]]


def struct_to_cell(value):
    if not isinstance(value, dict) or isinstance(value, Table):
        raise Unsupported("struct2cell requires a scalar structure")
    return Cell((clone(item) for item in value.values()), shape=(len(value), 1))


def fieldnames(value):
    if isinstance(value, StructVector):
        return Cell(value.fields, shape=(len(value.fields), 1))
    if not isinstance(value, dict):
        raise Unsupported("Expected scalar struct for fieldnames")
    return Cell(value, shape=(len(value), 1))


def order_fields(value, order=MISSING, *, outputs=1):
    def structure_fields(record):
        if isinstance(record, StructVector):
            return record.fields
        if isinstance(record, dict) and not isinstance(record, Table):
            return tuple(record)
        raise NumericalError("orderfields requires a structure.", identifier="MATLAB:orderfields:InvalidArg1")

    fields = structure_fields(value)
    positions = {name: index for index, name in enumerate(fields, 1)}
    mismatch = "MATLAB:orderfields:CellStrMismatchFieldnames"
    if order is MISSING:
        keys = sorted(fields)
    elif isinstance(order, (StructVector, dict)) and not isinstance(order, Table):
        keys = structure_fields(order)
        mismatch = "MATLAB:orderfields:StructFieldMismatch"
    elif isinstance(order, Cell):
        keys = cell_spread(order)
    elif isinstance(order, Text) or isinstance(order, np.ndarray) and order.dtype.kind == "U":
        keys = np.asarray(order).ravel(order="F").tolist()
    else:
        vector = np.asarray(order)
        if vector.dtype.kind not in "iuf" or vector.ndim > 2 or (
                vector.ndim == 2 and vector.size and 1 not in vector.shape):
            raise NumericalError("Invalid orderfields selector.", identifier="MATLAB:orderfields:InvalidArg2")
        permutation = vector.ravel(order="F")
        if permutation.size != len(fields):
            raise NumericalError("Permutation must include each field.", identifier="MATLAB:orderfields:InvalidPermLength")
        if (not np.isfinite(permutation).all() or np.any(permutation != np.trunc(permutation))
                or np.any(permutation < 1) or np.any(permutation > len(fields))):
            raise NumericalError("Field permutation contains an invalid index.", identifier="MATLAB:badsubscript")
        if len(set(permutation)) != len(fields):
            raise NumericalError("Field permutation contains a duplicate.", identifier="MATLAB:DuplicateFieldName")
        keys = [fields[int(index) - 1] for index in permutation]
    if (not all(isinstance(name, str) for name in keys) or len(keys) != len(fields)
            or set(keys) != set(fields)):
        raise NumericalError("Field names must match the source structure.", identifier=mismatch)

    def reorder(record):
        return {name: clone(record[name]) for name in keys}

    result = (StructVector((reorder(record) for record in value), fields=keys, column=value.column)
              if isinstance(value, StructVector) else reorder(value))
    return (result, np.asarray([positions[name] for name in keys], dtype=int).reshape(-1, 1)) if outputs == 2 else result


def remove_fields(value, names):
    if isinstance(names, str):
        names = [names]
    elif isinstance(names, Cell):
        names = cell_spread(names)
        if not all(type(name) is str for name in names):
            raise Unsupported("rmfield cell names must be character vectors")
    elif isinstance(names, np.ndarray) and names.dtype.kind == "U" and names.ndim <= 2:
        names = names.ravel(order="F")
    else:
        raise Unsupported("rmfield requires a field name or an array of field names")
    if not all(isinstance(name, str) for name in names):
        raise Unsupported("rmfield requires text field names")
    if isinstance(value, StructVector):
        fields = value.fields
    elif isinstance(value, dict) and not isinstance(value, Table):
        fields = tuple(value)
    else:
        raise Unsupported("rmfield requires a structure")
    remove = set(names)
    for name in names:
        if name not in fields:
            raise NumericalError(f"Unrecognized field name '{name}'.",
                                 identifier="MATLAB:rmfield:InvalidFieldname")
    remaining = tuple(name for name in fields if name not in remove)
    if isinstance(value, StructVector):
        return StructVector(({name: clone(record[name]) for name in remaining} for record in value),
                            fields=remaining)
    return {name: clone(value[name]) for name in remaining}


def isfield(value, key):
    fields = value.fields if isinstance(value, StructVector) else value if isinstance(value, dict) else ()
    if isinstance(key, Cell):
        keys = cell_spread(key)
        if not all(isinstance(item, str) for item in keys):
            raise Unsupported("isfield requires text field names")
        return np.asarray([item in fields for item in keys], dtype=bool).reshape(key.shape, order="F")
    if isinstance(key, np.ndarray) and key.dtype.kind == "U":
        return np.asarray([item in fields for item in key.flat], dtype=bool).reshape(key.shape)
    return isinstance(key, str) and key in fields


def numeric(value):
    return isinstance(value, Real) and not isinstance(value, bool) or isinstance(value, np.ndarray) and value.dtype.kind in "ifu"


_SCAN_FLOAT = re.compile(
    r"\s*([+-]?(?:0x(?:[0-9a-f]+(?:\.[0-9a-f]*)?|\.[0-9a-f]+)(?:p[+-]?[0-9]+)?"
    r"|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?|infinity|inf|nan))",
    re.ASCII | re.IGNORECASE,
)


def scan_float(value, suffix):
    if not isinstance(value, str):
        raise Unsupported("sscanf requires a character vector")
    literal = re.compile("".join(r"\s*" if item.isspace() else re.escape(item)
                                 for item in suffix), re.ASCII)
    values = []
    position = 0
    while match := _SCAN_FLOAT.match(value, position):
        token = match[1]
        parse = float.fromhex if token.lstrip("+-").lower().startswith("0x") else float
        try:
            values.append(parse(token))
        except OverflowError:
            values.append(float("-inf") if token.startswith("-") else float("inf"))
        delimiter = literal.match(value, match.end())
        if delimiter is None:
            break
        position = delimiter.end()
    if not values:
        return np.empty((0, 0))
    if len(values) == 1:
        return values[0]
    return np.asarray(values)[:, None]


def str2double(value):
    if isinstance(value, np.ndarray) and value.dtype.kind == "U":
        return np.fromiter(map(str2double, value.flat), dtype=float, count=value.size).reshape(value.shape)
    if not isinstance(value, str):
        raise Unsupported("Expected scalar text for str2double")
    try:
        return float(value)
    except ValueError:
        return nan


# MATLAB's default trim set leaves significant spaces and NUL untouched.
TRIM_WHITESPACE = ("\t\n\v\f\r\x1c\x1d\x1e\x1f \u1680\u2000\u2001\u2002\u2003\u2004\u2005"
                   "\u2006\u2008\u2009\u200a\u2028\u2029\u205f\u3000")


def strip_text(value, *options):
    operations = {"left": str.lstrip, "right": str.rstrip, "both": str.strip}
    side = "both"
    if options and isinstance(options[0], str) and options[0] in operations:
        side, *options = options
    if options and (len(options) != 1 or not isinstance(options[0], str) or len(char_units(options[0])) != 1):
        raise Unsupported("strip requires a supported side and optional single character")
    operation = operations[side]
    characters = options[0] if options else TRIM_WHITESPACE

    return map_text(value, lambda item: operation(item, characters))


def map_text(value, operation):
    if value is None:
        return None
    if isinstance(value, str):
        result = operation(value)
        return type(value)(result) if result is not None else None
    if isinstance(value, Cell):
        if not all(type(item) is str for item in cell_spread(value)):
            raise Unsupported("Expected a cell array of character rows")
        if isinstance(value, CellRows):
            return CellRows(([operation(item) for item in row] for row in value), shape=value.shape)
        return Cell((operation(item) for item in value), shape=value.shape)
    if isinstance(value, np.ndarray) and (value.dtype.kind == "U" or value.dtype.kind == "O"
            and all(item is None or isinstance(item, str) for item in value.flat)):
        output = [operation(Text(item)) if item is not None else None for item in value.flat]
        return np.array(output, dtype=object if any(item is None for item in output) else str).reshape(value.shape)
    raise Unsupported("Expected character text or a string array")


def extract_after(value, position):
    if isinstance(position, str):
        def extract(item):
            if not position:
                return item
            _, match, suffix = item.partition(position)
            if match:
                return suffix
            return None if isinstance(item, Text) else ""
    elif isinstance(position, Real) and np.isfinite(position) and int(position) == position and position >= 0:
        def extract(item):
            units = char_units(item)
            if position > len(units):
                raise NumericalError("Position exceeds the text length.", identifier="MATLAB:string:PositionOutOfRange")
            return char_from_units(units[int(position):])
    elif isinstance(position, Real):
        raise NumericalError("Position must be a nonnegative integer.",
                             identifier="MATLAB:string:PositionMustBePositiveInteger")
    else:
        raise Unsupported("extractAfter requires a scalar text pattern or position")
    return map_text(value, extract)


def extract_before(value, position):
    if isinstance(position, str):
        def extract(item):
            prefix, match, _ = item.partition(position) if position else ("", True, item)
            return prefix if match else None if isinstance(item, Text) else ""
    elif isinstance(position, Real) and np.isfinite(position) and int(position) == position and position >= 1:
        def extract(item):
            units = char_units(item)
            if position > len(units) + 1:
                raise NumericalError("Position exceeds the text length.", identifier="MATLAB:string:PositionOutOfRange")
            return char_from_units(units[:int(position) - 1])
    elif isinstance(position, Real):
        raise NumericalError("Position must be a positive integer.",
                             identifier="MATLAB:string:PositionMustBePositiveInteger")
    else:
        raise Unsupported("extractBefore requires a scalar text pattern or position")
    return map_text(value, extract)


def extract_between(value, first, last):
    if not all(isinstance(position, Real) and not isinstance(position, bool) for position in (first, last)):
        raise Unsupported("extractBetween links scalar numeric positions")
    if any(not np.isfinite(position) or int(position) != position or position < minimum
           for position, minimum in ((first, 1), (last, 0))):
        raise NumericalError("Numeric position must be a positive integer.",
                             identifier="MATLAB:string:PositionMustBePositiveInteger")

    def extract(item):
        units = char_units(item)
        if first > len(units) + 1 or last > len(units):
            raise NumericalError("Numeric position exceeds the number of characters.",
                                 identifier="MATLAB:string:PositionOutOfRange")
        return char_from_units(units[int(first) - 1:int(last)])

    result = map_text(value, extract)
    return Cell([result]) if type(value) is str else result


def strfind(value, pattern):
    if isinstance(value, str) and isinstance(pattern, str):
        return sequence_matches(value, pattern)
    arrays = np.asarray(value), np.asarray(pattern)
    if any(data.dtype != np.dtype("uint8") or data.ndim > 2
           or (data.ndim == 2 and data.size and data.shape[0] != 1) for data in arrays):
        raise Unsupported("strfind links scalar text and uint8 rows")
    return sequence_matches(*(data.tobytes() for data in arrays))


def sequence_matches(value, pattern):
    matches = []
    offset = value.find(pattern) if pattern else -1
    while offset >= 0:
        matches.append(offset + 1)
        offset = value.find(pattern, offset + 1)
    return np.asarray(matches, dtype=float).reshape(1, -1)


def strtrim(value):
    return strip_text(value)


WARNING_STATES = ContextVar("warning_states", default=None)


def warning_state(action, identifier=None):
    if isinstance(action, dict) and identifier is None and set(action) == {"identifier", "state"}:
        action, identifier = action["state"], action["identifier"]
    if (not isinstance(identifier, str)
            or not re.fullmatch(r"[A-Za-z]\w*(?::[A-Za-z]\w*)+", identifier)
            or action not in ("on", "off", "query")):
        raise Unsupported("warning links per-identifier state changes, queries and restoration")
    states = WARNING_STATES.get() or {}
    previous = {"identifier": identifier, "state": states.get(identifier, "on")}
    if action != "query":
        WARNING_STATES.set({**states, identifier: action})
    return previous


class CleanupScope(ExitStack):
    def __init__(self):
        super().__init__()
        self.actions = {}

    def register(self, slot, action):
        if slot in self.actions or not isinstance(action, AnonymousFunction) or action.arity != 0:
            raise Unsupported("Cleanup requires a new local slot and a zero-input anonymous callback")
        self.actions[slot] = action.function
        self.callback(self.run, slot)

    def run(self, slot):
        action = self.actions.pop(slot, None)
        if action is not None:
            action()


def replace_text(value, old, new):
    if not all(isinstance(item, str) for item in (value, old, new)) or not old:
        raise Unsupported("strrep requires scalar text with a nonempty pattern")
    return type(value)(value.replace(old, new))


def erase_string(value, pattern):
    return replace_string(value, pattern, "")


def replace_string(value, old, new):
    patterns = [old] if isinstance(old, str) else (
        old.ravel(order="F").tolist() if isinstance(old, np.ndarray) and old.dtype.kind == "U" else [])
    if not isinstance(new, str) or not patterns or any(not pattern for pattern in patterns):
        raise Unsupported("replace requires nonempty text patterns and a scalar replacement")
    if len(patterns) == 1:
        return map_text(value, lambda item: item.replace(patterns[0], new))
    matcher = re.compile("|".join(map(re.escape, patterns)))
    return map_text(value, lambda item: matcher.sub(lambda _: new, item))


def sprintf(template, *values):
    values = tuple(chain.from_iterable(
        value.ravel(order="F") if isinstance(value, np.ndarray) and value.dtype.kind in "biuf"
        else (value.item() if isinstance(value, np.ndarray) and value.size == 1 else value,)
        for value in values
    ))
    if template == "%.*f" and len(values) == 2:
        precision, value = values
        if not isinstance(precision, Real) or int(precision) != precision or not 0 <= precision <= 15:
            raise Unsupported("Expected a nonnegative integer format precision through 15")
        values = int(precision), value
    return template % values


def compose(template, *values):
    if not isinstance(template, str):
        raise Unsupported("compose currently requires a scalar format")
    token = re.compile(r"%%|%[-+0 #]*[0-9]*(?:[.][0-9]+)?[difeEgGs]")
    conversions = [match.group()[-1] for match in token.finditer(template) if match.group() != "%%"]
    if (len(values) == 1 and len(conversions) > 1 and isinstance(values[0], np.ndarray)
            and values[0].ndim == 2 and values[0].shape[1] == len(conversions)):
        values = tuple(values[0][:, k:k + 1] for k in range(len(conversions)))
    if "%" in token.sub("", template) or len(conversions) != len(values):
        raise Unsupported("compose requires one supported format conversion per argument")
    escapes = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}
    if re.search(r"\\(?![nrt\\])", template):
        raise Unsupported("compose format contains an unsupported escape")
    format_text = re.sub(r"\\([nrt\\])", lambda match: escapes[match[1]], template)

    def format_row(items):
        for kind, value in zip(conversions, items, strict=True):
            if kind == "s":
                if not isinstance(value, str):
                    raise Unsupported("compose %s requires scalar text")
            elif not isinstance(value, Real) or kind in ("d", "i") and (
                    not np.isfinite(value) or int(value) != value):
                raise Unsupported("compose requires a real scalar or an integer for an integer conversion")
        return sprintf(format_text, *items)

    if len(values) > 1 and any(isinstance(v, np.ndarray) for v in values):
        arrays = np.broadcast_arrays(*values)
        formatted = [format_row(items) for items in zip(*(a.ravel(order="F") for a in arrays), strict=True)]
        if isinstance(template, Text):
            return np.asarray(formatted, dtype=str).reshape(arrays[0].shape, order="F")
        return Cell(formatted, shape=matlab_shape(arrays[0]))
    if len(values) == 1 and isinstance(values[0], np.ndarray):
        array = values[0]
        if array.ndim > 2 or array.ndim == 2 and 1 not in array.shape and array.size:
            raise Unsupported("compose currently links one vector of format arguments")
        formatted = [format_row((item,)) for item in array.ravel(order="F")]
        if isinstance(template, Text):
            return np.asarray(formatted, dtype=str).reshape(array.shape, order="F")
        return Cell(formatted, shape=matlab_shape(array))
    formatted = format_row(values)
    return Text(formatted) if isinstance(template, Text) else Cell([formatted])


def scalar_list_offset(value, key):
    if not isinstance(key, Real) or int(key) != key or not 1 <= key <= len(value):
        raise Unsupported("Expected one in-range scalar index")
    return int(key) - 1


def cell_index(value, key, column=None):
    if isinstance(value, Table):
        if column is None:
            raise Unsupported("Table brace indexing requires a scalar row and column")
        fields = tuple(value)
        name = fields[scalar_list_offset(fields, column)]
        data = value[name]
        if isinstance(key, slice) and key == slice(None):
            if isinstance(data, DateTimeColumn):
                return data
            return data.reshape(-1, 1) if isinstance(data, np.ndarray) else Cell(data, shape=(len(data), 1))
        result = data[scalar_list_offset(data, key)]
        return Text(result) if isinstance(result, np.str_) else result
    if isinstance(value, Text) or isinstance(value, np.ndarray) and value.dtype.kind == "U":
        values = np.atleast_2d(value)
        if column is None:
            flat = values.ravel(order="F")
            return str(flat[scalar_list_offset(flat, key)])
        row = scalar_list_offset(values, key)
        col = scalar_list_offset(range(values.shape[1]), column)
        return str(values[row, col])
    if not isinstance(value, Cell):
        raise Unsupported("Brace indexing requires a Cell")
    if isinstance(value, CellRows):
        width = end_index(value, 2)
        if column is None:
            offset = scalar_list_offset(range(numel(value)), key)
            return value[offset % len(value)][offset // len(value)]
        return value[scalar_list_offset(value, key)][scalar_list_offset(range(width), column)]
    if column is not None:
        if value.shape[0] == 1 and value.shape[1] > 1:
            scalar_list_offset(range(1), key)
            key = column
        elif column != 1:
            raise Unsupported("Only column reads are linked for column cells")
    return value[scalar_list_offset(value, key)]


def assign_cell(value, replacement, key, column=None):
    if not isinstance(value, Cell):
        raise Unsupported("Brace assignment requires a Cell")
    updated = type(value)(value, shape=value.shape)
    if isinstance(value, CellRows):
        if column is None:
            offset = scalar_list_offset(range(numel(value)), key)
            row, column = offset % len(value) + 1, offset // len(value) + 1
        else:
            row = key
        index = scalar_list_offset(value, row)
        row_values = list(value[index])
        row_values[scalar_list_offset(row_values, column)] = clone(replacement)
        updated[index] = row_values
        return updated
    if column is not None:
        if value.shape[0] == 1 and value.shape[1] > 1:
            scalar_list_offset(range(1), key)
            updated[scalar_list_offset(updated, column)] = clone(replacement)
            return updated
        if column != 1:
            raise Unsupported("Only column updates are linked for column cells")
        if value.shape[1] == 0 and is_append(key, value.shape[0]):
            updated.extend(np.array([], dtype=float) for _ in range(value.shape[0]))
        if is_append(key, len(updated)):
            updated.append(clone(replacement))
        else:
            updated[scalar_list_offset(updated, key)] = clone(replacement)
        updated.shape = (len(updated), 1)
    elif is_append(key, len(value)):
        updated.append(clone(replacement))
        updated.shape = (len(updated), 1) if value.shape[0] > 1 else (1, len(updated))
    else:
        updated[scalar_list_offset(value, key)] = clone(replacement)
    return updated


def double(value):
    if isinstance(value, Real) or isinstance(value, np.bool_):
        return float(value)
    if isinstance(value, np.ndarray) and value.dtype.kind in "bifu":
        return value.astype(float, copy=True)
    if type(value) is str:
        encoded = value.encode("utf-16-le", errors="surrogatepass")
        return np.frombuffer(encoded, dtype="<u2").astype(float)
    raise Unsupported("double requires a supported real number, array, or char row")


def isstruct(value):
    return isinstance(value, (dict, StructVector)) and not isinstance(value, Table)


def is_table(value):
    return isinstance(value, Table) and not isinstance(value, Timetable)


def is_string(value):
    return isinstance(value, Text) or isinstance(value, np.ndarray) and value.dtype.kind == "U"


def is_cell(value):
    return isinstance(value, Cell)


def power(base, exponent):
    # Linear indexing and explicit reductions can store a scalar as 1-by-1.
    if isinstance(base, np.ndarray) and base.size == 1:
        base = base.flat[0]
    if isinstance(exponent, np.ndarray) and exponent.size == 1:
        exponent = exponent.flat[0]
    if isinstance(base, np.ndarray) and isinstance(exponent, Real) and exponent == .5:
        if base.ndim != 2 or base.dtype not in (np.float32, np.float64):
            raise Unsupported("The half power requires a floating-point matrix")
        if base.shape[0] != base.shape[1]:
            raise NumericalError("Expected a square matrix.", identifier="MATLAB:mpower:notScalarAndSquareMatrix")
        if isinstance(exponent, np.float32):
            base = base.astype(np.float32, copy=False)
        return symmetric_matrix_sqrt(base)
    if isinstance(base, (complex, np.complexfloating)) and isinstance(exponent, Real):
        if not float(exponent).is_integer() or exponent < 0:
            raise Unsupported("Complex matrix power requires a nonnegative integer exponent")
        dtype = np.complex64 if isinstance(base, np.complex64) or isinstance(exponent, np.float32) else np.complex128
        return dtype(complex(base) ** int(exponent))
    if not isinstance(base, Real) or not isinstance(exponent, Real):
        raise Unsupported("Only scalar powers and real symmetric matrix square roots are linked")
    if base < 0 and not float(exponent).is_integer():
        raise Unsupported("Complex scalar powers are outside the experiment")
    result = float(base) ** float(exponent)
    return np.float32(result) if isinstance(base, np.float32) or isinstance(exponent, np.float32) else result


def count_text(value, pattern):
    if not isinstance(value, str) or not isinstance(pattern, str) or not pattern:
        raise Unsupported("count currently links scalar text with a nonempty literal pattern")
    return value.count(pattern)


def contains_text(value, pattern, *options, IgnoreCase=MISSING):
    if options:
        if len(options) != 2 or options[0] != "IgnoreCase" or IgnoreCase is not MISSING:
            raise Unsupported("contains currently links the logical IgnoreCase option")
        IgnoreCase = options[1]
    if IgnoreCase is not MISSING and not isinstance(IgnoreCase, (bool, np.bool_)):
        raise Unsupported("contains currently links the logical IgnoreCase option")

    def text_array(operand):
        if operand is None or isinstance(operand, str):
            return np.asarray(operand)
        if isinstance(operand, Cell):
            items = cell_spread(operand)
            if all(type(item) is str for item in items):
                return np.asarray(items, dtype=str).reshape(operand.shape, order="F")
        if isinstance(operand, np.ndarray) and (operand.dtype.kind == "U" or operand.dtype.kind == "O"
                and all(item is None or isinstance(item, str) for item in operand.flat)):
            return operand
        raise NumericalError("Input must be a string array, character row, or cell array of character rows.",
                             identifier="MATLAB:string:MustBeCharCellArrayOrString")

    values = text_array(value)
    candidates = text_array(pattern)
    ignore_case = IgnoreCase is not MISSING and IgnoreCase
    needles = tuple(item.casefold() if ignore_case else item for item in candidates.flat if item is not None)

    def matches(item):
        if item is None:
            return False
        text_value = item.casefold() if ignore_case else item
        return any(needle in text_value for needle in needles)

    if values.ndim == 0:
        return matches(values.item())
    return np.fromiter((matches(item) for item in values.flat), dtype=bool, count=values.size).reshape(values.shape)


def ends_with(value, suffix):
    if not isinstance(suffix, str):
        raise Unsupported("endsWith requires one scalar text pattern")
    if isinstance(value, str):
        return value.endswith(suffix)
    if isinstance(value, np.ndarray) and value.dtype.kind == "U" and value.ndim in (1, 2):
        return np.char.endswith(value, suffix)
    raise Unsupported("endsWith requires scalar text or a text array")


def starts_with(value, prefix):
    if not isinstance(prefix, str):
        raise Unsupported("startsWith requires one scalar text pattern")
    if isinstance(value, str):
        return value.startswith(prefix)
    if isinstance(value, np.ndarray) and value.dtype.kind == "U" and value.ndim in (1, 2):
        return np.char.startswith(value, prefix)
    raise Unsupported("startsWith requires scalar text or a text array")


def text_equal(left, right, *, ignore_case=False):
    if any(isinstance(value, np.ndarray) and value.dtype.kind in "biuf" and not value.size
           for value in (left, right)):
        return False

    def text_operands(value):
        if isinstance(value, str):
            return np.asarray(value)
        if isinstance(value, Cell):
            items = cell_spread(value)
            if all(type(item) is str for item in items):
                return np.asarray(items, dtype=str).reshape(value.shape, order="F")
        if isinstance(value, np.ndarray) and value.ndim <= 2 and value.dtype.kind == "U":
            return value
        raise Unsupported("Text comparison requires character, string, or cell text operands")

    a, b = text_operands(left), text_operands(right)
    if a.ndim and b.ndim:
        left_shape = (1, a.size) if a.ndim == 1 else a.shape
        right_shape = (1, b.size) if b.ndim == 1 else b.shape
        if left_shape != right_shape and a.size != 1 and b.size != 1:
            raise NumericalError("Text comparison operands must have the same size or be scalar")
    if ignore_case:
        a, b = np.char.lower(a), np.char.lower(b)
    result = np.equal(a, b)
    return bool(result) if not result.ndim else result


def text_equal_ignore_case(left, right):
    return text_equal(left, right, ignore_case=True)


eps = float(np.finfo(float).eps)


realmin = float(np.finfo(float).tiny)


def logical_reduce(operation, value, dimension=None):
    data = np.asarray(value)
    if data.dtype.kind not in "biuf":
        raise Unsupported("Logical reductions require real numeric or logical values")
    reduce = np.all if operation == "all" else np.any
    if dimension == "all" or dimension is None and (data.ndim <= 1 or data.shape == (0, 0)):
        return bool(reduce(data))
    data = np.atleast_2d(data)
    if dimension is None:
        axis = next((i for i, extent in enumerate(data.shape) if extent != 1), 0)
    elif isinstance(dimension, Real) and np.isfinite(dimension) and dimension >= 1 and int(dimension) == dimension:
        axis = int(dimension) - 1
    else:
        raise Unsupported("Logical reduction requires a positive dimension or all")
    result = reduce(data, axis=axis, keepdims=True) if axis < data.ndim else data.astype(bool)
    return result.item() if result.size == 1 else result


def nan_array(*dimensions):
    return filled_numeric_array(nan, *dimensions)


def inf_array(*dimensions):
    return filled_numeric_array(np.inf, *dimensions)


def filled_numeric_array(value, *dimensions):
    if dimensions and isinstance(dimensions[-1], str) and dimensions[-1] in ("single", "double"):
        return np.full(array_dimensions(dimensions[:-1]), value, dtype=NUMERIC_DTYPES[dimensions[-1]])
    if not dimensions:
        return value
    if len(dimensions) == 1:
        shape = dimensions[0]
        dimensions = tuple(shape.flat) if isinstance(shape, np.ndarray) else (shape, shape)
    if len(dimensions) not in (2, 3) or any(
            not isinstance(n, Real) or not np.isfinite(n) or n < 0 or int(n) != n for n in dimensions):
        raise Unsupported("Expected two or three nonnegative integer dimensions")
    return np.full(tuple(map(int, dimensions)), value)


def make_cell(*dimensions):
    shape = array_dimensions(dimensions or (0, 0))
    if len(shape) != 2:
        raise Unsupported("cell currently links two-dimensional arrays")
    rows, columns = shape

    if rows == 1 or columns == 1:
        return Cell((np.array([], dtype=float) for _ in range(int(rows * columns))),
                    shape=(int(rows), int(columns)))
    return CellRows((Cell(np.array([], dtype=float) for _ in range(int(columns))) for _ in range(int(rows))),
                    shape=(int(rows), int(columns)))


def num_to_cell(value):
    if isinstance(value, StructVector):
        return Cell(value, shape=value.shape)
    if isinstance(value, dict):
        return Cell([value])
    if isinstance(value, GraphicsHandles):
        return Cell(value, shape=value.shape)
    data = np.asarray(value)
    if isinstance(value, TableColumn) and data.ndim == 1:
        data = data[:, None]
    if data.ndim > 2 or data.dtype.kind not in "bifu":
        raise Unsupported("num2cell requires a real numeric or logical array")
    data = np.atleast_2d(data)
    if not data.size or 1 in data.shape:
        return Cell(data.ravel(order="F"), shape=data.shape)
    return CellRows(data.tolist(), shape=data.shape)


def cell_to_matrix(value):
    if not isinstance(value, Cell):
        raise Unsupported("cell2mat requires a cell array")
    blocks = []
    for item in cell_spread(value):
        data = np.asarray(item)
        if data.ndim > 2 or data.dtype.kind not in "biuf" or isinstance(item, Cell):
            raise Unsupported("cell2mat currently links real numeric and logical blocks")
        blocks.append(data.reshape(matlab_shape(item)) if data.shape != (0,) else data.reshape(0, 0))
    dtypes = {block.dtype for block in blocks if block.shape != (0, 0)}
    if len(dtypes) > 1:
        raise Unsupported("cell2mat requires blocks of the same numeric or logical type")
    if not blocks:
        return np.empty((0, 0))
    height = value.shape[0]
    return concatenate_rows([row(blocks[r::height]) for r in range(height)])


def cellstr(values):
    if isinstance(values, str):
        return Cell([str(values)])
    if isinstance(values, np.ndarray) and values.ndim <= 2 and values.dtype.kind == "U":
        data = np.asarray(values)[:, None] if isinstance(values, TableColumn) and values.ndim == 1 else np.atleast_2d(values)
        if not data.size or 1 in data.shape:
            return Cell((str(item) for item in data.ravel(order="F")), shape=data.shape)
        return CellRows(data.tolist(), shape=data.shape)
    if isinstance(values, Cell) and all(type(value) is str for value in cell_spread(values)):
        return clone(values)
    raise Unsupported("cellstr requires character text or an array of text")


def vector_dot(first, second):
    left, right = vector(first), vector(second)
    if left.size != right.size:
        raise NumericalError("Dot product inputs must have the same size.")
    return np.dot(left, right)


def repeat_elements(value, count, columns=None):
    if columns is not None:
        data = np.atleast_2d(value)
        if any(not isinstance(n, Real) or n < 0 or int(n) != n for n in (count, columns)):
            raise NumericalError("Expected nonnegative integer repetition counts")
        return np.repeat(np.repeat(data, int(count), axis=0), int(columns), axis=1)
    data = np.asarray(value)
    if data.dtype.kind not in "biufc":
        raise Unsupported("repelem links a numeric or logical vector")
    shape = matlab_shape(value)
    if len(shape) != 2 or 1 not in shape:
        raise NumericalError("Two-input repelem requires a vector.", identifier="MATLAB:repelem:twoInputNonVector")
    counts = np.asarray(count)
    if np.iscomplexobj(counts):
        raise NumericalError("Repetitions must be real.", identifier="MATLAB:repelem:complexReplications")
    if (counts.dtype.kind not in "biuf" or counts.ndim > 2 or counts.ndim == 2 and 1 not in counts.shape
            or not np.all(np.isfinite(counts) & (counts >= 0) & (np.floor(counts) == counts))):
        raise NumericalError("Expected nonnegative integer repetitions.", identifier="MATLAB:repelem:invalidReplications")
    if counts.size not in (1, data.size):
        raise NumericalError("Supply one count per element.", identifier="MATLAB:repelem:mismatchedReplicationsVector")
    # MATLAB preserves the input vector direction, including a row for a
    # scalar. An empty or entirely real selection drops the complex part.
    result = np.repeat(data.reshape(shape), counts.ravel().astype(np.intp), axis=int(shape[0] == 1))
    return result.real if np.iscomplexobj(result) and not np.any(result.imag) else result


def repeat_cell(values, rows, columns=None, *extra):
    if columns is None and isinstance(rows, np.ndarray):
        dimensions = tuple(rows.flat) if rows.ndim == 1 or rows.ndim == 2 and rows.shape[0] == 1 else ()
    elif columns is None:
        dimensions = (rows, rows)
    else:
        dimensions = (rows, columns, *extra)
    if not dimensions or any(not isinstance(n, Real) or not np.isfinite(n) or int(n) != n for n in dimensions):
        raise NumericalError("Replication factors must be a row vector of integers or integer scalars.",
                             identifier="MATLAB:repmat:invalidReplications")
    repeats = tuple(max(0, int(n)) for n in dimensions)
    if len(repeats) == 1:
        repeats *= 2

    if isinstance(values, (np.ndarray, Complex, np.bool_, Text)):
        data = np.asarray(values)
        if (data.dtype.kind not in "bifucU" and not
                (data.dtype.kind == "O" and all(item is None or isinstance(item, str) for item in data.flat))):
            raise Unsupported("repmat requires a linked numeric, logical or string array")
        shape = matlab_shape(values)
        rank = max(len(shape), len(repeats))
        data = data.reshape((*shape, *((1,) * (rank - len(shape)))))
        return np.tile(data, (*repeats, *((1,) * (rank - len(repeats)))))

    if len(repeats) > 2 and any(count != 1 for count in repeats[2:]):
        raise Unsupported("This repmat value currently links two dimensions")
    rows, columns = repeats[:2]
    if isinstance(values, (dict, StructVector)) and not isinstance(values, Table):
        height, width = matlab_shape(values)
        height, width = height * rows, width * columns
        if height > 1 and width > 1 or (height == 0 and width > 1) or (width == 0 and height > 1):
            raise Unsupported("repmat currently links structure vectors")
        records = values if isinstance(values, StructVector) else (values,)
        fields = values.fields if isinstance(values, StructVector) else values
        return StructVector((clone(record) for _ in range(rows * columns) for record in records),
                            fields=fields, column=width == 1, empty_square=height == width == 0)
    if isinstance(values, str):
        if columns != 1:
            raise Unsupported("Character repetition currently links one column")
        return Cell((values for _ in range(rows)), shape=(rows, 1))
    if isinstance(values, Cell):
        height, width = values.shape
        source = np.empty((height, width), dtype=object, order="F")
        slots = source.ravel(order="F")
        for i, item in enumerate(cell_spread(values)):
            slots[i] = item
        result = np.tile(source, (rows, columns))
        if not result.size or 1 in result.shape:
            return Cell((clone(item) for item in result.ravel(order="F")), shape=result.shape)
        return CellRows(([clone(item) for item in row] for row in result), shape=result.shape)
    raise Unsupported("repmat value type is not linked")


def cell2struct(values, names, dimension):
    if dimension != 2 or not isinstance(values, Cell) or not isinstance(names, Cell):
        raise Unsupported("Expected cell row and field names for cell2struct")
    return dict(zip(names, values, strict=True))


def table(*values, VariableNames=None, Size=None, VariableTypes=None):
    if len(values) == 6 and all(isinstance(key, str) for key in values[::2]):
        options = dict(zip(values[::2], values[1::2], strict=True))
        if set(options) == {"Size", "VariableTypes", "VariableNames"} and all(
                item is None for item in (Size, VariableTypes, VariableNames)):
            return table(**options)
    if Size is not None or VariableTypes is not None:
        shape = np.asarray(Size)
        types = cell_spread(VariableTypes) if isinstance(VariableTypes, Cell) else VariableTypes
        if isinstance(types, np.ndarray) and types.dtype.kind == "U" and (types.ndim == 1 or 1 in types.shape):
            types = types.ravel(order="F").tolist()
        dtypes = {**NUMERIC_DTYPES, "string": np.dtype("U1"), "logical": np.dtype("bool")}
        if (values or VariableNames is None or shape.shape not in ((2,), (1, 2))
                or shape.dtype.kind not in "iuf" or shape.flat[0] != 0
                or not isinstance(types, list) or shape.flat[1] != len(types)
                or not all(isinstance(name, str) and name in dtypes for name in types)):
            raise Unsupported("Typed table allocation requires zero rows and supported named columns")
        return table(*(np.empty(0, dtype=dtypes[name]) for name in types), VariableNames=VariableNames)
    if not values and VariableNames is None:
        return Table()
    if VariableNames is None:
        if len(values) < 3 or not isinstance(values[-2], str) or values[-2] != "VariableNames":
            raise Unsupported("table requires explicit VariableNames")
        values, VariableNames = values[:-2], values[-1]
    names = cell_spread(VariableNames) if isinstance(VariableNames, Cell) else VariableNames
    if isinstance(names, np.ndarray) and names.dtype.kind == "U" and (names.ndim == 1 or 1 in names.shape):
        names = names.ravel(order="F").tolist()
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise Unsupported("table VariableNames requires a text vector")
    columns = tuple(table_column_storage(column) for column in values)
    if len(names) != len(columns) or len(set(names)) != len(names):
        raise Unsupported("Table column names must be distinct and match data")
    if not all(is_table_column(column) for column in columns):
        raise Unsupported("Table columns must be supported vectors")
    if len({len(column) for column in columns}) > 1:
        raise Unsupported("All table columns must have the same row count")
    return Table(zip(names, columns, strict=True))


def seconds(value):
    if isinstance(value, SecondsDuration):
        return value.values.copy()
    data = np.asarray(value)
    if data.dtype.kind not in "iuf" or data.ndim > 2:
        raise Unsupported("seconds requires real numeric values or a duration")
    return SecondsDuration(data.astype(float))


def timetable(times, *values, VariableNames=None):
    if not isinstance(times, SecondsDuration):
        raise Unsupported("timetable requires duration row times")
    data = times.values
    if (data.ndim == 2 and 1 not in data.shape) or not np.isfinite(data).all():
        raise NumericalError("Timetable row times must be a finite duration vector.")
    columns = table(*values, VariableNames=VariableNames)
    if not columns or table_height(columns) != data.size:
        raise NumericalError("Timetable row times must match the number of table rows.")
    return Timetable(data.ravel(order="F").copy(), columns)


def move_table_variables(table, selection, placement, anchor):
    if not isinstance(table, Table) or not isinstance(placement, str) or placement.lower() not in ("before", "after"):
        raise Unsupported("movevars requires a table and a Before or After position")
    names = tuple(table)

    selected, target = table_variable_positions(names, selection), table_variable_positions(names, anchor)
    if len(target) != 1 or len(set(selected)) != len(selected):
        raise NumericalError("movevars requires distinct variables and one placement anchor")
    remaining = [index for index in range(len(names)) if index not in selected]
    stop = target[0] + (placement.lower() == "after")
    insertion = sum(index < stop for index in remaining)
    order = [*remaining[:insertion], *selected, *remaining[insertion:]]
    return Table((names[index], clone(table[names[index]])) for index in order)


def table_width(value):
    return len(value) if isinstance(value, Table) else size(value, 2)


def csv_value(value):
    if isinstance(value, DateTimeValue):
        return datetime_string(value)
    if isinstance(value, MissingDateTimes) and value.shape == (1, 1):
        return "NaT"
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return "1" if value else "0"
    if isinstance(value, Integral):
        return str(value)
    if isinstance(value, Real):
        if np.isnan(value):
            return "NaN"
        if np.isinf(value):
            return "Inf" if value > 0 else "-Inf"
        return format(value, ".15g")
    if value is None:
        return ""
    raise Unsupported("Invalid CSV cell: expected scalar text, logical or real number")


_CSV_REAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?|"
                       r"\.[0-9]+(?:[eE][+-]?[0-9]+)?|Inf|NaN)", re.IGNORECASE)


def read_delimited_rows(path, delimiter, comment_style=None):
    try:
        with open(path, encoding="utf-8-sig", newline="") as stream:
            lines = stream if comment_style is None else dropwhile(
                lambda line: not line.strip() or line.lstrip().startswith(comment_style), stream)
            return [row for row in csv.reader(lines, delimiter=delimiter, strict=True) if row]
    except (OSError, UnicodeError, csv.Error) as error:
        raise NumericalError(str(error)) from error


WORKBOOK_EXTENSIONS = (".xlsx", ".xls")


def workbook_sheet_names(path):
    from workbook_runtime import workbook_sheet_names as sheet_names

    return sheet_names(path)


def read_cells(path, *pairs, **options):
    settings = named_arguments(pairs, options, ("FileType", "Delimiter", "Sheet"))
    if not isinstance(path, str):
        raise Unsupported("readcell requires a scalar file path")
    extension = Path(path).suffix.lower()
    if extension in WORKBOOK_EXTENSIONS:
        if settings["FileType"] not in (MISSING, "spreadsheet") or settings["Delimiter"] is not MISSING:
            raise Unsupported("Workbook readcell does not accept text input options")
        from workbook_runtime import read_workbook_cells

        return read_workbook_cells(path, settings["Sheet"])
    if (extension not in (".csv", ".tsv") or settings["Sheet"] is not MISSING
            or settings["FileType"] not in (MISSING, "text")):
        raise Unsupported("readcell currently links CSV and TSV text cells")
    delimiter = settings["Delimiter"]
    if delimiter is MISSING:
        delimiter = "," if extension == ".csv" else "\t"
    if not isinstance(delimiter, str) or delimiter not in (",", "\t"):
        raise Unsupported("readcell links literal comma and tab delimiters")
    rows = read_delimited_rows(path, delimiter)
    if not rows:
        return Cell()
    width = max(map(len, rows))

    def convert(field):
        value = field.strip(TRIM_WHITESPACE)
        if not value:
            return None
        return float(value) if _CSV_REAL.fullmatch(value) else value

    return cell_literal_rows([[convert(field) for field in row + [""] * (width - len(row))]
                              for row in rows])


def read_csv_table(path, *, TextType="char", VariableNamingRule="modify", FileType="text", CommentStyle=None):
    if (not isinstance(path, str) or Path(path).suffix.lower() != ".csv"
            or TextType not in ("char", "string") or VariableNamingRule not in ("modify", "preserve")
            or FileType != "text" or CommentStyle not in (None, "#")):
        raise Unsupported("Unsupported CSV readtable path or options")
    rows = read_delimited_rows(path, ",", CommentStyle)
    if not rows:
        return Table()
    names, *data = rows
    if (not all(names) or len(names) != len(set(names)) or "Properties" in names
            or any(len(row) != len(names) for row in data)):
        raise Unsupported("readtable requires unique nonempty headers and rectangular CSV records")
    if VariableNamingRule == "modify" and not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", name)
                                                 for name in names):
        raise Unsupported("Default readtable requires MATLAB identifier headers")
    result = Table()
    for index, name in enumerate(names):
        values = [row[index].strip(TRIM_WHITESPACE) for row in data]
        if all(not value or _CSV_REAL.fullmatch(value) for value in values):
            result[name] = np.array([float(value) if value else nan for value in values], dtype=float)
        elif TextType == "char":
            result[name] = Cell(values, shape=(len(values), 1))
        else:
            values = [value or None for value in values]
            result[name] = np.array(values, dtype=object if None in values else str)
    return result


def write_csv_matrix(value, path):
    data = np.asarray(value)
    if (data.ndim > 2 or data.dtype.kind not in "biuf"
            or not isinstance(path, str) or Path(path).suffix.lower() != ".csv"):
        raise Unsupported("writematrix requires real numeric data and a CSV destination")
    _write_csv(path, np.atleast_2d(data), "\r\n")


def write_csv_table(value, path):
    if not isinstance(value, Table) or not isinstance(path, str) or Path(path).suffix.lower() != ".csv":
        raise Unsupported("writetable requires a supported table and a CSV destination")
    _write_csv(path, chain((value.keys(),), zip(*value.values(), strict=True)), "\r\n")


def write_csv_cells(value, path):
    if not isinstance(value, Cell) or not isinstance(path, str) or Path(path).suffix.lower() != ".csv":
        raise Unsupported("writecell requires a supported cell array and a CSV destination")
    if isinstance(value, CellRows):
        rows = iter(value)
    elif value.shape[1] == 1:
        rows = ((item,) for item in value)
    else:
        rows = (value,) if value else ()
    normalized = (
        (None if isinstance(item, np.ndarray) and not item.size else item for item in row)
        for row in rows
    )
    try:
        _write_csv(path, normalized, os.linesep)
    except OSError as error:
        raise NumericalError(str(error)) from error


def _write_csv(path, rows, newline):
    destination = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=destination.parent,
                                delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream, lineterminator=newline)
            for row in rows:
                writer.writerow(csv_value(item) for item in row)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def vertcat(*values):
    if values and all(isinstance(value, (GraphicsHandle, GraphicsHandles, GraphicsChildren)) for value in values):
        parts = [value.handles() if isinstance(value, GraphicsChildren) else value for value in values]
        if len(parts) == 1 and isinstance(parts[0], GraphicsHandles):
            return GraphicsHandles(parts[0])
        if any(isinstance(part, GraphicsHandles) and part.shape[1] > 1 for part in parts):
            raise Unsupported("Vertical graphics concatenation currently links column vectors")
        return GraphicsHandles(chain.from_iterable(part if isinstance(part, GraphicsHandles) else (part,)
                                                  for part in parts))
    if any(isinstance(value, (StructVector, dict)) and not isinstance(value, Table) for value in values):
        return row(values)
    if values and all(isinstance(value, Table) for value in values):
        names = tuple(values[0])
        if any(tuple(value) != names for value in values):
            raise Unsupported("Table concatenation requires the same columns in order")
        return Table((name, np.concatenate([table_column_storage(value[name]) for value in values]))
                     for name in names)
    return concatenate_rows(values)


def concatenate_rows(values):
    arrays = []
    for value in values:
        array = np.atleast_2d(value)
        if isinstance(value, TableColumn) and value.ndim == 1:
            array = array.T
        elif np.shape(value) == (0,):
            array = array.reshape(0, 0)
        arrays.append(array)
    if any(item.ndim > 2 for item in arrays):
        return concatenate_dimension(1, *arrays)
    arrays = [item for item in arrays if item.shape != (0, 0)] or arrays[:1]
    if not arrays:
        return np.empty((0, 0))
    if any(item.shape[1:] != arrays[0].shape[1:] for item in arrays):
        raise NumericalError("Matrices must have the same column count for vertical concatenation.",
                             identifier="MATLAB:catenate:dimensionMismatch")
    return np.concatenate(arrays, axis=0)


name_length_max = 63
MATLAB_KEYWORDS = frozenset({
    "break", "case", "catch", "classdef", "continue", "else", "elseif", "end",
    "for", "function", "global", "if", "otherwise", "parfor", "persistent",
    "return", "spmd", "switch", "try", "while",
})


def is_variable_name(value):
    return (isinstance(value, str) and len(value) <= name_length_max
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", value) is not None and value not in MATLAB_KEYWORDS)


def make_valid_name(value, *pairs, **named):
    options = named_arguments(pairs, named, ("ReplacementStyle",))
    style = options["ReplacementStyle"]
    if style not in (MISSING, "underscore", "delete"):
        raise Unsupported("makeValidName links underscore and delete replacement styles")
    if isinstance(value, Cell):
        if isinstance(value, CellRows):
            raise Unsupported("makeValidName currently links cell vectors")
        return Cell((make_valid_name(item, *pairs, **named) for item in value), shape=value.shape)
    if not isinstance(value, str) or not value.isascii():
        raise Unsupported("makeValidName currently links ASCII names only")
    value = re.sub(r"\s+([a-z])", lambda part: part[1].upper(), value.strip())
    value = re.sub(r"\s", "", value)
    value = re.sub(r"[^a-zA-Z0-9_]", "" if style == "delete" else "_", value)
    if not value or not value[0].isalpha():
        value = "x" + value
    return value[:name_length_max]


def make_unique_strings(values, excluded=None, max_length=name_length_max):
    if (not isinstance(values, Cell) or isinstance(values, CellRows)
            or excluded is not None and not isinstance(excluded, Cell) or max_length != name_length_max
            or not all(type(value) is str for value in values)):
        raise Unsupported("makeUniqueStrings links cell vectors with optional cell exclusions")
    used = set(excluded or ())
    reserved = {value[:max_length] for value in values}
    result = []
    for raw in values:
        base = raw[:max_length]
        name, index = base, 1
        while name in used or (index > 1 and name in reserved):
            suffix = f"_{index}"
            name = base[:max_length-len(suffix)] + suffix
            index += 1
        used.add(name)
        result.append(name)
    return Cell(result, shape=values.shape)


def make_exception(identifier, template, *values):
    if (not isinstance(identifier, str) or not isinstance(template, str)
            or not re.fullmatch(r"[A-Za-z]\w*(?::[A-Za-z]\w*)+", identifier)):
        raise Unsupported("MException requires a qualified identifier and scalar format")
    try:
        message = sprintf(template, *values)
    except (TypeError, ValueError) as error:
        raise Unsupported("Unsupported MException format") from error
    return NumericalError(message, identifier=identifier)


def add_exception_cause(error, cause):
    if not isinstance(error, NumericalError) or not isinstance(cause, NumericalError):
        raise Unsupported("addCause requires two MATLAB exceptions")
    return NumericalError(error.message, identifier=error.identifier, causes=(*error.causes, cause))


def raise_error(message, *values):
    if values and re.fullmatch(r"[A-Za-z]\w*(?::[A-Za-z]\w*)+", message):
        template, *values = values
        raise NumericalError(template % tuple(values) if values else template, identifier=message)
    raise NumericalError(message % values if values else message, identifier="")


def assert_condition(condition, *message):
    if not logical(condition):
        if message:
            raise_error(*message)
        raise NumericalError("Assertion failed.", identifier="MATLAB:assertion:failed")


def rethrow(error):
    if not isinstance(error, NumericalError):
        raise Unsupported("rethrow requires a caught MATLAB exception")
    raise error


def switch_matches(value, case):
    if isinstance(value, np.ndarray) and value.size == 1:
        value = value.item()
    if isinstance(case, Cell):
        return any(switch_matches(value, item) for item in case)
    if isinstance(value, str) and isinstance(case, str):
        return value == case
    if isinstance(value, (Real, np.bool_)) and isinstance(case, (Real, np.bool_)):
        return value == case
    if isinstance(value, str) and isinstance(case, Real) or isinstance(value, Real) and isinstance(case, str):
        return False
    raise Unsupported("Switch requires linked scalar values")

def find(values, count=None, direction="first", *, outputs=1):
    data = np.asarray(values)
    if data.ndim > 2:
        data = data.reshape(matlab_shape(values))
    if isinstance(values, TableColumn) and data.ndim == 1:
        data = data.reshape(-1, 1)
    if data.dtype.kind not in "bifu" or data.ndim > 2:
        raise Unsupported("find requires a real numeric or logical array")
    indices = np.flatnonzero(data.ravel(order="F")) + 1
    if count is not None:
        if not isinstance(count, Real) or not np.isfinite(count) or count < 1 or int(count) != count:
            raise Unsupported("find count must be a positive integer")
        limit = int(count)
        if direction == "first":
            indices = indices[:limit]
        elif direction == "last":
            indices = indices[-limit:]
        else:
            raise Unsupported("find direction must be first or last")
    # MATLAB positions are doubles. Keep integer offsets until the
    # optional third result has gathered the original typed values.
    def orient(selected):
        if selected.size == 1:
            return selected[0]
        if data.ndim == 1:
            return selected
        if not selected.size and data.shape in ((), (1, 1), (0, 0)):
            return selected.reshape(0, 0)
        if data.ndim == 2 and data.shape[0] == 1:
            return selected.reshape(1, -1)
        return selected.reshape(-1, 1)

    if outputs == 1:
        return orient(indices.astype(float))
    height = matlab_shape(data)[0]
    rows, columns = np.empty(0, dtype=np.intp), np.empty(0, dtype=np.intp)
    if indices.size:
        columns, rows = np.divmod(indices - 1, height)
        columns, rows = columns + 1, rows + 1
    result = (orient(rows.astype(float)), orient(columns.astype(float)))
    return (*result, orient(data.ravel(order="F")[indices - 1])) if outputs == 3 else result


def change_text_case(value, upper):
    return map_text(value, str.upper if upper else str.lower)


def lower_text(value):
    return change_text_case(value, False)


def upper_text(value):
    return change_text_case(value, True)


def regex_replace(value, pattern, replacement):
    if not isinstance(pattern, str) or not isinstance(replacement, str):
        raise Unsupported("regexprep requires a scalar pattern and replacement")
    expression = re.compile(pattern)
    return map_text(value, lambda item: expression.sub(replacement, item))


def regex_match(value, pattern, *options):
    if not isinstance(value, str) or not isinstance(pattern, str):
        raise Unsupported("regexp currently links scalar text and char rows")
    if not all(isinstance(option, str) for option in options):
        raise Unsupported("regexp requires scalar text options")
    if len(set(options)) != len(options) or set(options) - {"once", "tokens", "start", "end", "split", "ignorecase"}:
        raise Unsupported("regexp currently supports start, end, tokens, split, once and ignorecase")
    if len(set(options) & {"tokens", "start", "end", "split"}) > 1:
        raise Unsupported("regexp currently links one output kind")
    try:
        pattern = re.compile(pattern, re.DOTALL | (re.IGNORECASE if "ignorecase" in options else 0))
    except re.error as error:
        raise Unsupported("regexp pattern is outside the linked regular-expression dialect") from error
    matches = (match for match in pattern.finditer(value) if match.start() != match.end())
    once = "once" in options
    if once:
        match = next(matches, None)
        matches = () if match is None else (match,)
    if "split" in options:
        parts = []
        start = 0
        for match in matches:
            parts.append(value[start:match.start()])
            start = match.end()
        parts.append(value[start:])
        return np.asarray([parts], dtype=str) if isinstance(value, Text) else Cell(parts)
    if "tokens" not in options:
        starts = [strlength(value[:match.end()]) if "end" in options else strlength(value[:match.start()]) + 1
                  for match in matches]
        if not starts:
            return np.empty((0, 0))
        return starts[0] if once else np.asarray(starts)

    captures = [match.groups(default="") for match in matches]
    if isinstance(value, Text):
        if not captures:
            return empty_strings()
        tokens = [Text(row[0]) if len(row) == 1 else np.asarray(row, dtype=str) for row in captures]
        return tokens[0] if once else Cell(tokens)
    tokens = [Cell(row) for row in captures]
    if once:
        return tokens[0] if tokens else Cell()
    return Cell(tokens)


def isa_value(value, name):
    if not isinstance(name, str):
        raise Unsupported("isa requires one scalar class name")
    if name == "MException":
        return isinstance(value, NumericalError)
    if isinstance(value, GraphicsHandle):
        actual = class_of_value(value)
        return (name == actual or name in ("handle", "matlab.graphics.Graphics")
                or actual == "matlab.ui.control.UIAxes" and name == "matlab.graphics.axis.Axes")
    if name in GRAPHICS_CLASSES.values() or name in ("matlab.ui.control.UIAxes",
                                                     "matlab.graphics.axis.decorator.NumericRuler"):
        return False
    return numeric_class(value, name)


def numeric_class(value, name):
    if not isinstance(name, str):
        raise Unsupported("isa requires one scalar class name")
    if name == "function_handle":
        return isinstance(value, (AnonymousFunction, NestedFunction))
    if name == "containers.Map":
        return isinstance(value, MatlabMap)
    if name == "timer":
        return isinstance(value, TimerHandle)
    data = np.asarray(value)
    if name == "double":
        return is_float(value) and data.dtype not in (np.dtype("float32"), np.dtype("complex64"))
    if name == "single":
        return data.dtype in (np.dtype("float32"), np.dtype("complex64"))
    if name in ("uint8", "uint16", "int16", "logical"):
        return data.dtype == np.dtype("bool" if name == "logical" else name)
    raise Unsupported("isa currently links supported numeric classes")


def flip_rows(value):
    if isinstance(value, GraphicsChildren):
        value = value.handles()
    if isinstance(value, GraphicsHandles):
        return GraphicsHandles(reversed(value) if value.column else value, column=value.column)
    if isinstance(value, Cell):
        raise Unsupported("flipud of cell arrays is not linked")
    data = np.asarray(value)
    if data.dtype.kind not in "biufcU":
        raise Unsupported("flipud requires a numeric, logical, text or staged graphics array")
    return np.flip(data, axis=0).copy() if data.ndim >= 2 else clone(value)


def flip_columns(value):
    if isinstance(value, Cell):
        raise Unsupported("fliplr of cell arrays is not linked")
    data = np.asarray(value)
    if data.dtype.kind not in "biufc":
        raise Unsupported("fliplr requires a numeric or logical array")
    return np.flip(data, axis=min(1, data.ndim - 1)).copy() if data.ndim else clone(value)


def flip_values(value, dimension=None):
    data = np.asarray(value)
    if dimension is not None:
        dim = np.asarray(dimension)
        if (dim.size != 1 or dim.dtype.kind not in "iuf" or not np.isfinite(dim.item())
                or dim.item() < 1 or dim.item() != int(dim.item())):
            raise NumericalError("flip requires a positive integer dimension")
        data = data.reshape(matlab_shape(value))
        axis = int(dim.item()) - 1
        return data.copy() if axis >= data.ndim else np.flip(data, axis=axis).copy()
    if not data.ndim:
        return value
    axis = next((i for i, extent in enumerate(data.shape) if extent != 1), 0)
    return np.flip(data, axis=axis).copy()


@dataclass
class RegularInterpolant:
    grid: np.ndarray

    def evaluate(self, row, column):
        from matlab_numeric import interpolate_grid
        return interpolate_grid(self.grid, column, row, "linear", np.nan)


def regular_interpolant(grid, method, extrapolation):
    if method != "linear" or extrapolation != "none" or np.ndim(grid) != 2:
        raise Unsupported("griddedInterpolant links linear unit grids without extrapolation")
    return RegularInterpolant(np.array(grid, copy=True))


@dataclass
class NearestScattered:
    tree: object
    samples: np.ndarray
    values: np.ndarray

    def evaluate(self, x, y):
        if self.tree is None:
            return np.empty((0, 0))
        x, y = np.asarray(x), np.asarray(y)
        if x.shape != y.shape or not np.isfinite(x).all() or not np.isfinite(y).all():
            raise Unsupported("Nearest scattered queries require matching finite coordinates")
        queries = np.column_stack((x.ravel(), y.ravel()))
        distances, neighbors = self.tree.query(queries, k=2)
        chosen = neighbors[:, 0].copy()
        for i in np.flatnonzero(distances[:, 0] == distances[:, 1]):
            possible = self.tree.query_ball_point(queries[i], np.nextafter(distances[i, 0], np.inf))
            delta = self.samples[possible] - queries[i]
            square = np.sum(delta * delta, axis=1)
            # Equal-distance samples use the last position in the supplied sample order.
            chosen[i] = np.max(np.asarray(possible)[square == square.min()])
        result = self.values[chosen].reshape(x.shape)
        return result.item() if result.ndim == 0 else result


def scattered_nearest(x, y, values, method, extrapolation):
    from scipy.spatial import cKDTree

    if method != "nearest" or extrapolation != "nearest":
        raise Unsupported("scatteredInterpolant currently links only nearest interpolation and extrapolation")
    x, y, values = [np.asarray(part, dtype=float).ravel() for part in (x, y, values)]
    if x.size != y.size or x.size != values.size:
        raise NumericalError("Scattered coordinate and value counts differ.")
    samples = np.column_stack((x, y))
    if (not np.isfinite(samples).all() or not np.isfinite(values).all()
            or np.unique(samples, axis=0).shape[0] != len(samples)):
        raise Unsupported("Scattered coordinates must be finite and unique, with finite values")
    tree = None if len(samples) < 3 or np.linalg.matrix_rank(samples - samples[0]) < 2 else cKDTree(samples)
    return NearestScattered(tree, samples, values)
