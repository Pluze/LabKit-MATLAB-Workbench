"""Shared Qt plotting and prepared viewport updates."""
from dataclasses import dataclass, field, replace
from functools import partial
from itertools import pairwise
from math import ceil, cos, floor, hypot, isfinite, log10, radians, sin
import re
from weakref import ref

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from graphics_colors import DEFAULT_STAGE_LINE_COLORS, GRAPHICS_PALETTE
from graphics_raster import image_pixels, qt_image
from matlab_subset import AxesAnnotation, AxesGuide, AxisInteraction, GraphicsSurface, GraphicsArea, GraphicsAxis, GraphicsAxisLayout, GraphicsBar, GraphicsBoxChart, GraphicsLine, GraphicsPanel, GraphicsPatch, LineAppearance, NumericalError, graphics_tight_bounds, graphics_limits, graphics_get_limits, graphics_tick_labels, guide_values, linear_axis_exponent, linear_ruler_step, padded_plot_bounds, map_colors, tick_aligned_bounds, mapped_raster, is_graphics
from matlab_values import RendererFactory
from workbench import Axis, Unsupported


POINTS_TO_PIXELS = 4 / 3
WEST_LEGEND_INSET = 20


def axis_pen(pen, color):
    result = G.QPen(pen)
    if color is not None:
        result.setColor(G.QColor(0, 0, 0, 0) if color == "none" else G.QColor.fromRgbF(*color))
    return result


def plot_stroke(color, width, style, pixel_width):
    pen = G.QPen(color, width)
    if style == "none":
        pen.setStyle(C.Qt.PenStyle.NoPen)
    elif style != "-":
        # UIAxes hold the pitch constant for thin strokes, then scale it
        # with line width. Qt measures custom dashes in units of pen width.
        if width < 2:
            lengths = {"--": (32 / 3, 16 / 3), ":": (4 / 3, 8 / 3),
                       "-.": (26 / 3, 2, 8 / 3, 8 / 3)}[style]
            # Qt uses at least one device pixel as the dash unit.
            pattern = [length / max(width, pixel_width) for length in lengths]
        else:
            pattern = {"--": (4, 4), ":": (1, 1), "-.": (4, 1, 2, 1)}[style]
        pen.setCapStyle(C.Qt.PenCapStyle.FlatCap)
        pen.setDashPattern(pattern)
    return pen


def coordinates(data):
    if hasattr(data, "tolist"):
        data = data.tolist()
    if not isinstance(data, (list, tuple)):
        raise Unsupported("Expected normalized plot vector")
    if any(v is not None and type(v) not in (float, int) for v in data):
        raise Unsupported("Plot coordinates must be real numbers or gaps")
    return tuple(v if v is not None and isfinite(v) else None for v in data)


@dataclass(frozen=True)
class Line:
    x: tuple
    y: tuple
    bars: tuple = ()
    color: tuple | None = None
    width: float | None = None
    appearance: LineAppearance = LineAppearance()
    visible: bool = True
    cap_size: float = 0
    data_tip_rows: tuple = ()
    right_axis: bool = False

    @classmethod
    def from_vectors(cls, x, y, *, color=None, width=None, appearance=LineAppearance(),
                     visible=True, bars=(), cap_size=0, data_tip_rows=(), right_axis=False):
        x, y = coordinates(x), coordinates(y)
        if len(x) != len(y):
            raise Unsupported("Plot coordinates must be paired")
        if any(len(row.values) != len(x) for row in data_tip_rows):
            raise Unsupported("A data tip row must pair one value with each sample")
        return cls(x, y, bars=bars, color=color, width=width, appearance=appearance,
                   visible=visible, cap_size=cap_size, data_tip_rows=data_tip_rows, right_axis=right_axis)

    def segments(self):
        points = []
        for x, y in zip(self.x, self.y, strict=True):
            if x is None or y is None:
                if points:
                    yield points
                    points = []
            else:
                points.append((x, y))
        if points:
            yield points


@dataclass(frozen=True)
class DataTip:
    trace: int
    sample: int
    x: float
    y: float
    rows: tuple


@dataclass(frozen=True)
class PlotYRuler:
    limits: tuple
    logarithmic: bool
    reversed: bool
    ticks: tuple
    labels: tuple
    title: str
    color: tuple | str | None
    label_size: float | None
    tick_rotation: float = 0.
    label_font: dict = field(default_factory=dict)
    automatic: bool = False


@dataclass(frozen=True)
class PlotSpec:
    title: str
    x_label: str = ""
    y_label: str = ""
    grid: bool = False
    lines: tuple = ()
    line_width: float = 1.25
    legend: tuple = ()
    log_x: bool = False
    log_y: bool = False
    x_domain: tuple | None = None
    marker_size: float = 0
    y_domain: tuple | None = None
    annotations: tuple = ()
    equal_data_units: bool = False
    data_aspect: tuple | None = None
    box_aspect: float | None = None
    guides: tuple = ()
    paint_order: tuple = ()
    raster: G.QImage | None = None
    reverse_y: bool = False
    boxed: bool = True
    axes_visible: bool = True
    colorbar: "PlotColorbar | None" = None
    legend_order: tuple | None = None
    legend_location: str = "best"
    legend_box: bool = True
    legend_orientation: str = "vertical"
    legend_columns: int | None = None
    legend_symbols: tuple = ()
    legend_font_size: float | None = None
    legend_font_name: str = "Helvetica"
    legend_token_size: tuple[float, float] = (30, 18)
    raster_domain: tuple | None = None
    background: tuple | None = None
    x_grid: bool | None = None
    y_grid: bool | None = None
    grid_alpha: float = .15
    minor_grid_alpha: float = .15
    x_minor_grid: bool = False
    y_minor_grid: bool = False
    x_minor_tick: bool | None = None
    y_minor_tick: bool | None = None
    x_minor_ticks: tuple = ()
    y_minor_ticks: tuple = ()
    x_ticks: tuple = ()
    x_tick_labels: tuple = ()
    x_tick_rotation: float = 0.
    y_ticks: tuple = ()
    y_tick_labels: tuple = ()
    y_tick_rotation: float = 0.
    automatic_rulers: tuple = ()
    ruler_exponents: dict = field(default_factory=dict)
    x_axis_location: str = "bottom"
    y_axis_location: str = "left"
    label_sizes: dict = field(default_factory=dict)
    label_fonts: dict = field(default_factory=dict)
    title_alignment: str | None = None
    title_position: tuple | None = None
    label_pixel_offsets: dict = field(default_factory=dict)

    tick_font_name: str | None = None
    tick_font_size: float | None = None
    pixel_fonts: bool = False
    tick_length: float = 0
    tick_direction: str = "in"
    axes_layer: str = "bottom"
    axis_stroke_width: float | None = None
    default_interactivity: bool = True
    interactions: tuple[AxisInteraction, ...] | None = None
    right_y: PlotYRuler | None = None
    x_color: tuple | str | None = None
    y_color: tuple | str | None = None

    def log_y_for(self, line):
        return self.right_y.logarithmic if line.right_axis else self.log_y

    def bars(self, line):
        log_y = self.log_y_for(line)
        for bar in line.bars:
            if any((self.log_x and x <= 0) or (log_y and y <= 0) for x, y in bar):
                continue
            yield [(log10(x) if self.log_x else x, log10(y) if log_y else y)
                   for x, y in bar]

    def segments(self, line):
        log_y = self.log_y_for(line)
        for segment in line.segments():
            visible = []
            for x, y in segment:
                if (self.log_x and x <= 0) or (log_y and y <= 0):
                    if visible:
                        yield visible
                    visible = []
                else:
                    visible.append((log10(x) if self.log_x else x, log10(y) if log_y else y))
            if visible:
                yield visible


@dataclass(frozen=True)
class PlotColorbar:
    ramp: G.QImage
    limits: tuple
    label: str
    location: str
    ticks: tuple | None
    labels: tuple
    font_size: float
    font_name: str
    logarithmic: bool = False

    @property
    def horizontal(self):
        return self.location.startswith(("north", "south"))

    def font(self):
        font = G.QFont(self.font_name)
        font.setPointSizeF(self.font_size)
        return font

    def labels_for_extent(self, extent, metrics):
        if self.ticks is None:
            spacing = max(25, metrics.height() * 1.5) if self.horizontal else max(20, metrics.height() * 1.35)
            count = floor(extent / spacing) if self.horizontal else round(extent / spacing)
            if self.logarithmic:
                ticks = np.geomspace(*self.limits, max(2, min(6, count)))
                labels = tuple(format(value, ".3g") for value in ticks)
            else:
                ticks, labels = automatic_linear_ticks(*self.limits, max(2, min(10, count)))
        else:
            ticks = self.ticks
            labels = tuple(format(value, ".12g") for value in ticks)
        if self.labels:
            labels = tuple(self.labels[index % len(self.labels)] for index in range(len(ticks)))
        return zip(ticks, labels, strict=True)

    def outside_extent(self):
        metrics = G.QFontMetricsF(self.font())
        if self.horizontal:
            return 37 + (metrics.height() + 5 if self.label else 0)
        widest = max((metrics.horizontalAdvance(label) for _, label in self.labels_for_extent(250, metrics)), default=0)
        return 31 + widest + (metrics.height() if self.label else 0)


def automatic_linear_ticks(lower, upper, intervals, *, max_ticks=None, step_margin=.5):
    """Choose rounded linear ruler ticks inside the displayed limits."""
    if not lower < upper or not (isfinite(lower) and isfinite(upper)):
        return (), ()
    # Let a nearly filled viewport use the same major tick spacing as its data.
    step = linear_ruler_step(lower, upper, intervals + step_margin)
    if step == 0:
        ticks = (lower, upper)
    else:
        first = ceil(lower / step - 1e-12)
        last = floor(upper / step + 1e-12)
        if max_ticks is not None and last - first + 1 > max_ticks:
            step = linear_ruler_step(lower, upper, (upper - lower) / step / 1.01)
            first = ceil(lower / step - 1e-12)
            last = floor(upper / step + 1e-12)
        ticks = tuple(index * step for index in range(first, last + 1))
    labels = tuple(format(tick, ".12g") for tick in ticks)
    if len(set(labels)) != len(labels):
        labels = tuple(str(tick) for tick in ticks)
    return ticks, labels


def automatic_log_ticks(lower, upper, intervals):
    """Place decade labels in the same log coordinates as the plotted data."""
    if not (isfinite(lower) and isfinite(upper)) or upper <= lower:
        return (), ()
    stride = max(1, ceil((upper - lower) / intervals))
    start = ceil((lower - 1e-12) / stride) * stride
    end = floor(upper + 1e-12)
    ticks = tuple(range(start, end + 1, stride))
    if ticks:
        superscript = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
        return ticks, tuple("10" + str(value).translate(superscript) for value in ticks)
    if -307 < lower < upper < 308:
        candidates = tuple(decade + log10(k) for decade in range(floor(lower), ceil(upper)) for k in (2, 5))
        ticks = tuple(value for value in candidates if lower <= value <= upper)
        return ticks, tuple(format(10 ** value, ".4g") for value in ticks)
    return (), ()


@dataclass
class PlotView:
    spec: PlotSpec
    revision: object
    viewport: tuple
    size_changed: object = None
    y_limits_changed: object = None
    x_limits_changed: object = None
    right_viewport: tuple | None = None
    default_viewport: tuple | None = None
    instruction: str = ""
    pinned_tips: tuple = ()
    best_legend_layout: tuple | None = None

    @classmethod
    def prepare(cls, previous, spec, revision):
        default = fit(spec)
        x_bounds, y_bounds = default[:2], default[2:]
        right_bounds = spec.right_y.limits if spec.right_y is not None else None
        if previous is not None and previous.revision == revision:
            old_default = previous.default_viewport or fit(previous.spec)
            if previous.spec.log_x == spec.log_x and previous.viewport[:2] != old_default[:2]:
                x_bounds = previous.viewport[:2]
            if previous.spec.log_y == spec.log_y and previous.viewport[2:] != old_default[2:]:
                y_bounds = previous.viewport[2:]
            old_right = previous.spec.right_y
            if (right_bounds is not None and old_right is not None and old_right.logarithmic == spec.right_y.logarithmic
                    and previous.right_viewport is not None and previous.right_viewport != old_right.limits):
                right_bounds = previous.right_viewport
        view = cls(spec, revision, (*x_bounds, *y_bounds), right_viewport=right_bounds, default_viewport=default)
        if previous is not None and previous.revision == revision and view.data_tips_enabled:
            view.pinned_tips = tuple(tip for tip in previous.pinned_tips
                                     if view.tip(tip.trace, tip.sample) == tip)
        return view

    @property
    def pan_enabled(self):
        return self.spec.default_interactivity and AxisInteraction.PAN in (self.spec.interactions or ())

    @property
    def zoom_enabled(self):
        return self.spec.default_interactivity and (self.spec.interactions is None
                                                     or AxisInteraction.ZOOM in self.spec.interactions)

    def pan(self, fraction_x, fraction_y):
        left, right, bottom, top = self.viewport

        def shifted_y(limits, reversed_axis):
            lower, upper = limits
            offset = fraction_y * (upper - lower) * (-1 if reversed_axis else 1)
            return lower + offset, upper + offset

        if self.spec.right_y is not None:
            self.right_viewport = shifted_y(self.right_viewport or self.spec.right_y.limits,
                                            self.spec.right_y.reversed)
        offset_x = -fraction_x * (right - left)
        self.set_limits((left + offset_x, right + offset_x),
                        shifted_y((bottom, top), self.spec.reverse_y))

    def zoom(self, fraction_x, fraction_y, steps, *, mode="both", clamp_image=False):
        left, right, bottom, top = self.viewport
        factor = 1.2 ** max(-10, min(10, -steps))
        image_bounds = None
        if clamp_image and self.spec.raster is not None:
            image_bounds = self.spec.raster_domain or (
                .5, self.spec.raster.width() + .5, .5, self.spec.raster.height() + .5)

        def scaled_limits(limits, fraction, bounds=None):
            lower, upper = limits
            span = upper - lower
            anchor = lower + span * fraction
            if bounds is None:
                return anchor + (lower - anchor) * factor, anchor + (upper - anchor) * factor
            first, last = bounds
            full_span = last - first
            span = min(full_span, max(span * factor, min(10, full_span)))
            lower = min(max(anchor - span * fraction, first), last - span)
            return lower, lower + span

        x_limits = (left, right)
        y_limits = (bottom, top)
        if mode in ("xy", "x", "both"):
            x_limits = scaled_limits(x_limits, fraction_x, image_bounds[:2] if image_bounds else None)
        if mode in ("xy", "y", "left", "both"):
            y_fraction = 1 - fraction_y if self.spec.reverse_y else fraction_y
            y_limits = scaled_limits(y_limits, y_fraction, image_bounds[2:] if image_bounds else None)
        if self.spec.right_y is not None and mode in ("right", "both"):
            ruler = self.spec.right_y
            right_fraction = 1 - fraction_y if ruler.reversed else fraction_y
            self.right_viewport = scaled_limits(self.right_viewport or ruler.limits, right_fraction)
        self.set_limits(x_limits, y_limits)

    def restore_limits(self):
        spec = self.spec
        bounds = spec.raster_domain
        if bounds is None and spec.raster is not None:
            bounds = (.5, spec.raster.width() + .5, .5, spec.raster.height() + .5)
        automatic = replace(spec, x_domain=bounds[:2] if bounds else None,
                            y_domain=bounds[2:] if bounds else None)
        left, right, bottom, top = fit(automatic)
        if spec.right_y is not None:
            values = [y for line in spec.lines if line.right_axis
                      for segment in spec.segments(line) for _, y in segment]
            values.extend(y for line in spec.lines if line.right_axis for arm in spec.bars(line) for _, y in arm)
            guides = guide_values(spec.guides, "y", spec.right_y.logarithmic, "right")
            values.extend(map(log10, guides) if spec.right_y.logarithmic else guides)
            self.right_viewport = automatic_bounds(values, spec.right_y.logarithmic)
        self.set_limits((left, right), (bottom, top))

    def set_limits(self, x_limits, y_limits):
        if self.y_limits_changed is not None:
            y_limits = self.y_limits_changed(y_limits)
        if self.x_limits_changed is not None:
            self.x_limits_changed(x_limits)
        self.viewport = (*x_limits, *y_limits)

    def point_position(self, area, x, y, right_axis=False):
        left, right, bottom, top = self.viewport
        ruler = self.spec.right_y if right_axis else None
        if ruler is not None:
            bottom, top = self.right_viewport or ruler.limits
        fraction = (y - bottom) / (top - bottom)
        reverse_y = ruler.reversed if ruler is not None else self.spec.reverse_y
        if reverse_y:
            fraction = 1 - fraction
        return C.QPointF(area.left() + area.width() * (x - left) / (right - left),
                         area.bottom() - area.height() * fraction)

    @property
    def data_tips_enabled(self):
        interactions = self.spec.interactions
        return self.spec.default_interactivity and (interactions is None or AxisInteraction.DATA_TIP in interactions)

    def tip(self, trace, sample):
        if trace >= len(self.spec.lines):
            return None
        line = self.spec.lines[trace]
        if not line.visible or sample >= len(line.x):
            return None
        x, y = line.x[sample], line.y[sample]
        if x is None or y is None or (self.spec.log_x and x <= 0) or (self.spec.log_y_for(line) and y <= 0):
            return None
        rows = tuple((row.label, format(row.values[sample], "g")) for row in line.data_tip_rows)
        return DataTip(trace, sample, x, y, rows or (("X", format(x, "g")), ("Y", format(y, "g"))))

    def tip_anchor(self, area, tip):
        line = self.spec.lines[tip.trace]
        x = log10(tip.x) if self.spec.log_x else tip.x
        y = log10(tip.y) if self.spec.log_y_for(line) else tip.y
        return self.point_position(area, x, y, line.right_axis)

    def nearest_tip(self, rect, metrics, point):
        if not self.data_tips_enabled:
            return None
        area = self.plot_area(rect, metrics)
        if not area.contains(point):
            return None
        nearest, selected = 8 ** 2, None
        left, right, bottom, top = self.viewport
        for trace, line in enumerate(self.spec.lines):
            if not line.visible or not line.x:
                continue
            x = np.asarray(line.x, dtype=float)
            y = np.asarray(line.y, dtype=float)
            with np.errstate(divide="ignore", invalid="ignore"):
                x = np.log10(x) if self.spec.log_x else x
                y = np.log10(y) if self.spec.log_y_for(line) else y
            ruler = self.spec.right_y if line.right_axis else None
            lower, upper = (self.right_viewport or ruler.limits) if ruler is not None else (bottom, top)
            reverse = ruler.reversed if ruler is not None else self.spec.reverse_y
            fx = (x - left) / (right - left)
            fy = (y - lower) / (upper - lower)
            px = area.left() + area.width() * fx
            py = area.top() + area.height() * (fy if reverse else 1 - fy)
            valid = (0 <= fx) & (fx <= 1) & (0 <= fy) & (fy <= 1)
            with np.errstate(invalid="ignore"):
                distance = np.where(valid, (px - point.x()) ** 2 + (py - point.y()) ** 2, np.inf)
            index = int(distance.argmin())
            if distance[index] < nearest:
                nearest, selected = distance[index], self.tip(trace, index)
        return selected

    def data_tip(self, rect, metrics, point):
        tip = self.nearest_tip(rect, metrics, point)
        return "\n".join(f"{label}: {value}" for label, value in tip.rows) if tip else ""

    @staticmethod
    def data_tip_font():
        font = G.QFont("Helvetica")
        font.setPixelSize(14)
        return font

    def tip_layout(self, rect, area, tip):
        point = self.tip_anchor(area, tip)
        font = self.data_tip_font()
        metrics = G.QFontMetrics(font)
        font.setBold(True)
        bold = G.QFontMetrics(font)
        width = max(metrics.horizontalAdvance(label + " ") + bold.horizontalAdvance(value)
                    for label, value in tip.rows) + 16
        height = len(tip.rows) * (metrics.height() + 5) + 14
        x = point.x() + 2 if point.x() + width + 2 <= rect.right() else point.x() - width - 2
        y = point.y() - height - 2 if point.y() - height - 2 >= rect.top() else point.y() + 2
        return point, C.QRectF(max(rect.left(), x), max(rect.top(), y), width, height)

    def paint_data_tips(self, painter, rect, area):
        if not self.pinned_tips:
            return
        painter.save()
        font = self.data_tip_font()
        metrics = G.QFontMetrics(font)
        bold = G.QFont(font)
        bold.setBold(True)
        for tip in self.pinned_tips:
            point, box = self.tip_layout(rect, area, tip)
            if not area.contains(point):
                continue
            painter.fillRect(box, G.QColor("#ffffff"))
            painter.setPen(G.QPen(G.QColor("#339cf2"), .75))
            painter.drawRect(box)
            painter.setBrush(G.QColor("#212121"))
            painter.drawEllipse(point, 3, 3)
            painter.setBrush(C.Qt.BrushStyle.NoBrush)
            y = box.top() + 7 + metrics.ascent()
            for label, value in tip.rows:
                x = box.left() + 8
                painter.setFont(font)
                painter.setPen(G.QColor("#212121"))
                painter.drawText(C.QPointF(x, y), label)
                painter.setFont(bold)
                painter.setPen(G.QColor("#175ca8"))
                painter.drawText(C.QPointF(x + metrics.horizontalAdvance(label + " "), y), value)
                y += metrics.height() + 5
        painter.restore()

    LEGEND_INSET = 4
    LEGEND_LABEL_GAP = 3
    LEGEND_ENTRY_PADDING = 2 * LEGEND_INSET + LEGEND_LABEL_GAP

    def legend_layout(self, rect, metrics):
        labels = [label.split("\n") for label in self.spec.legend]
        token_width, _ = self.legend_token_pixels()
        count = len(labels)
        horizontal = self.spec.legend_orientation == "horizontal"
        columns = min(count, self.spec.legend_columns or (count if horizontal else 1))
        rows = (count + columns - 1) // columns
        positions = [divmod(index, columns) if horizontal else divmod(index, rows)[::-1]
                     for index in range(count)]
        widths = [0] * columns
        heights = [0] * rows
        line_height = self.legend_line_height(metrics)
        for (row, column), lines in zip(positions, labels, strict=True):
            width = ceil(max(metrics.horizontalAdvance(line) for line in lines) + token_width + self.LEGEND_ENTRY_PADDING)
            widths[column] = max(widths[column], width)
            heights[row] = max(heights[row], len(lines) * line_height)
        side = self.spec.legend_location.endswith(("eastoutside", "westoutside"))
        maximum = rect.width() * .45 if side else rect.width() - 8
        scale = min(1, max(0, maximum) / sum(widths))
        return labels, positions, [width * scale for width in widths], heights

    def legend_line_height(self, metrics):
        # Native legend lines follow the label point size independently of token height.
        return max(metrics.height(), 1.55 * self.legend_point_size() + .75)

    def legend_token_pixels(self):
        width, height = (size * POINTS_TO_PIXELS for size in self.spec.legend_token_size)
        if self.spec.legend_token_size == (30, 18) and not any(self.spec.legend_symbols):
            indices = self.spec.legend_order or range(len(self.spec.legend))
            markers = [self.spec.lines[index].appearance for index in indices if index < len(self.spec.lines)]
            if markers and len(markers) == len(self.spec.legend) and all(
                    item.marker and item.style == "none" for item in markers):
                width = min(width, max(item.marker_size for item in markers) * POINTS_TO_PIXELS)
        return width, height

    def legend_point_size(self):
        size = self.spec.legend_font_size
        if size is not None:
            return size
        return 8.1 if self.spec.pixel_fonts else G.QGuiApplication.font().pointSizeF()

    def legend_font(self, font):
        font.setFamily(self.spec.legend_font_name)
        if self.spec.legend_font_size is not None or self.spec.pixel_fonts:
            # Legend sizes are specified in MATLAB points. Resolve them against
            # the chart's logical-pixel scale instead of the screen's DPI.
            font.setPixelSize(max(1, round(self.legend_point_size() * POINTS_TO_PIXELS)))
        return font

    def font_pixels(self, size):
        return size if self.spec.pixel_fonts else size * POINTS_TO_PIXELS

    def label_extra(self, name):
        return max(0, round(self.font_pixels(self.spec.label_sizes.get(name, 0))) - 16)

    def label_spacing(self, name):
        return 16 + self.label_extra(name)

    def axis_label_lines(self, role, metrics):
        outward = 1 if role == "x_label" and self.spec.x_axis_location != "top" else -1
        return [(C.QPointF(-metrics.horizontalAdvance(line) / 2, outward * index * self.label_spacing(role)), line)
                for index, line in enumerate(getattr(self.spec, role).split("\n"))]

    def styled_label_font(self, font, size, settings, default_family=None):
        if size is not None:
            if self.spec.pixel_fonts:
                font.setPixelSize(max(1, round(size)))
            else:
                font.setPointSizeF(size)
        family = settings.get("FontName", default_family)
        if family is not None:
            font.setFamily(family)
        if "FontWeight" in settings:
            font.setBold(settings["FontWeight"] == "bold")
        return font

    def apply_label_font(self, painter, size, settings, default_family=None):
        painter.setFont(self.styled_label_font(painter.font(), size, settings, default_family))

    def label_font(self, painter, name):
        size = self.spec.label_sizes.get(name)
        if size is None and name == "title" and self.spec.pixel_fonts:
            size = self.workbench_title_size()
        self.apply_label_font(painter, size, self.spec.label_fonts.get(name, {}), self.spec.tick_font_name)

    def workbench_title_size(self):
        # Native UIAxes size titles and interaction subtitles from the ruler font.
        return 1.1 * (self.spec.tick_font_size or 12)

    def tick_font(self, font, rect=None):
        if self.spec.tick_font_name is not None:
            font.setFamily(self.spec.tick_font_name)
        if self.spec.tick_font_size is not None:
            if self.spec.pixel_fonts:
                font.setPixelSize(max(1, round(self.spec.tick_font_size)))
            else:
                font.setPointSizeF(self.spec.tick_font_size)
        if rect is not None and rect.width() < 150 and self.reserves_ruler_space():
            padding = 19 if self.spec.raster is not None else 27
            limit = max(12, rect.width() - padding - 18 * bool(self.spec.y_label))
            labels = self.display_ticks("y", rect)[1]
            metrics = G.QFontMetricsF(font)
            text_width = max((metrics.horizontalAdvance(label) for label in labels), default=0)
            if text_width > limit:
                current = font.pixelSize() if font.pixelSize() > 0 else round(font.pointSizeF() * POINTS_TO_PIXELS)
                font.setPixelSize(max(8, floor(current * limit / text_width)))
        return font

    def instruction_font(self):
        font = G.QFont(self.spec.tick_font_name or "Helvetica")
        font.setPixelSize(round(self.workbench_title_size()) if self.spec.pixel_fonts else 12)
        return font

    def instruction_height(self, width):
        if not self.instruction:
            return 0
        metrics = G.QFontMetricsF(self.instruction_font())
        flags = int(C.Qt.TextFlag.TextWordWrap)
        bounds = metrics.boundingRect(C.QRectF(0, 0, max(1, width - 8), 10000), flags, self.instruction)
        return ceil(bounds.height()) + 2

    def title_layout(self):
        lines = self.spec.title.splitlines()
        size = self.spec.label_sizes.get("title")
        step = max(10, round(self.font_pixels(size) * 1.12)) if size is not None else 16
        gap = 5
        if not lines:
            margin = 20 if self.spec.pixel_fonts and self.reserves_ruler_space() and self.spec.box_aspect is None else 5
        elif (len(lines) > 1 and self.spec.pixel_fonts and size is not None and size < self.workbench_title_size()
                and self.spec.raster is None and self.plot_aspect() is None and self.spec.title_position is None):
            # A small explicit title uses its own line box in native UIAxes.
            step = size * 1.22
            gap = max(2, size * .12)
            margin = max(20, size * 1.38 + (len(lines) - 1) * step)
        else:
            extra_lines = len(lines) - 1
            overlap = (1 if self.spec.pixel_fonts else 5) if extra_lines else 0
            margin = 20 + self.label_extra("title") + extra_lines * step - overlap
        return lines, margin, step, gap

    def title_margin(self, width):
        return self.title_layout()[1] + self.instruction_height(width)

    def x_label_margin(self):
        if not self.spec.x_label:
            return 0
        return 16 + self.label_extra("x_label") + self.spec.x_label.count("\n") * self.label_spacing("x_label")

    def ruler_exponent(self, dimension):
        if dimension not in self.spec.ruler_exponents:
            return 0
        exponent = self.spec.ruler_exponents[dimension]
        if exponent is not None:
            return exponent
        if dimension == "x":
            bounds = self.viewport[:2]
        elif dimension == "y":
            bounds = self.viewport[2:]
        else:
            bounds = self.right_viewport or self.spec.right_y.limits
        return linear_axis_exponent(bounds)

    def scaled_tick_labels(self, dimension, ticks, labels):
        exponent = self.ruler_exponent(dimension)
        if exponent and labels:
            scale = 10. ** exponent
            labels = tuple(format(tick / scale, ".12g") for tick in ticks)
        return ticks, labels

    def display_ticks(self, dimension, rect=None):
        max_ticks = None
        step_margin = .5
        if dimension == "x":
            intervals = 10
            if rect is not None and dimension in self.spec.automatic_rulers:
                width = rect.width()
                if self.spec.pixel_fonts:
                    width = min(width, self.available_area(rect, None, estimate_horizontal=True).width() + 5)
                aspect = self.plot_aspect()
                if aspect is not None:
                    # A narrow fixed-aspect plot has less room for tick
                    # labels than its containing pane.
                    height = rect.height() - self.title_margin(rect.width()) - self.x_label_margin() - 18
                    width = min(width, max(0, height) * aspect)
                if self.spec.pixel_fonts:
                    # Native image rulers fit more labels into the same plot width.
                    spacing = 39 if self.spec.raster is not None else 44
                    intervals = max(2, min(10, floor(width / spacing)))
                    step_margin = 1.
                else:
                    intervals = max(2, min(10, round((width - 50) / 53)))
            ticks, labels = self.spec.x_ticks, self.spec.x_tick_labels
            logarithmic, bounds = self.spec.log_x, self.viewport[:2]
        else:
            intervals = 5
            if rect is not None:
                font = self.tick_font(G.QFont(G.QGuiApplication.font()))
                metrics = G.QFontMetricsF(font)
                # Workbench sizes are declared in logical pixels. Use that size
                # for density even when the platform font has taller ascenders.
                label_size = font.pixelSize() if self.spec.pixel_fonts and font.pixelSize() > 0 else metrics.height()
                ticks_height = max(18, metrics.height() + 6) if self.display_ticks("x", rect)[1] else 5
                height = rect.height() - self.title_margin(rect.width()) - self.x_label_margin() - ticks_height
                aspect = self.plot_aspect()
                shallow_plot = False
                if (self.spec.pixel_fonts and dimension == "y" and "y" in self.spec.automatic_rulers
                        and aspect is not None and self.spec.raster is None and not self.spec.log_y):
                    width = self.available_area(rect, None, estimate_horizontal=True).width()
                    shallow_plot = 0 < width / aspect < min(height, 4 * label_size)
                if shallow_plot:
                    intervals = 4
                    lower, upper = self.viewport[2:]
                    step = linear_ruler_step(lower, upper, intervals + step_margin)
                    # Native shallow rulers coarsen when the first mark sits on
                    # the frame, and keep the interior marks of padded limits.
                    if step and abs(lower / step - round(lower / step)) < 1e-10:
                        intervals, step_margin = 2, 0.
                elif self.spec.pixel_fonts and height >= 4 * label_size:
                    capacity = round(height / max(24, label_size * 1.65))
                    # Count visible labels after rounding the step, including
                    # both endpoints when the range is exactly step-aligned.
                    max_ticks = max(4, capacity)
                    if height < 12 * label_size:
                        intervals = 4 if height < 6 * label_size else 5
                    else:
                        density_limit = 11 if height >= 20 * label_size else 9
                        intervals = min(10 if self.spec.raster is not None else density_limit, capacity)
                else:
                    spacing = max(25, metrics.height() * 1.5)
                    intervals = max(2, min(10, floor(height / spacing)))
            if dimension == "right":
                ruler = self.spec.right_y
                if ruler.automatic:
                    limits = self.right_viewport or ruler.limits
                    values = (automatic_log_ticks(*limits, intervals) if ruler.logarithmic
                              else automatic_linear_ticks(*limits, intervals, max_ticks=max_ticks))
                    return self.scaled_tick_labels("right", *values)
                return self.scaled_tick_labels("right", ruler.ticks, ruler.labels)
            ticks, labels = self.spec.y_ticks, self.spec.y_tick_labels
            logarithmic, bounds = self.spec.log_y, self.viewport[2:]
        if dimension in self.spec.automatic_rulers:
            values = (automatic_log_ticks(*bounds, intervals) if logarithmic
                      else automatic_linear_ticks(*bounds, intervals, max_ticks=max_ticks, step_margin=step_margin))
            return self.scaled_tick_labels(dimension, *values)
        if logarithmic and ticks:
            usable = [index for index, tick in enumerate(ticks) if isfinite(tick) and tick > 0]
            return (tuple(log10(ticks[index]) for index in usable),
                    tuple(labels[index] for index in usable if index < len(labels)))
        return self.scaled_tick_labels(dimension, ticks, labels)

    def reserves_ruler_space(self):
        # Hiding rulers on a native chart leaves the plotted data in place.
        return self.spec.axes_visible or (
            self.spec.pixel_fonts and self.spec.raster is None and bool(self.spec.lines or self.spec.paint_order))

    def uses_titled_image_insets(self):
        return (self.spec.raster is not None and self.spec.pixel_fonts and not self.spec.axes_visible
                and self.spec.title and not self.instruction and self.spec.colorbar is None
                and not self.spec.legend and self.title_margin(0) == 20)

    def available_area(self, rect, metrics, *, estimate_horizontal=False):
        # Estimate horizontal capacity from the Y rulers before choosing X
        # ticks. Omit size-dependent ticks during that estimate.
        ruler_rect = None if estimate_horizontal else rect
        if (metrics is None or self.spec.tick_font_size is not None or self.spec.tick_font_name is not None
                or rect.width() < 150):
            metrics = G.QFontMetricsF(self.tick_font(G.QFont(G.QGuiApplication.font()), ruler_rect))
        has_ruler_space = self.reserves_ruler_space()
        x_ticks, x_labels = self.display_ticks("x", rect) if has_ruler_space and not estimate_horizontal else ((), ())
        y_ticks, y_labels = self.display_ticks("y", ruler_rect) if has_ruler_space else ((), ())
        left = right = 5
        lo, hi = self.viewport[:2]
        width = max(0, rect.width() - 10)
        for value, label in zip(x_ticks, x_labels):
            if lo <= value <= hi:
                offset = width * (value - lo) / (hi - lo)
                half_text = metrics.horizontalAdvance(label) / 2
                left = max(left, 1 + half_text - offset)
                right = max(right, 1 + half_text - (width - offset))
        if self.spec.right_y is not None:
            ruler = self.spec.right_y
            tick_width = self.y_tick_width(metrics, self.display_ticks("right", ruler_rect)[1], ruler.tick_rotation)
            right = max(right, 6 + tick_width + 18 * bool(ruler.title)
                        + ruler.title.count("\n") * max(16, round(self.font_pixels(ruler.label_size or 0))))
        colorbar = self.spec.colorbar
        bar_left = bar_right = bar_top = bar_bottom = 0
        if colorbar and colorbar.location.endswith("outside"):
            extent = colorbar.outside_extent()
            if colorbar.location == "westoutside":
                bar_left = extent
            elif colorbar.location == "eastoutside":
                bar_right = extent
            elif colorbar.location == "northoutside":
                bar_top = extent
            else:
                bar_bottom = extent
        legend_left = legend_right = legend_top = legend_bottom = 0
        if self.spec.legend and self.spec.legend_location.endswith("outside"):
            legend_metrics = G.QFontMetricsF(self.legend_font(G.QFont(G.QGuiApplication.font())))
            _, _, widths, heights = self.legend_layout(rect, legend_metrics)
            if self.spec.legend_location == "southoutside":
                legend_bottom = sum(heights) + 10
            elif self.spec.legend_location == "northoutside":
                legend_top = sum(heights) + 10
            elif self.spec.legend_location.endswith("westoutside"):
                # Reserve a separate column so the left ruler keeps its full width.
                legend_left = sum(widths) + WEST_LEGEND_INSET
            else:
                legend_right = sum(widths) + self.east_legend_gap(rect, x_ticks, x_labels)
        top = self.title_margin(rect.width())
        bottom = 5
        if (self.spec.raster is not None and y_labels and not x_labels and rect.width() < 150
                and not self.spec.title and not self.instruction):
            top = max(top, 20)
            bottom = 8
        if not self.spec.axes_visible and self.spec.raster is not None:
            # MATLAB retains the ruler inset even when an image hides its axes.
            left = 17.4
            ratio = self.plot_aspect()
            image_width = max(0, rect.width() - left - right - bar_left - bar_right - legend_left - legend_right)
            if ratio is not None:
                free_height = rect.height() - image_width / ratio
                if self.uses_titled_image_insets():
                    # Native UIAxes restore title and ruler space gradually as
                    # the fit changes from width-limited to height-limited.
                    natural_side_space = (rect.width() - rect.height() * ratio) / 2
                    top = min(top, max(5., (3 * top - free_height) / 2))
                    bottom = max(5., top - 2.6)
                    left = min(left, max(right, 15.4 - natural_side_space))
                elif free_height >= 2 * top:
                    top = 5
                elif free_height <= top + bottom:
                    # Native height-limited image panels retain room around
                    # the plot box even though the rulers are hidden.
                    top += 5
                    bottom += 8
        if has_ruler_space:
            y_margin = 5
            if y_labels:
                width_labels = y_labels
                if (2 <= len(y_ticks) < 5 and y_ticks[1] > y_ticks[0] and self.spec.pixel_fonts
                        and self.spec.raster is None and not self.spec.log_y and "y" in self.spec.automatic_rulers
                        and rect.height() - top - self.x_label_margin() >= 6 * metrics.height()):
                    # Adjacent rounded intervals (1, 2, 5) differ by at most 2.5.
                    # Native sparse rulers reserve the next finer label width.
                    low, high = self.viewport[2:]
                    intervals = 2.5 * (high - low) / (y_ticks[1] - y_ticks[0])
                    _, finer_labels = self.scaled_tick_labels("y", *automatic_linear_ticks(low, high, intervals))
                    width_labels = (*y_labels, *finer_labels)
                y_margin += self.y_tick_width(metrics, width_labels, self.spec.y_tick_rotation)
                if self.spec.raster is None or not self.spec.pixel_fonts or self.spec.y_label:
                    y_margin += 2
            if self.spec.y_label:
                single_workbench_axis = (not estimate_horizontal and self.spec.pixel_fonts and self.spec.raster is None
                                         and self.spec.right_y is None and self.spec.box_aspect is None
                                         and self.spec.y_axis_location == "left"
                                         and self.spec.label_sizes.get("y_label", 12) <= 12)
                label_space = 15 if single_workbench_axis else 18
                y_margin += label_space + self.label_extra("y_label") + self.spec.y_label.count("\n") * self.label_spacing("y_label")
            if self.spec.y_axis_location == "right":
                right = max(right, y_margin)
            else:
                left = max(left, y_margin)
            if x_labels:
                bottom = max(20 if self.spec.log_x else 18, metrics.height() + 6) + self.tick_rotation_space(metrics, rect)
            bottom += self.x_label_margin()
            if self.spec.x_axis_location == "top":
                top += bottom - 5
                bottom = 5
            if y_labels:
                low, high = self.viewport[2:]
                height = max(0, rect.height() - 10)
                padding = metrics.height() / 2
                for tick, label in zip(y_ticks, y_labels):
                    if label and low <= tick <= high:
                        distance = (tick - low) / (high - low) * height
                        if self.spec.reverse_y:
                            distance = height - distance
                        top = max(top, padding - (height - distance))
                        bottom = max(bottom, padding - distance)
            if self.ruler_exponent("y") or self.ruler_exponent("right"):
                top = max(top, ceil(metrics.height()) + 6)
            if self.ruler_exponent("x"):
                if self.spec.x_axis_location == "top":
                    top += ceil(metrics.height())
                else:
                    bottom += ceil(metrics.height())
            if self.spec.tick_direction in ("out", "both"):
                extension = self.spec.tick_length * max(width, rect.height() - 10)
                # Native UIAxes reserve space on the labelled sides. The
                # opposite sides of a boxed ruler retain the plot inset.
                classic_box = self.spec.boxed and not self.spec.pixel_fonts
                if classic_box or self.spec.x_axis_location == "top":
                    top = max(top, extension + 4)
                if bottom > 5:
                    bottom += extension
                y_clearance = extension + self.y_tick_caption_gap()
                if self.spec.y_axis_location == "left":
                    left += y_clearance
                    if classic_box and self.spec.right_y is None:
                        right = max(right, extension + 4)
                else:
                    right += y_clearance
                    if classic_box:
                        left = max(left, extension + 4)
        if not self.spec.colorbar and self.spec.right_y is None and self.spec.y_axis_location == "left" and not self.spec.legend:
            right = min(right, max(4, rect.width() - left - 12))
        area = C.QRectF(rect).adjusted(left + bar_left + legend_left, top + bar_top + legend_top,
                                     -right - bar_right - legend_right, -bottom - bar_bottom - legend_bottom)
        if (not estimate_horizontal and self.spec.equal_data_units and self.spec.pixel_fonts and self.spec.legend
                and self.spec.legend_location.endswith("eastoutside") and self.spec.raster is None
                and self.spec.title and "\n" not in self.spec.title and self.spec.title_position is None
                and self.spec.x_label and not self.instruction and area.width() > 0 and area.height() > 0):
            # With an outside legend, native equal-unit plots can reclaim part
            # of each label inset when the data fit is close to filling the pane.
            label_height = metrics.height()
            fit_height = area.width() / self.plot_aspect()
            distance = abs(fit_height - area.height())
            gain = max(0, min(1.25 * label_height, 3 * label_height - distance))
            return area.adjusted(0, -gain / 2, 0, gain / 2)
        return area

    def tick_rotation_space(self, metrics, rect=None):
        if not metrics or not self.spec.x_tick_rotation:
            return 0
        width = max((metrics.horizontalAdvance(label) for label in self.display_ticks("x", rect)[1]), default=0)
        return width * abs(sin(radians(self.spec.x_tick_rotation)))

    def plot_aspect(self):
        if self.spec.equal_data_units or self.spec.data_aspect is not None:
            left, right, bottom, top = self.viewport
            data_x, data_y = self.spec.data_aspect or (1., 1.)
            return ((right - left) / data_x) / ((top - bottom) / data_y)
        return self.spec.box_aspect

    def plot_area(self, rect, metrics=None):
        area = self.available_area(rect, metrics)
        if area.width() <= 0 or area.height() <= 0:
            return area
        box_ratio = self.plot_aspect()
        if box_ratio is None:
            return area
        manual_box = self.spec.box_aspect is not None
        tick_size = self.font_pixels(self.spec.tick_font_size or 0)
        large_box_rulers = (manual_box and self.spec.pixel_fonts and self.reserves_ruler_space()
                            and not self.spec.title and not self.instruction and tick_size >= 30
                            and rect.width() > rect.height() * box_ratio
                            and self.spec.x_axis_location == "bottom" and self.spec.right_y is None
                            and bool(self.display_ticks("x", rect)[1]) and bool(self.display_ticks("y", rect)[1]))
        if manual_box and self.reserves_ruler_space() and self.spec.tick_font_size is not None:
            if not large_box_rulers and self.display_ticks("y", rect)[1]:
                clearance = min(area.width() / 4, round(.18 * tick_size))
                if self.spec.y_axis_location == "right":
                    area.setRight(area.right() - clearance)
                else:
                    area.setLeft(area.left() + clearance)
            if not self.spec.title:
                if (self.spec.pixel_fonts and not self.instruction and self.spec.x_axis_location == "bottom"
                        and self.display_ticks("x", rect)[1]
                        and not self.ruler_exponent("y") and not self.ruler_exponent("right")):
                    title_gap = .58 * tick_size - 1.5 if large_box_rulers else .53 * tick_size
                    top = rect.top() + max(16, title_gap)
                else:
                    top = area.top() + round(.08 * tick_size)
                area.setTop(min(area.bottom(), top))
            if not self.spec.x_label:
                bottom = area.bottom() - round(.18 * tick_size)
                if large_box_rulers:
                    bottom = min(bottom, rect.top() + rect.height() - 1.4 * tick_size)
                area.setBottom(max(area.top(), bottom))
        image_subtitle = (self.spec.raster is not None and self.spec.pixel_fonts and self.instruction
                          and self.spec.colorbar is None and not self.spec.legend)
        fitted_image = (image_subtitle and self.spec.axes_visible and not manual_box
                        and self.spec.x_axis_location == "bottom")
        if fitted_image and area.height() > 2:
            area.adjust(0, 2, 0, 0)
        height = min(area.height(), area.width() / box_ratio)
        width = height * box_ratio
        if fitted_image:
            # At the transition between width and height limits, native axes
            # briefly use the space normally reserved above and below the box.
            # The gain recedes as the horizontal margins become wider.
            limit = (rect.height() - self.title_margin(rect.width())) * box_ratio
            width = max(width, min(area.width(), 2 * limit - area.width()))
            height = width / box_ratio
        center = area.center()
        centered_box = manual_box or self.spec.raster is not None
        if fitted_image and height > area.height():
            return C.QRectF(center.x() - width / 2, center.y() - height / 2, width, height)
        if (centered_box and self.spec.colorbar is None and not self.uses_titled_image_insets()
                and not (self.spec.legend and self.spec.legend_location.endswith("outside"))):
            # Center fixed boxes and height-limited images in their pane
            # whenever the full box clears the ruler insets.
            offset = 0.
            if large_box_rulers:
                # Move the box away from ruler labels that extend past the
                # side margins of the initial aspect-constrained placement.
                natural_margin = max(0., (rect.width() - rect.height() * box_ratio) / 2)
                left = max(0., area.left() - rect.left() - natural_margin)
                right = max(0., rect.left() + rect.width() - area.right() - natural_margin)
                offset = (left - right) / 2
            elif (manual_box and self.spec.pixel_fonts and self.reserves_ruler_space() and self.spec.right_y is None
                    and self.spec.tick_font_size is not None and self.display_ticks("y", rect)[1]):
                # Large UIAxes tick labels shift the centered box slightly
                # toward the unobstructed side of its Y ruler.
                side = -1 if self.spec.y_axis_location == "right" else 1
                offset = side * max(0., self.font_pixels(self.spec.tick_font_size) - 30) * .4
            origin = rect.left() + (rect.width() - width) / 2 + offset
            x = min(max(origin, area.left()), area.right() - width)
        else:
            x = center.x() - width / 2
        y = center.y() - height / 2
        if (self.spec.pixel_fonts and self.spec.raster is None and self.reserves_ruler_space()
                and height < min(area.height(), .16 * rect.height())):
            # Native shallow data boxes center in the pane rather than
            # reserving a second vertical margin for their labels.
            y = rect.top() + rect.height() / 2 - 1 - height / 2
        if image_subtitle:
            # A native subtitle follows the fixed-aspect image. It should
            # reserve room when the image fills the pane, but not push a
            # shorter image down into otherwise unused space.
            image_center = rect.top() + rect.height() / 2
            if not self.spec.axes_visible:
                image_center += 5
            y = min(max(image_center - height / 2, area.top()), area.bottom() - height)
        return C.QRectF(x, y, width, height)

    def paint_axis_marks(self, painter, area, rect=None):
        painter.save()
        if self.spec.axis_stroke_width is not None:
            pen = painter.pen()
            pen.setWidthF(self.spec.axis_stroke_width * POINTS_TO_PIXELS)
            painter.setPen(pen)
        x_pen = axis_pen(painter.pen(), self.spec.x_color)
        y_pen = axis_pen(painter.pen(), self.spec.y_color)
        painter.setPen(x_pen)
        if self.spec.boxed or self.spec.x_axis_location == "top":
            painter.drawLine(area.topLeft(), area.topRight())
        if self.spec.boxed or self.spec.x_axis_location == "bottom":
            painter.drawLine(area.bottomLeft(), area.bottomRight())
        painter.setPen(y_pen)
        if self.spec.boxed or self.spec.y_axis_location == "right":
            painter.drawLine(area.topRight(), area.bottomRight())
        if self.spec.boxed or self.spec.y_axis_location == "left":
            painter.drawLine(area.topLeft(), area.bottomLeft())
        left, right, bottom, top = self.viewport
        x_top = self.spec.x_axis_location == "top"
        y_right = self.spec.y_axis_location == "right"
        x_edge = area.top() if x_top else area.bottom()
        y_edge = area.right() if y_right else area.left()
        extent = self.spec.tick_length * max(area.width(), area.height())
        if extent and self.spec.tick_direction != "none":
            inward = 0 if self.spec.tick_direction == "out" else -extent
            outward = 0 if self.spec.tick_direction == "in" else extent
            x_side = -1 if x_top else 1
            y_side = 1 if y_right else -1
            painter.setPen(x_pen)
            for tick, scale in self.ruler_marks("x", rect):
                if left <= tick <= right:
                    x = area.left() + (tick - left) / (right - left) * area.width()
                    painter.drawLine(C.QPointF(x, x_edge + x_side * inward * scale),
                                     C.QPointF(x, x_edge + x_side * outward * scale))
                    if self.spec.boxed:
                        far_edge = area.bottom() if x_top else area.top()
                        painter.drawLine(C.QPointF(x, far_edge - x_side * inward * scale),
                                         C.QPointF(x, far_edge - x_side * outward * scale))
            painter.setPen(y_pen)
            for tick, scale in self.ruler_marks("y", rect):
                if bottom <= tick <= top:
                    fraction = (tick - bottom) / (top - bottom)
                    y = (area.top() + fraction * area.height() if self.spec.reverse_y
                         else area.bottom() - fraction * area.height())
                    painter.drawLine(C.QPointF(y_edge + y_side * inward * scale, y),
                                     C.QPointF(y_edge + y_side * outward * scale, y))
                    if self.spec.boxed and self.spec.right_y is None:
                        far_edge = area.left() if y_right else area.right()
                        painter.drawLine(C.QPointF(far_edge - y_side * inward * scale, y),
                                         C.QPointF(far_edge - y_side * outward * scale, y))
        painter.restore()

    @staticmethod
    def y_tick_width(metrics, labels, rotation):
        if not metrics or not labels:
            return 0
        angle = radians(rotation)
        width = max(metrics.horizontalAdvance(label) for label in labels)
        return width * abs(cos(angle)) + metrics.height() * abs(sin(angle))

    @staticmethod
    def paint_y_tick_label(painter, point, label, rotation, *, right):
        metrics = painter.fontMetrics()
        painter.save()
        painter.translate(point)
        painter.rotate(-rotation)
        x = 0 if right else -metrics.horizontalAdvance(label)
        painter.drawText(C.QPointF(x, (metrics.ascent() - metrics.descent()) / 2), label)
        painter.restore()

    def paint_right_y(self, painter, area, rect):
        ruler = self.spec.right_y
        painter.save()
        painter.setPen(axis_pen(painter.pen(), ruler.color))
        painter.drawLine(area.topRight(), area.bottomRight())
        bottom, top = self.right_viewport or ruler.limits
        metrics = painter.fontMetrics()
        ticks, labels = self.display_ticks("right", rect)
        for index, tick in enumerate(ticks):
            if bottom <= tick <= top:
                point = self.point_position(area, self.viewport[1], tick, True)
                painter.drawLine(point, point + C.QPointF(4, 0))
                if index < len(labels):
                    self.paint_y_tick_label(painter, point + C.QPointF(7, 0), labels[index], ruler.tick_rotation, right=True)
        width = self.y_tick_width(metrics, labels, ruler.tick_rotation)
        painter.translate(area.right() + width + 13, area.center().y())
        painter.rotate(90)
        self.apply_label_font(painter, ruler.label_size, ruler.label_font, self.spec.tick_font_name)
        spacing = max(16, round(self.font_pixels(ruler.label_size or 0)))
        for index, line in enumerate(ruler.title.split("\n")):
            x = -painter.fontMetrics().horizontalAdvance(line) / 2
            painter.drawText(C.QPointF(x, -3 - index * spacing), line)
        painter.restore()

    def ruler_marks(self, dimension, rect):
        major, _ = self.display_ticks(dimension, rect)
        yield from ((tick, 1.) for tick in major)
        minor_enabled = getattr(self.spec, dimension + "_minor_tick")
        if minor_enabled is None:
            minor_enabled = self.spec.log_x if dimension == "x" else self.spec.log_y
        if minor_enabled:
            yield from ((tick, .5) for tick in self.minor_tick_values(dimension, major) if tick not in major)

    def minor_tick_values(self, dimension, major):
        is_x = dimension == "x"
        logarithmic = self.spec.log_x if is_x else self.spec.log_y
        ticks = self.spec.x_minor_ticks if is_x else self.spec.y_minor_ticks
        if ticks:
            return tuple(log10(tick) for tick in ticks if tick > 0) if logarithmic else ticks
        if logarithmic:
            low, high = self.viewport[:2] if is_x else self.viewport[2:]
            return (tuple(decade + log10(k) for decade in range(floor(low), ceil(high)) for k in range(2, 10))
                    if isfinite(low) and isfinite(high) and high - low < 32 else ())
        return tuple(start + (end - start) * step / 5
                     for start, end in zip(major, major[1:]) for step in range(1, 5))

    def paint_grid(self, painter, area, rect=None):
        left, right, bottom, top = self.viewport
        width = (self.spec.axis_stroke_width or .75) * POINTS_TO_PIXELS
        for axis, low, high in (("x", left, right), ("y", bottom, top)):
            spec = self.spec
            major_enabled = getattr(spec, f"{axis}_grid")
            if major_enabled is None:
                major_enabled = spec.grid
            minor_enabled = getattr(spec, f"{axis}_minor_grid")
            if not (major_enabled or minor_enabled):
                continue
            logarithmic = spec.log_x if axis == "x" else spec.log_y
            major, _ = self.display_ticks(axis, rect)
            anchors = major or (() if logarithmic else tuple(np.linspace(low, high, 6)))
            if minor_enabled:
                minor = self.minor_tick_values(axis, anchors)
                transform = painter.deviceTransform()
                pixel_width = 1 / hypot(transform.m11(), transform.m12())
                color = G.QColor.fromRgbF(.1294, .1294, .1294, spec.minor_grid_alpha)
                painter.setPen(plot_stroke(color, width, ":", pixel_width))
                self.paint_grid_lines(painter, area, axis, low, high, minor)
            if major_enabled:
                painter.setPen(G.QPen(G.QColor.fromRgbF(.1294, .1294, .1294, spec.grid_alpha), width))
                self.paint_grid_lines(painter, area, axis, low, high, anchors, include_edges=bool(major))

    def paint_grid_lines(self, painter, area, axis, low, high, ticks, *, include_edges=False):
        draw_low = draw_high = False
        if include_edges and not self.spec.boxed:
            # Endpoint grid lines show only on edges without a visible ruler.
            if axis == "x":
                draw_low = self.spec.y_axis_location == "right"
                draw_high = not draw_low and self.spec.right_y is None
            else:
                bottom_ruler = self.spec.x_axis_location == "bottom"
                draw_low = self.spec.reverse_y == bottom_ruler
                draw_high = not draw_low
        for tick in ticks:
            if not (low < tick < high or draw_low and tick == low or draw_high and tick == high):
                continue
            if axis == "x":
                x = self.point_position(area, tick, low).x()
                painter.drawLine(C.QPointF(x, area.top()), C.QPointF(x, area.bottom()))
            else:
                y = self.point_position(area, low, tick).y()
                painter.drawLine(C.QPointF(area.left(), y), C.QPointF(area.right(), y))

    def title_text(self, area, metrics, instruction_height):
        dx, dy = self.spec.label_pixel_offsets.get("title", (0, 0))
        lines, _, step, gap = self.title_layout()
        first_baseline = area.top() - gap - instruction_height - (len(lines) - 1) * step
        for index, title in enumerate(lines):
            x, y = 16, first_baseline
            alignment = self.spec.title_alignment
            if self.spec.title_position is not None:
                relative_x, relative_y, _ = self.spec.title_position
                x = area.left() + relative_x * area.width()
                y = area.bottom() - relative_y * area.height() - metrics.descent()
                alignment = alignment or "center"
            elif alignment is not None:
                x = {"left": area.left(), "center": area.center().x(), "right": area.right()}[alignment]
            width = metrics.horizontalAdvance(title)
            x -= {"center": .5, "right": 1}.get(alignment, 0) * width
            y += step * index
            yield C.QPointF(x + dx, y - dy), title

    def y_tick_caption_gap(self):
        if self.spec.pixel_fonts and self.spec.y_label:
            return 10
        return 0

    def axis_label_position(self, area, metrics, role, rect=None):
        dx, dy = self.spec.label_pixel_offsets.get(role, (0, 0))
        if role == "x_label":
            offset = ((32 if self.display_ticks("x", rect)[1] else 16)
                      + self.tick_rotation_space(metrics, rect) + self.label_extra(role))
            y = area.top() - offset if self.spec.x_axis_location == "top" else area.bottom() + offset
            return area.center().x() + dx, y - dy, 0
        width = self.y_tick_width(metrics, self.display_ticks("y", rect)[1], self.spec.y_tick_rotation)
        extension = (self.spec.tick_length * max(area.width(), area.height()) + self.y_tick_caption_gap()
                     if self.spec.tick_direction in ("out", "both") else 0)
        offset = width + 13 + extension
        if self.spec.y_axis_location == "right":
            return area.right() + offset + dx, area.center().y() - dy, 90
        return area.left() - offset + dx, area.center().y() - dy, -90

    @staticmethod
    def paint_markers(painter, points, appearance, color, width):
        edge = G.QColor.fromRgbF(*appearance.marker_edge) if appearance.marker_edge else color
        painter.setPen(G.QPen(edge, width))
        painter.setBrush(G.QBrush(G.QColor.fromRgbF(*appearance.marker_face))
                         if appearance.marker_face else C.Qt.BrushStyle.NoBrush)
        radius = appearance.marker_size * POINTS_TO_PIXELS / 2
        if appearance.marker == ".":
            # Native point markers have no outline and keep their size as the line width changes.
            painter.setPen(C.Qt.PenStyle.NoPen)
            painter.setBrush(edge)
        for point in points:
            if appearance.marker == ".":
                painter.drawEllipse(point, radius / 3, radius / 3)
            elif appearance.marker == "+":
                for offset in (C.QPointF(radius, 0), C.QPointF(0, radius)):
                    painter.drawLine(point - offset, point + offset)
            elif appearance.marker == "x":
                for direction in (-1, 1):
                    offset = C.QPointF(radius, direction * radius)
                    painter.drawLine(point - offset, point + offset)
            elif appearance.marker == "s":
                painter.drawRect(C.QRectF(point.x() - radius, point.y() - radius, 2 * radius, 2 * radius))
            else:
                painter.drawEllipse(point, radius, radius)
        painter.setBrush(C.Qt.BrushStyle.NoBrush)

    def east_legend_gap(self, rect, ticks, labels):
        if not self.spec.pixel_fonts or self.plot_aspect() is not None or self.spec.colorbar:
            return 8
        metrics = G.QFontMetricsF(self.tick_font(G.QFont(G.QGuiApplication.font()), rect))
        left, right = self.viewport[:2]
        tolerance = (right - left) / max(1., 2 * rect.width())
        # The rightmost tick at the end of the ruler extends into the legend gutter.
        text_width = max((metrics.horizontalAdvance(label) for tick, label in zip(ticks, labels)
                          if abs(tick - right) <= tolerance), default=0.)
        return 32 / 3 + min(text_width / 2, metrics.height())

    @staticmethod
    def legend_band_count(span, extent, limit):
        return min(limit, max(1, floor(.75 * span / extent + .5)))

    def rising_trace_corner(self, area, width, height, points):
        coordinates = np.asarray([(point.x(), point.y()) for point in points if area.contains(point)])
        if len(coordinates) < 3:
            return None
        if coordinates[-1, 0] < coordinates[0, 0]:
            coordinates = coordinates[::-1]
        x, y = coordinates.T
        span = x[-1] - x[0]
        rise = y[0] - y[-1]
        if (span < .7 * area.width() or rise < .6 * area.height()
                or np.any(np.diff(x) < 0) or np.any(np.diff(y) > 0)):
            return None
        # Measure the gap below the chord by coordinate distance so that a
        # change in sample density does not change the selected corner.
        chord = y[0] - rise * (x - x[0]) / span
        minimum_bend = .08 + .04 * max(0, 1 - area.width() / (2 * area.height()))
        if np.trapezoid(y - chord, x) < minimum_bend * span * rise:
            return None
        columns = self.legend_band_count(area.width(), width, 8)
        rows = self.legend_band_count(area.height(), height + 3, 18)
        left = area.left() + max(0, (area.width() / columns - width) / 2)
        top = area.top() + max(0, (area.height() / rows - height) / 2)
        box = C.QRectF(left, top, width, height)
        if x[0] <= box.right() and np.interp(box.right(), x, y) <= box.bottom():
            return None
        return box

    def preferred_filled_legend(self, area, width, height, samples):
        columns = self.legend_band_count(area.width(), width, 8)
        rows = self.legend_band_count(area.height(), height, 8)
        if len(samples) != 1 or (columns, rows) != (5, 6) or self.spec.log_x or self.spec.log_y:
            return None
        fills_view = any(isinstance(item, GraphicsPatch) and len(set(item.x)) == len(set(item.y)) == 2
                         and np.allclose((min(item.x), max(item.x), min(item.y), max(item.y)),
                                         self.viewport, rtol=1e-12, atol=1e-12)
                         for item in self.spec.legend_symbols)
        points = np.asarray([(point.x(), point.y()) for point in samples[0] if area.contains(point)])
        if not fills_view or len(points) < 3:
            return None
        if points[-1, 0] < points[0, 0]:
            points = points[::-1]
        x, y = points.T
        span, descent = x[-1] - x[0], y[-1] - y[0]
        if (span < .8 * area.width() or descent < .7 * area.height()
                or np.any(np.diff(x) < 0) or np.any(np.diff(y) < 0)):
            return None
        # Native five-by-six legend grids use the left band below a short
        # plateau followed by a falling trace over a filled viewport.
        chord = y[0] + descent * (x - x[0]) / span
        bend = np.trapezoid(chord - y, x) / (span * descent)
        if not .0625 <= bend <= .15:
            return None
        x_anchor = area.left() + (area.width() / columns - width) / 2
        y_anchor = area.center().y() + (area.height() / rows - height) / 2
        return C.QRectF(x_anchor, y_anchor, width, height)

    def legend_box(self, area, rect, width, height, samples, *, marker_points=()):
        location = self.spec.legend_location
        if location in ("northoutside", "southoutside"):
            x = max(rect.left() + 4, min(area.center().x() - width / 2, rect.right() - width - 4))
            y = rect.top() + 8 if location == "northoutside" else rect.bottom() - height - 8
            return C.QRectF(x, y, width, height)
        if location.endswith(("eastoutside", "westoutside")):
            bar = self.spec.colorbar
            if location.endswith("westoutside"):
                x = rect.left() + WEST_LEGEND_INSET
            else:
                ticks, labels = self.display_ticks("x", rect) if self.reserves_ruler_space() else ((), ())
                gap = self.east_legend_gap(rect, ticks, labels)
                if bar and bar.location == "eastoutside":
                    gap += bar.outside_extent()
                x = area.right() + gap
            if location.startswith("north"):
                y = area.top()
            elif location.startswith("south"):
                y = area.bottom() - height
            else:
                y = area.center().y() - height / 2
            return C.QRectF(x, y, width, height)
        inset = 12  # Native corner legends inset from the plot box.
        placement = area
        outside_plot_box = location == "best" and self.plot_aspect() is not None and (
            area.width() < width + 2 * inset or area.height() < height + 2 * inset)
        if outside_plot_box:
            placement = self.available_area(rect, None)
        left, right = placement.left() + inset, placement.right() - width - inset
        top, bottom = placement.top() + inset, placement.bottom() - height - inset
        if location != "best":
            x = left if "west" in location else right if "east" in location else (left + right) / 2
            y = top if "north" in location else bottom if "south" in location else (top + bottom) / 2
            return C.QRectF(x, y, width, height)
        marker_points = [point for point in marker_points if area.contains(point)]
        if marker_points and not samples and not outside_plot_box:
            # Marker clouds have no connecting segments. Prefer a corner
            # with clearance from the visible markers, independent of order.
            padding = max(0, min(max(4, area.height() * .016),
                                 (area.width() - width) / 2, (area.height() - height) / 2))
            right, left = area.right() - width - padding, area.left() + padding
            top, bottom = area.top() + padding, area.bottom() - height - padding

            def clearance(box):
                return min(max(box.left() - p.x(), p.x() - box.right(), 0) ** 2
                           + max(box.top() - p.y(), p.y() - box.bottom(), 0) ** 2
                           for p in marker_points)

            corners = [C.QRectF(x, y, width, height) for x in (right, left) for y in (top, bottom)]
            # Prefer a clear right-hand corner before using the left side.
            box, distance = max(((box, clearance(box)) for box in corners),
                                key=lambda item: (item[1] > 0, item[0].left() == right, item[1]))
            if distance > 0:
                return box
        center = (top + bottom) / 2
        step = placement.height() / 5
        # Native automatic legends can sit between the edge and center.
        # Prefer the center against nearly horizontal data; with a varying
        # trace, start one horizontal band above it.
        ordinates = [point.y() for points in samples for point in points if area.contains(point)]
        flat = not ordinates or max(ordinates) - min(ordinates) <= area.height() / 20
        upper, lower = max(top, center - step), min(bottom, center + step)
        if outside_plot_box:
            levels = (top, bottom, upper, lower, center)
            if (self.spec.pixel_fonts and area.width() >= width + 2 * inset
                    and area.height() < height + 2 * inset <= rect.height()):
                # A vertically constrained UIAxes can use either outer band.
                # Leave room for the X label before preferring the lower one.
                upper_band = rect.top() + max(4, rect.height() / 6 - height / 2 + 4)
                lower_band = rect.bottom() - height - max(4, rect.height() / 8 - height / 2 + 4)
                if rect.height() / 2 >= 2 * height + self.x_label_margin():
                    levels = (lower_band, upper_band, upper, lower, center)
                else:
                    levels = (upper_band, lower_band, upper, lower, center)
        else:
            levels = (center, upper, lower, top, bottom) if flat else (upper, center, lower, top, bottom)
            if len(self.spec.legend) == 1 and len(samples) == 1:
                corner = self.rising_trace_corner(area, width, height, samples[0])
                if corner is not None:
                    return corner
                right_band = min(right - width / 2, area.left() + .78 * area.width())
                nearby = [point.y() for point in samples[0]
                          if area.contains(point) and point.x() >= right_band]
                if nearby:
                    high = min(nearby) < area.top() + area.height() / 4
                    low = max(nearby) > area.bottom() - area.height() / 4
                    if high and not low:
                        below = max(top, bottom - height)
                        if max(ordinates) <= area.center().y():
                            levels = (bottom, below, lower, center, upper, top)
                        else:
                            levels = (below, lower, bottom, center, upper, top)
                    elif flat or low and not high:
                        levels = (top, upper, center, lower, bottom)
        columns = (right, left, (left + right) / 2)
        preferred = None
        if (samples and not outside_plot_box
                and any(isinstance(symbol, GraphicsPatch) for symbol in self.spec.legend_symbols)):
            # Native legends combining filled regions and traces move in
            # discrete bands as the plot and the legend change size.
            def grid_anchors(start, span, extent, preferred):
                count = self.legend_band_count(span, extent, 8)
                last = start + max(0, span - extent)
                anchors = [min(last, max(start, start + span * (index + .5) / count - extent / 2))
                           for index in range(count)]
                closest = (min(anchors, key=lambda anchor: abs(anchor - value)) for value in preferred)
                return tuple(dict.fromkeys(closest))

            columns = grid_anchors(placement.left(), placement.width(), width, columns)
            levels = grid_anchors(placement.top(), placement.height(), height, levels)
            preferred = self.preferred_filled_legend(area, width, height, samples)
        boxes = [C.QRectF(x, y, width, height) for x in columns for y in levels]
        if preferred is not None:
            boxes.insert(0, preferred)
        overlaps = [0] * len(boxes)
        for points in samples:
            envelopes = [C.QRectF(a, b).normalized().adjusted(-1, -1, 1, 1) for a, b in zip(points, points[1:])]
            for index, box in enumerate(boxes):
                overlaps[index] += sum(box.contains(point) for point in points)
                overlaps[index] += sum(box.intersects(bounds) for bounds in envelopes)
        for index, box in enumerate(boxes):
            overlaps[index] += sum(box.contains(point) for point in marker_points)
        return boxes[min(range(len(boxes)), key=overlaps.__getitem__)]

    def paint(self, painter, rect, *, retain_legend=False):
        area = self.plot_area(rect, painter.fontMetrics())
        if area.width() <= 0 or area.height() <= 0:
            return
        if self.spec.background is not None:
            painter.fillRect(area, G.QColor.fromRgbF(*self.spec.background))
        painter.save()
        if self.spec.pixel_fonts:
            painter.setPen(G.QColor("#212121"))
        self.label_font(painter, "title")
        instruction_height = self.instruction_height(rect.width())
        for anchor, title in self.title_text(area, painter.fontMetrics(), instruction_height):
            painter.drawText(anchor, title)
        if self.instruction:
            painter.setFont(self.instruction_font())
            bounds = C.QRectF(rect.left() + 4, area.top() - instruction_height - 2,
                              max(1, rect.width() - 8), instruction_height)
            flags = int(C.Qt.AlignmentFlag.AlignHCenter) | int(C.Qt.TextFlag.TextWordWrap)
            painter.drawText(bounds, flags, self.instruction)
        painter.restore()
        if self.spec.axes_visible:
            painter.save()
            font = self.tick_font(painter.font(), rect)
            painter.setFont(font)
            left, right, bottom, top = self.viewport
            x_top = self.spec.x_axis_location == "top"
            y_right = self.spec.y_axis_location == "right"
            extension = (self.spec.tick_length * max(area.width(), area.height())
                         if self.spec.tick_direction in ("out", "both") else 0)
            metrics = painter.fontMetrics()
            pixel_size = font.pixelSize()
            nominal_size = pixel_size if pixel_size > 0 else self.font_pixels(self.spec.tick_font_size or 0)
            large_ticks = nominal_size >= 18
            digit_bounds = metrics.tightBoundingRect("0")
            x_tick_baseline = (area.top() - 4 - extension if x_top else
                               area.bottom() + max(14, metrics.ascent() + 4) + extension)
            if large_ticks and not self.spec.x_tick_rotation:
                # Large native rulers use gaps scaled to the rendered font.
                label_margin = self.x_label_margin()
                if x_top:
                    gap = .33 * nominal_size + 2
                    ideal = area.top() - gap - digit_bounds.bottom() - extension
                    x_tick_baseline = max(ideal, rect.top() + metrics.ascent() + label_margin)
                else:
                    gap = .42 * nominal_size + 2
                    ideal = area.bottom() + gap - digit_bounds.top() + extension
                    x_tick_baseline = min(ideal, rect.bottom() - metrics.descent() - label_margin)
            y_tick_anchor = area.right() + 6 + extension if y_right else area.left() - 6 - extension
            tick_pen = painter.pen()
            painter.setPen(axis_pen(tick_pen, self.spec.x_color))
            for tick, label in zip(*self.display_ticks("x", rect)):
                if left <= tick <= right:
                    x = area.left() + (tick - left) * area.width() / (right - left)
                    width = painter.fontMetrics().horizontalAdvance(label)
                    if self.spec.x_tick_rotation:
                        painter.save()
                        painter.translate(x, x_tick_baseline)
                        painter.rotate(-self.spec.x_tick_rotation)
                        painter.drawText(C.QPointF(0 if x_top else -width, 0), label)
                        painter.restore()
                    else:
                        painter.drawText(C.QPointF(x - width / 2, x_tick_baseline), label)
            painter.setPen(axis_pen(tick_pen, self.spec.y_color))
            for tick, label in zip(*self.display_ticks("y", rect)):
                if bottom <= tick <= top:
                    fraction = (tick - bottom) / (top - bottom)
                    y = (area.top() + area.height() * fraction if self.spec.reverse_y
                         else area.bottom() - area.height() * fraction)
                    if large_ticks and not self.spec.y_tick_rotation:
                        # Align the ink's center relative to the tick.
                        y += (.04 * nominal_size - digit_bounds.center().y()
                              - (metrics.ascent() - metrics.descent()) / 2)
                    self.paint_y_tick_label(painter, C.QPointF(y_tick_anchor, y), label,
                                            self.spec.y_tick_rotation, right=y_right)
            self.paint_ruler_exponents(painter, area, x_tick_baseline, tick_pen)
            painter.restore()
            for role, color in (("x_label", self.spec.x_color), ("y_label", self.spec.y_color)):
                painter.save()
                painter.setPen(axis_pen(painter.pen(), color))
                self.label_font(painter, role)
                x, y, angle = self.axis_label_position(area, metrics, role, rect)
                font_metrics = painter.fontMetrics()
                lines = self.axis_label_lines(role, font_metrics)
                if role == "x_label" and self.spec.pixel_fonts and lines:
                    outer = lines[-1][0].y()
                    if self.spec.x_axis_location == "top":
                        y = max(y, rect.top() + font_metrics.ascent() - outer)
                    else:
                        y = min(y, rect.bottom() - font_metrics.descent() - outer)
                painter.translate(x, y)
                painter.rotate(angle)
                for point, line in lines:
                    painter.drawText(point, line)
                painter.restore()
            if self.spec.axes_layer == "bottom":
                self.paint_axis_marks(painter, area, rect)
            if self.spec.right_y is not None:
                self.paint_right_y(painter, area, rect)
        if self.spec.colorbar:
            self.paint_colorbar(painter, area, rect)
        painter.save()
        outer_clip = painter.clipPath() if painter.hasClipping() else None
        painter.setClipRect(area.adjusted(-1, -1, 1, 1), C.Qt.ClipOperation.IntersectClip)
        if self.spec.axes_visible and self.spec.axes_layer == "bottom":
            self.paint_grid(painter, area, rect)
        left, right, bottom, top = self.viewport
        # The painter can redirect a widget to a high-DPI capture or scale an export.
        transform = painter.deviceTransform()
        pixel_width = 1 / hypot(transform.m11(), transform.m12())

        def line_color(index):
            if index < len(self.spec.lines) and self.spec.lines[index].color is not None:
                return G.QColor.fromRgbF(*self.spec.lines[index].color)
            return G.QColor(DEFAULT_STAGE_LINE_COLORS[index % len(DEFAULT_STAGE_LINE_COLORS)])

        find_legend_position = bool(self.spec.legend) and self.spec.legend_location == "best"
        legend_samples = []
        legend_points = []

        def position(x, y):
            return self.point_position(area, x, y)

        if self.spec.raster is not None:
            image = self.spec.raster
            xmin, xmax, ymin, ymax = self.spec.raster_domain or (0.5, image.width() + 0.5, 0.5, image.height() + 0.5)
            first = position(xmin, ymin)
            last = position(xmax, ymax)
            if not self.spec.reverse_y:
                image = image.flipped(C.Qt.Orientation.Vertical)
            painter.drawImage(C.QRectF(first, last).normalized(), image)

        for item in self.spec.paint_order or range(len(self.spec.lines)):
            if isinstance(item, GraphicsBar):
                for (x0, x1, y0, y1), face, edge in item.rectangles():
                    bounds = C.QRectF(position(x0, y0), position(x1, y1)).normalized()
                    if face is not None:
                        painter.fillRect(bounds, G.QColor.fromRgbF(*face, item.alpha))
                    if edge is not None:
                        painter.setPen(G.QPen(G.QColor.fromRgbF(*edge), item.edge_width * POINTS_TO_PIXELS))
                        painter.drawRect(bounds)
                if item.baseline["LineStyle"] == "-":
                    painter.setPen(G.QColor("#555555"))
                    if item.horizontal:
                        painter.drawLine(position(item.base, bottom), position(item.base, top))
                    else:
                        painter.drawLine(position(left, item.base), position(right, item.base))
                continue
            if isinstance(item, GraphicsArea):
                if item.x:
                    ordered = sorted(zip(item.x, item.y, strict=True), key=lambda point: point[0])
                    points = [position(ordered[0][0], item.base)]
                    points.extend(position(x, y) for x, y in ordered)
                    points.append(position(ordered[-1][0], item.base))
                    painter.setPen(C.Qt.PenStyle.NoPen if item.edge is None
                                   else G.QPen(G.QColor.fromRgbF(*item.edge), item.width * POINTS_TO_PIXELS))
                    painter.setBrush(G.QColor.fromRgbF(*item.color, item.alpha))
                    painter.drawPolygon(G.QPolygonF(points))
                    painter.setBrush(C.Qt.BrushStyle.NoBrush)
                continue
            if isinstance(item, GraphicsPatch):
                if ((self.spec.log_x and min(item.x) <= 0) or (self.spec.log_y and min(item.y) <= 0)):
                    continue
                points = [position(log10(x) if self.spec.log_x else x, log10(y) if self.spec.log_y else y)
                          for x, y in zip(item.x, item.y, strict=True)]
                painter.setPen(C.Qt.PenStyle.NoPen if item.edge is None
                               else G.QPen(G.QColor.fromRgbF(*item.edge), item.width * POINTS_TO_PIXELS))
                painter.setBrush(G.QColor.fromRgbF(*item.color, item.alpha))
                painter.drawPolygon(G.QPolygonF(points))
                painter.setBrush(C.Qt.BrushStyle.NoBrush)
                continue
            index, line = item, self.spec.lines[item]
            if not line.visible:
                continue
            color = line_color(index)
            width = (line.width or self.spec.line_width) * POINTS_TO_PIXELS
            appearance = line.appearance
            pen = plot_stroke(color, width, appearance.style, pixel_width)
            for first, last in self.spec.bars(line):
                painter.setPen(G.QPen(color, width))
                start = self.point_position(area, *first, line.right_axis)
                end = self.point_position(area, *last, line.right_axis)
                painter.drawLine(start, end)
                if line.cap_size:
                    half = line.cap_size * POINTS_TO_PIXELS / 2
                    shift = C.QPointF(half, 0) if first[0] == last[0] else C.QPointF(0, half)
                    painter.drawLine(end - shift, end + shift)
            painter.save()
            antialias = G.QPainter.RenderHint.Antialiasing
            smooth = painter.testRenderHint(antialias)
            # Qt rasterizes a solid stroke of at most one device pixel with
            # a fast path, even when a waveform contains many samples.
            thin_stroke = (width <= pixel_width and appearance.style == "-"
                           and not appearance.marker and not self.spec.marker_size)
            if thin_stroke:
                painter.setRenderHint(antialias)
            allow_smoothing = not (smooth or thin_stroke) and len(line.x) <= area.width()
            for segment in self.spec.segments(line):
                points = [self.point_position(area, x, y, line.right_axis) for x, y in segment]
                if allow_smoothing:
                    # Short but steeply oscillating traces can overdraw the same rows many times.
                    travel = sum(abs(last.x() - first.x()) + abs(last.y() - first.y())
                                 for first, last in pairwise(points))
                    painter.setRenderHint(antialias, travel <= 4 * (area.width() + area.height()))
                if find_legend_position:
                    if appearance.style != "none":
                        stride = ceil(len(points) / 128)
                        legend_samples.append(points[::stride] + points[-1:] if stride > 1 else points)
                    elif appearance.marker or self.spec.marker_size:
                        legend_points.extend(points)
                painter.setPen(pen)
                if len(points) == 1:
                    painter.drawPoint(points[0])
                else:
                    painter.drawPolyline(G.QPolygonF(points))
                if appearance.marker or self.spec.marker_size:
                    # Native axes clip marker centers, leaving the full glyph
                    # visible when its center lies on the axis boundary.
                    painter.save()
                    painter.setClipRect(rect, C.Qt.ClipOperation.ReplaceClip)
                    if outer_clip is not None:
                        painter.setClipPath(outer_clip, C.Qt.ClipOperation.IntersectClip)
                    visible_points = [point for point in points if area.contains(point)]
                    if appearance.marker:
                        self.paint_markers(painter, visible_points, appearance, color, width)
                    else:
                        radius = self.spec.marker_size * POINTS_TO_PIXELS / 2
                        for point in visible_points:
                            painter.drawEllipse(point, radius, radius)
                    painter.restore()
            painter.restore()
        for guide in self.spec.guides:
            vertical = guide.dimension == "x"
            right_ruler = self.spec.right_y if not vertical and guide.y_side == "right" else None
            logarithmic = self.spec.log_x if vertical else self.spec.log_y if right_ruler is None else right_ruler.logarithmic
            if logarithmic and guide.value <= 0:
                continue
            coordinate = log10(guide.value) if logarithmic else guide.value
            guide_color = G.QColor.fromRgbF(*guide.color, guide.alpha)
            label_color = G.QColor.fromRgbF(*guide.color)
            painter.setPen(plot_stroke(guide_color, guide.width * POINTS_TO_PIXELS, guide.style, pixel_width))
            metrics = painter.fontMetrics()
            label_width = metrics.horizontalAdvance(guide.label)
            if vertical:
                x = area.left() + area.width() * (coordinate - left) / (right - left)
                painter.drawLine(C.QPointF(x, area.top()), C.QPointF(x, area.bottom()))
                if guide.label and guide.orientation == "aligned":
                    label_x = x + {"left": -metrics.descent() - 3,
                                   "center": (metrics.ascent() - metrics.descent()) / 2,
                                   "right": metrics.ascent() + 3}[guide.horizontal]
                    label_y = {"top": area.top() + label_width + 3,
                               "middle": area.center().y() + label_width / 2,
                               "bottom": area.bottom() - 3}[guide.vertical]
                    painter.save()
                    painter.translate(label_x, label_y)
                    painter.rotate(-90)
                    painter.setPen(label_color)
                    painter.drawText(C.QPointF(), guide.label)
                    painter.restore()
                    continue
                label_x = {"left": x - label_width - 3, "center": x - label_width / 2,
                           "right": x + 3}[guide.horizontal]
                label_y = {"top": area.top() + metrics.height(), "middle": area.center().y(),
                           "bottom": area.bottom() - 3}[guide.vertical]
            else:
                y = self.point_position(area, left, coordinate, right_axis=right_ruler is not None).y()
                painter.drawLine(C.QPointF(area.left(), y), C.QPointF(area.right(), y))
                label_x = {"left": area.left() + 3, "center": area.center().x() - label_width / 2,
                           "right": area.right() - label_width - 3}[guide.horizontal]
                label_y = {"top": y - 3, "middle": y + metrics.ascent() / 2,
                           "bottom": y + metrics.height()}[guide.vertical]
            if guide.label:
                painter.setPen(label_color)
                painter.drawText(C.QPointF(label_x, label_y), guide.label)
        painter.restore()
        annotation_font = painter.font()
        for note in self.spec.annotations:
            if note.units == "data":
                if (self.spec.log_x and note.x <= 0) or (self.spec.log_y and note.y <= 0):
                    continue
                point = position(log10(note.x) if self.spec.log_x else note.x,
                                 log10(note.y) if self.spec.log_y else note.y)
            else:
                point = C.QPointF(area.left() + area.width() * note.x,
                                  area.bottom() - area.height() * note.y)
            painter.save()
            if note.clipping:
                painter.setClipRect(area.adjusted(-1, -1, 1, 1), C.Qt.ClipOperation.IntersectClip)
            painter.translate(point)
            painter.rotate(-note.rotation)
            font = G.QFont(annotation_font)
            if note.font_name is not None:
                font.setFamily(note.font_name)
            font.setBold(note.bold)
            if note.font_size is not None:
                if self.spec.pixel_fonts:
                    font.setPixelSize(max(1, round(note.font_size)))
                else:
                    font.setPointSizeF(note.font_size)
            painter.setFont(font)
            painter.setPen(G.QColor.fromRgbF(*note.color))
            metrics = painter.fontMetrics()
            lines = note.message.split("\n")
            widths = [metrics.horizontalAdvance(line) for line in lines]
            width = max(widths)
            extra_height = (len(lines) - 1) * metrics.lineSpacing()
            alignment = {"left": 0, "center": .5, "right": 1}[note.horizontal]
            baseline = {"top": metrics.ascent(), "bottom": -metrics.descent() - extra_height,
                        "middle": (metrics.ascent() - metrics.descent() - extra_height) / 2,
                        "baseline": 0}[note.vertical]
            if note.background is not None:
                box = C.QRectF(-alignment * width, baseline - metrics.ascent(), width,
                               metrics.height() + extra_height)
                painter.fillRect(box.adjusted(-note.margin, -note.margin, note.margin, note.margin),
                                 G.QColor.fromRgbF(*note.background))
            for index, (line, line_width) in enumerate(zip(lines, widths, strict=True)):
                painter.drawText(C.QPointF(-alignment * line_width,
                                           baseline + index * metrics.lineSpacing()), line)
            painter.restore()
        if self.spec.axes_visible and self.spec.axes_layer == "top":
            self.paint_grid(painter, area, rect)
            self.paint_axis_marks(painter, area, rect)
        if self.spec.legend:
            painter.save()
            painter.setFont(self.legend_font(painter.font()))
            metrics = painter.fontMetrics()
            text_metrics = G.QFontMetricsF(painter.font(), painter.device())
            location = self.spec.legend_location
            legend_space = rect if location.endswith("outside") else area
            if location == "best" and self.plot_aspect() is not None:
                # An aspect-constrained plot can leave space for the full
                # legend beside the data. Measure before choosing its box.
                legend_space = self.available_area(rect, None)
            labels, positions, widths, heights = self.legend_layout(legend_space, text_metrics)
            height = metrics.height()
            line_height = self.legend_line_height(text_metrics)
            font_size = self.legend_point_size()
            size = (sum(widths), sum(heights) + 2)
            key = (C.QRectF(rect), size)
            previous = self.best_legend_layout if retain_legend and location == "best" else None
            if previous is not None and previous[0] == key:
                box = previous[1]
            else:
                box = self.legend_box(area, rect, *size, legend_samples, marker_points=legend_points)
                if retain_legend and location == "best":
                    # Native auto placement stays put through zoom and pan.
                    self.best_legend_layout = (key, box)
            if self.spec.legend_box:
                painter.fillRect(box, G.QColor("#ffffff"))
                edge_width = .5 * POINTS_TO_PIXELS
                painter.setPen(G.QPen(G.QColor("#212121"), edge_width))
                inset = edge_width / 2
                painter.drawRect(box.adjusted(inset, inset, -inset, -inset))
            painter.setClipRect(box, C.Qt.ClipOperation.IntersectClip)
            token_width, _ = self.legend_token_pixels()
            for index, ((row, column), label_lines) in enumerate(zip(positions, labels, strict=True)):
                x = box.left() + sum(widths[:column])
                y = box.top() + 1 + sum(heights[:row])
                line_index = index if self.spec.legend_order is None else self.spec.legend_order[index]
                symbol = self.spec.legend_symbols[index] if self.spec.legend_symbols else None
                marker_width = min(token_width, max(0, widths[column] - self.LEGEND_ENTRY_PADDING))
                token_left = x + self.LEGEND_INSET
                label_x = token_left + marker_width + self.LEGEND_LABEL_GAP
                marker_y = y + heights[row] / 2
                if isinstance(symbol, GraphicsPatch):
                    color = G.QColor.fromRgbF(*symbol.color, symbol.alpha)
                    painter.fillRect(C.QRectF(token_left, marker_y - height / 4, marker_width, height / 2), color)
                else:
                    if isinstance(symbol, AxesGuide):
                        pen = plot_stroke(G.QColor.fromRgbF(*symbol.color, symbol.alpha),
                                          symbol.width * POINTS_TO_PIXELS, symbol.style, pixel_width)
                    else:
                        trace = self.spec.lines[line_index] if line_index < len(self.spec.lines) else None
                        width = ((trace.width if trace else None) or self.spec.line_width) * POINTS_TO_PIXELS
                        pen = plot_stroke(line_color(line_index), width, trace.appearance.style if trace else "-", pixel_width)
                    painter.setPen(pen)
                    painter.drawLine(C.QPointF(token_left, marker_y),
                                     C.QPointF(token_left + marker_width, marker_y))
                    if symbol is None and trace is not None and trace.appearance.marker:
                        point = C.QPointF(token_left + marker_width / 2, marker_y)
                        self.paint_markers(painter, (point,), trace.appearance, pen.color(), pen.widthF())
                painter.setPen(G.QColor("#161616"))
                # The native baseline is half the legend point size below the symbol center.
                baseline = marker_y + (font_size - (len(label_lines) - 1) * line_height) / 2
                for label in label_lines:
                    text_width = max(0, widths[column] - marker_width - self.LEGEND_ENTRY_PADDING)
                    display = (label if text_metrics.horizontalAdvance(label) <= text_width
                               else text_metrics.elidedText(label, C.Qt.TextElideMode.ElideRight, text_width))
                    painter.drawText(C.QPointF(label_x, baseline), display)
                    baseline += line_height
            painter.restore()

        self.paint_data_tips(painter, rect, area)

    def paint_ruler_exponents(self, painter, area, x_tick_baseline, pen):
        superscript = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
        metrics = painter.fontMetrics()
        for dimension in ("x", "y", "right"):
            exponent = self.ruler_exponent(dimension)
            if not exponent:
                continue
            label = "×10" + str(exponent).translate(superscript)
            width = metrics.horizontalAdvance(label)
            if dimension == "x":
                side = -1 if self.spec.x_axis_location == "top" else 1
                x, y = area.right() - width, x_tick_baseline + side * metrics.height()
                color = self.spec.x_color
            else:
                right = dimension == "right" or self.spec.y_axis_location == "right"
                x = area.right() - width if right else area.left()
                y = area.top() - 4
                color = self.spec.right_y.color if dimension == "right" else self.spec.y_color
            painter.setPen(axis_pen(pen, color))
            painter.drawText(C.QPointF(x, y), label)

    def paint_colorbar(self, painter, area, rect):
        bar = self.spec.colorbar
        painter.save()
        painter.setFont(bar.font())
        metrics = G.QFontMetricsF(painter.font())
        thickness = (max(12, min(22, area.width() * .09)) if not bar.horizontal else 20)
        outside = bar.location.endswith("outside")
        offset = 10 if outside else max(10, bar.outside_extent() - thickness - 7)
        if bar.horizontal:
            above = bar.location.startswith("north")
            if outside and self.spec.axes_visible and above == (self.spec.x_axis_location == "top"):
                if self.display_ticks("x", rect)[1]:
                    offset += max(18, metrics.height() + 6) + self.tick_rotation_space(metrics, rect)
                offset += self.x_label_margin()
            y = (area.top() - offset - thickness if outside else area.top() + offset) if above else (
                 area.bottom() + offset if outside else area.bottom() - offset - thickness)
            bounds = C.QRectF(area.left(), y, area.width(), thickness)
            extent = bounds.width()
        else:
            left = bar.location.startswith("west")
            if outside and self.spec.axes_visible and left == (self.spec.y_axis_location == "left"):
                if labels := self.display_ticks("y", rect)[1]:
                    offset += self.y_tick_width(metrics, labels, self.spec.y_tick_rotation)
                if self.spec.y_label:
                    offset += 18 + self.label_extra("y_label")
            x = (area.left() - offset - thickness if outside else area.left() + offset) if left else (
                 area.right() + offset if outside else area.right() - offset - thickness)
            bounds = C.QRectF(x, area.top(), thickness, area.height())
            extent = bounds.height()
        painter.drawImage(bounds, bar.ramp)
        painter.setPen(G.QPen(G.QColor("#212121"), .5))
        painter.drawRect(bounds)
        label_width = 0
        low, high = bar.limits
        for value, label in bar.labels_for_extent(extent, metrics):
            if not low <= value <= high:
                continue
            fraction = np.log(value/low)/np.log(high/low) if bar.logarithmic else (value - low) / (high - low)
            width = metrics.horizontalAdvance(label)
            label_width = max(label_width, width)
            if bar.horizontal:
                side = -1 if above else 1
                x = bounds.left() + fraction * bounds.width()
                y = bounds.top() if above else bounds.bottom()
                painter.drawLine(C.QPointF(x, y), C.QPointF(x, y - 5 * side))
                y += -4 if above else metrics.ascent() + 4
                painter.drawText(C.QPointF(x - width / 2, y), label)
            else:
                side = -1 if left else 1
                y = bounds.bottom() - fraction * bounds.height()
                x = bounds.left() if left else bounds.right()
                painter.drawLine(C.QPointF(x, y), C.QPointF(x - 5 * side, y))
                x += -width - 4 if left else 4
                painter.drawText(C.QPointF(x, y + (metrics.ascent() - metrics.descent()) / 2), label)
        if bar.label:
            if bar.horizontal:
                y = bounds.top() - metrics.height() - 6 if above else bounds.bottom() + metrics.height() + 6
                painter.drawText(C.QPointF(bounds.center().x() - metrics.horizontalAdvance(bar.label) / 2, y), bar.label)
            else:
                x = bounds.left() - label_width - 8 if left else bounds.right() + label_width + metrics.height() + 8
                painter.translate(x, bounds.center().y())
                painter.rotate(-90)
                painter.drawText(C.QPointF(-metrics.horizontalAdvance(bar.label) / 2, 0), bar.label)
        painter.restore()


def raster_spec(axis):
    raster = mapped_raster(axis) if axis.indexed_raster is not None else axis.raster
    colorbar = None
    if axis.colorbar is not None:
        data_limits = axis.indexed_raster[1] if axis.indexed_raster is not None else axis.surface_color_limits
        if data_limits is None or axis.colormap is None:
            raise Unsupported("A linked colorbar requires a scaled image and an explicit colormap")
        handle = axis.colorbar
        label = handle.label["String"]
        if not isinstance(label, str):
            raise Unsupported("Colorbar label must be scalar text")
        limits = data_limits if handle.limits is None else handle.limits
        palette = axis.colormap
        if limits != data_limits:
            ratio = (np.linspace(*limits, 512) - data_limits[0]) / (data_limits[1] - data_limits[0])
            steps = (np.clip(ratio, 0, 1) * len(palette)).astype(int).clip(max=len(palette) - 1)
            palette = palette[steps]
        horizontal = handle.location.startswith(("north", "south"))
        pixels = palette[None, :, :] if horizontal else palette[::-1, None, :]
        colorbar = PlotColorbar(qt_image(image_pixels(pixels)), limits, label, handle.location, handle.ticks,
                               handle.labels, handle.font_size, handle.font_name, axis.color_scale == "log")
    image = qt_image(raster) if raster is not None else None
    if image is not None and hasattr(axis.raster_handle, "alpha"):
        image.setAlphaChannel(qt_image(image_pixels(axis.raster_handle.alpha.astype(float))))
    return image, colorbar


def automatic_bounds(values, logarithmic):
    if not values:
        return (-1, 0) if logarithmic else (0, 1)
    return padded_plot_bounds(values) if logarithmic else tick_aligned_bounds(min(values), max(values))


def fit(spec):
    points = [(point, line.right_axis) for line in spec.lines for segment in spec.segments(line) for point in segment]
    points.extend((point, line.right_axis) for line in spec.lines for bar in spec.bars(line) for point in bar)
    for item in spec.paint_order:
        if isinstance(item, GraphicsArea) and item.x:
            points.extend((point, False) for point in zip(item.x, item.y, strict=True))
            points.append(((item.x[0], item.base), False))
        if isinstance(item, GraphicsBar):
            points.extend((point, False) for (x0, x1, y0, y1), _, _ in item.rectangles()
                          for point in ((x0, y0), (x1, y1)))
    xs = [x for (x, _), _ in points]
    ys = [y for (_, y), right in points if not right]
    for values, dimension, logarithmic in ((xs, "x", spec.log_x), (ys, "y", spec.log_y)):
        guides = guide_values(spec.guides, dimension, logarithmic)
        values.extend(map(log10, guides) if logarithmic else guides)

    return (*(spec.x_domain or automatic_bounds(xs, spec.log_x)),
            *(spec.y_domain or automatic_bounds(ys, spec.log_y)))


def paint_order(axis):
    indices = {line: index for index, line in enumerate(axis.vectors)}
    return tuple(indices[item] if isinstance(item, GraphicsLine) else item
                 for child in axis.paint_order
                 for item in (child.parts if isinstance(child, GraphicsBoxChart) else (child,))
                 if isinstance(item, (GraphicsLine, GraphicsPatch, GraphicsBar, GraphicsArea))
                 and (isinstance(item, GraphicsLine) or getattr(item, "visible", True)))


def prepare_axes(axes, specs, revision, *, toolbar_axes=()):
    views = [(axis, PlotView.prepare(axis.plot_view, specs[key], revision), key in toolbar_axes)
             for key, axis in axes.items()]

    def commit():
        for axis, view, toolbar_visible in views:
            axis.plot_view = view
            axis.set_toolbar_visible(toolbar_visible)
            axis.update()

    return commit


def transformed_domain(bounds, logarithmic):
    if bounds is None or not logarithmic:
        return bounds
    if not all(isfinite(value) and value > 0 for value in bounds):
        raise Unsupported("Logarithmic plot limits must be finite and positive")
    return tuple(log10(value) for value in bounds)


def staged_plot_spec(axis):
    surfaces = [item for item in axis.paint_order if isinstance(item, GraphicsSurface)]
    if surfaces:
        from surface_geometry import project_surface

        if (len(surfaces) != 1 or len(axis.paint_order) != 1 or axis.raster_handle is not None
                or axis.x_scale != "linear" or axis.y_scale != "linear" or axis.reverse_y
                or axis.right_y is not None or axis.x_bounds is not None or axis.y_bounds is not None
                or axis.colorbar is not None or axis.annotations or axis.guides or axis.legend):
            raise Unsupported("The orthographic surface preview requires a single linear mesh with automatic limits")
        if axis.data_aspect_mode == "manual" or axis.plot_box_aspect_mode == "manual":
            raise Unsupported("Three-dimensional manual aspect ratios are not linked")
        if axis.grid or axis.x_grid or axis.y_grid or axis.z_grid or axis.x_minor_grid or axis.y_minor_grid or axis.z_minor_grid:
            raise Unsupported("Three-dimensional grid rendering is not linked")
        surface = surfaces[0]
        faces = project_surface(surface.vertices, surface.colors, *(axis.view_angles or (0, 90)),
                                axis.colormap, axis.surface_color_limits)
        patches = tuple(GraphicsPatch(None, tuple(points[:, 0]), tuple(points[:, 1]), tuple(color),
                                      1., False, (0., 0., 0.)) for points, color in faces)
        x_bounds = padded_plot_bounds([x for patch in patches for x in patch.x]) if patches else (0, 1)
        y_bounds = padded_plot_bounds([y for patch in patches for y in patch.y]) if patches else (0, 1)
        return PlotSpec(axis.title, x_domain=x_bounds, y_domain=y_bounds, paint_order=patches,
                        axes_visible=False, equal_data_units=True, background=axis.background)
    if axis.data_aspect_mode == "manual" and axis.plot_box_aspect_mode == "manual":
        raise Unsupported("Simultaneous manual data and plot-box aspect ratios require adjustable limits")
    if axis.view_angles not in (None, (0., 90.)):
        raise Unsupported("A three-dimensional view requires a linked surface")
    labels = (*axis.x_tick_labels, *axis.y_tick_labels,
              *(axis.right_y.y_tick_labels if axis.right_y is not None else ()))
    if axis.axes_visible and axis.tick_label_interpreter != "none" and any(
            label and (axis.tick_label_interpreter == "latex" or re.search(r"[\\_^{}]", label)) for label in labels):
        raise Unsupported("Qt tick labels require literal text or plain TeX labels without markup")
    scaled = [line for line in axis.vectors if line.color_value is not None]
    if scaled:
        if axis.colormap is None or axis.surface_color_limits is None:
            raise Unsupported("Scatter scalar colors require a colormap and color limits")
        colors = map_colors(axis, np.asarray([line.color_value for line in scaled]), axis.surface_color_limits)
        for line, color in zip(scaled, colors, strict=True):
            line.color = tuple(color)
            if line.appearance.marker_face:
                line.appearance = replace(line.appearance, marker_face=(*color, line.appearance.marker_face[-1]))
    raster, colorbar = raster_spec(axis)
    log_x, log_y = axis.x_scale == "log", axis.y_scale == "log"
    if (log_x or log_y) and (raster is not None or axis.data_aspect_mode == "manual"):
        raise Unsupported("Logarithmic raster and equal-data-unit plots are not linked")
    if (log_x or log_y) and any(isinstance(item, GraphicsArea) for item in axis.paint_order):
        raise Unsupported("Area plots require linear axes")
    bars = [item for item in axis.paint_order if isinstance(item, GraphicsBar)]
    if bars and ((log_x or log_y) or any(item.baseline["LineStyle"] not in ("-", "none") for item in bars)):
        raise Unsupported("Bar plots require linear axes and a solid or hidden baseline")
    x_ticks, x_labels = graphics_tick_labels(axis, "x")
    y_ticks, y_labels = graphics_tick_labels(axis, "y", "left")
    if axis.x_tick_label_mode is None and not x_labels:
        x_labels = tuple(format(tick, "g") for tick in x_ticks)
    if axis.y_tick_label_mode is None and not y_labels:
        y_labels = tuple(format(tick, "g") for tick in y_ticks)
    automatic_rulers = tuple(dimension for dimension in ("x", "y")
        if not getattr(axis, f"{dimension}_ticks")
        and not getattr(axis, f"{dimension}_ticks_manual")
        and getattr(axis, f"{dimension}_tick_label_mode") != "manual")
    empty_data = all(isinstance(item, AxesAnnotation) or isinstance(item, GraphicsLine) and not len(item.x)
                     for item in axis.paint_order)
    if empty_data and raster is None and axis.axes_visible and not (log_x or log_y):
        if not axis.x_ticks_manual and axis.x_tick_label_mode is None and not x_ticks:
            x_ticks = tuple(np.linspace(*graphics_get_limits(axis, "x_bounds"), 11))
            x_labels = tuple(format(tick, "g") for tick in x_ticks)
        if not axis.y_ticks_manual and axis.y_tick_label_mode is None and not y_ticks:
            y_ticks = tuple(np.linspace(*graphics_get_limits(axis, "y_bounds", "left"), 6))
            y_labels = tuple(format(tick, "g") for tick in y_ticks)
    right_y = axis.right_y
    right_ruler = None
    if right_y is not None:
        if (raster is not None or axis.data_aspect_mode == "manual"
                or any(not isinstance(item, (GraphicsLine, AxesGuide)) for item in axis.paint_order)):
            raise Unsupported("Dual Y rulers link ordinary plots and reference lines")
        log_right = right_y.y_scale == "log"
        if log_right and right_y.y_bounds is None:
            coordinates = [log10(y) for line in axis.vectors if line.y_side == "right"
                           for y in line.y if isfinite(y) and y > 0]
            coordinates.extend(map(log10, guide_values(axis.guides, "y", True, "right")))
            bounds = padded_plot_bounds(coordinates) if coordinates else (-1, 0)
        else:
            bounds = transformed_domain(graphics_get_limits(axis, "y_bounds", "right"), log_right)
        raw_ticks = right_y.y_ticks
        if not raw_ticks and not right_y.y_ticks_manual:
            raw_ticks = tuple(np.linspace(*bounds, 5))
        if log_right and right_y.y_ticks and any(tick <= 0 for tick in raw_ticks):
            raise Unsupported("Logarithmic right Y ticks must be positive")
        ticks = tuple(log10(tick) for tick in raw_ticks) if log_right and right_y.y_ticks else raw_ticks
        _, labels = graphics_tick_labels(axis, "y", "right")
        if right_y.y_tick_label_mode != "manual" and not labels:
            labels = tuple(format(10 ** tick if log_right else tick, "g") for tick in ticks)
        if (labels and len(labels) != len(ticks)) or not all(isfinite(tick) for tick in ticks):
            raise Unsupported("Right Y ticks require finite coordinates and matching labels")
        right_ruler = PlotYRuler(tuple(bounds), log_right, right_y.reverse_y, ticks, labels, right_y.y_label,
                                right_y.y_color, right_y.label_sizes.get("y_label"), right_y.y_tick_rotation,
                                right_y.label_fonts.get("y_label", {}).copy(),
                                automatic=not right_y.y_ticks and not right_y.y_ticks_manual
                                and right_y.y_tick_label_mode != "manual")
    labels, legend_order, legend_symbols = axis.legend, None, ()
    if axis.legend_handles is not None:
        indices = {line: index for index, line in enumerate(axis.vectors)}
        entries = [(label, handle) for label, handle in zip(labels, axis.legend_handles, strict=True)
                   if is_graphics(handle)]
        labels = tuple(label for label, _ in entries)
        legend_order = tuple(indices.get(handle, 0) for _, handle in entries)
        legend_symbols = tuple(None if handle in indices else handle for _, handle in entries)
    if axis.legend_handle is not None:
        if not axis.legend_handle.visible:
            labels, legend_order, legend_symbols = (), None, ()
        elif axis.legend_handle.reverse:
            labels = labels[::-1]
            legend_symbols = legend_symbols[::-1]
            legend_order = (tuple(range(len(labels) - 1, -1, -1))
                            if legend_order is None else legend_order[::-1])
    ruler_exponents = {}
    for dimension, role, side, state in (("x", "x", "left", axis), ("y", "y", "left", axis),
                                         ("right", "y", "right", right_y)):
        if state is None or getattr(state, f"{role}_scale") != "linear":
            continue
        ticks = getattr(state, f"{role}_ticks")
        ticks_hidden = getattr(state, f"{role}_ticks_manual") and not ticks
        if not ticks_hidden and getattr(state, f"{role}_tick_label_mode") != "manual":
            ruler = axis.rulers.get((role.upper(), side))
            ruler_exponents[dimension] = ruler.exponent if ruler is not None else None
    x_bounds = tuple(graphics_get_limits(axis, "x_bounds")) if bars else axis.x_bounds
    y_bounds = tuple(graphics_get_limits(axis, "y_bounds", "left")) if bars else axis.y_bounds
    return PlotSpec(axis.title, axis.x_label, axis.y_label, axis.grid,
                       tuple(Line.from_vectors(line.x, line.y, color=line.color, width=line.width,
                                               appearance=line.appearance, visible=line.visible,
                                               bars=line.error_arms, cap_size=line.cap_size or 0,
                                               data_tip_rows=line.data_tip_template["DataTipRows"]
                                               if line.data_tip_template else (), right_axis=line.y_side == "right")
                             for line in axis.vectors),
                       axis.line_width, labels, log_x=log_x, log_y=log_y,
                       x_domain=transformed_domain(x_bounds, log_x),
                       y_domain=transformed_domain(y_bounds, log_y), legend_order=legend_order,
                       legend_location=axis.legend_location, legend_box=axis.legend_box,
                       legend_orientation=axis.legend_handle.orientation if axis.legend_handle is not None else "vertical",
                       legend_columns=axis.legend_handle.columns if axis.legend_handle is not None else None,
                       legend_symbols=legend_symbols,
                       legend_font_size=axis.legend_handle.font_size if axis.legend_handle is not None else None,
                       legend_font_name=axis.legend_handle.font_name if axis.legend_handle is not None else "Helvetica",
                       legend_token_size=axis.legend_handle.item_token_size if axis.legend_handle is not None else (30, 18),
                       annotations=tuple(replace(note, owner=None) for note in axis.annotations if note.visible),
                       equal_data_units=axis.equal_data_units,
                       data_aspect=axis.data_aspect_ratio[:2] if axis.data_aspect_mode == "manual" else None,
                       box_aspect=(axis.plot_box_aspect_ratio[0] / axis.plot_box_aspect_ratio[1]
                                   if axis.plot_box_aspect_mode == "manual" else None),
                       guides=tuple(axis.guides), paint_order=paint_order(axis),
                       raster=raster, reverse_y=axis.reverse_y, boxed=axis.boxed,
                       axes_visible=axis.axes_visible, colorbar=colorbar, raster_domain=axis.raster_domain,
                       background=((axis.background or (1., 1., 1.)) if axis.figure is None
                                   and not axis.background_transparent else axis.background),
                       x_grid=False if axis.x_ticks_manual and not x_ticks else axis.x_grid,
                       y_grid=False if axis.y_ticks_manual and not y_ticks else axis.y_grid,
                       grid_alpha=axis.grid_alpha, minor_grid_alpha=axis.minor_grid_alpha,
                       x_minor_grid=axis["XMinorGrid"] == "on", y_minor_grid=axis["YMinorGrid"] == "on",
                       x_minor_tick=axis["XMinorTick"] == "on", y_minor_tick=axis["YMinorTick"] == "on",
                       x_minor_ticks=axis.x_minor_ticks, y_minor_ticks=axis.y_minor_ticks, x_ticks=x_ticks, x_tick_labels=x_labels, x_tick_rotation=axis.x_tick_rotation,
                       x_axis_location=axis.x_axis_location, y_axis_location=axis.y_axis_location,
                       automatic_rulers=automatic_rulers, ruler_exponents=ruler_exponents,
                       y_tick_rotation=axis.y_tick_rotation, y_ticks=y_ticks, y_tick_labels=y_labels,
                       label_sizes=axis.label_sizes.copy(),
                       label_fonts={**{name: settings.copy() for name, settings in axis.label_fonts.items()},
                                    "title": {"FontWeight": "bold", **axis.label_fonts.get("title", {})}},
                       title_alignment=axis.title_alignment or "center", title_position=axis.title_position,
                       label_pixel_offsets=axis.label_pixel_offsets.copy(),
                       tick_font_name=axis.tick_font_name, tick_font_size=axis.tick_font_size,
                       pixel_fonts=axis.figure is None,
                       tick_length=axis.tick_lengths[0] if axis.tick_lengths is not None else .01,
                       tick_direction=axis.tick_direction,
                       axes_layer=axis.axes_layer, axis_stroke_width=axis["LineWidth"],
                       default_interactivity=axis.default_interactivity, interactions=axis.interactions, right_y=right_ruler,
                       x_color=axis.x_color or (.15, .15, .15), y_color=axis.y_color or (.15, .15, .15))


def axes_geometry_for_measurement(axis):
    application = G.QGuiApplication.instance()
    if not isinstance(application, G.QGuiApplication):
        raise NumericalError("Measuring axes margins requires an active Qt application.")
    if axis.pixel_position is not None:
        width, height = axis.pixel_position[2:]
    elif axis.figure is not None:
        width, height = axis.figure.position[2:]
    elif axis.geometry is not None:
        _, _, width, height = axis.geometry(axis, False)
    else:
        raise NumericalError("No axes geometry is available for margin measurement.")
    return C.QRectF(0, 0, width, height), application.font()


def axes_tight_inset(axis):
    """Space reserved by the Qt renderer, in left, bottom, right, top order."""
    rectangle, font = axes_geometry_for_measurement(axis)
    view = PlotView.prepare(None, staged_plot_spec(axis), None)
    area = view.available_area(rectangle, G.QFontMetrics(font))
    return np.asarray([area.left() - rectangle.left(), rectangle.bottom() - area.bottom(),
                       rectangle.right() - area.right(), area.top() - rectangle.top()])


def axes_label_measurement(label):
    """Return the Qt paint anchor and ink bounds in bottom-left axes pixels."""
    text = label["String"]
    if not text:
        return np.zeros(3), np.zeros(4)
    role, axis = label.role, label.owner
    if role == "z_label" or label.side == "right":
        raise Unsupported("Pixel extents link the title and primary 2-D axis labels")
    rectangle, font = axes_geometry_for_measurement(axis)
    view = PlotView.prepare(None, staged_plot_spec(axis), None)
    area = view.plot_area(rectangle, G.QFontMetrics(font))
    if area.isEmpty() or role != "title" and not view.spec.axes_visible:
        return np.zeros(3), np.zeros(4)
    label_metrics = G.QFontMetrics(view.styled_label_font(
        G.QFont(font), view.spec.label_sizes.get(role), view.spec.label_fonts.get(role, {}), view.spec.tick_font_name))
    if role == "title":
        lines = list(view.title_text(area, label_metrics, 0))
        anchor = lines[0][0]
        bounds = C.QRectF()
        for point, line in lines:
            if line:
                bounds = bounds.united(C.QRectF(label_metrics.tightBoundingRect(line)).translated(point))
    else:
        x, y, angle = view.axis_label_position(area, G.QFontMetrics(view.tick_font(G.QFont(font))), role, rectangle)
        anchor = C.QPointF(x, y)
        transform = G.QTransform().translate(x, y).rotate(angle)
        bounds = C.QRectF()
        for point, line in view.axis_label_lines(role, label_metrics):
            if line:
                ink = C.QRectF(label_metrics.tightBoundingRect(line)).translated(point)
                bounds = bounds.united(transform.mapRect(ink))
    position = np.asarray([anchor.x() - area.left(), area.bottom() - anchor.y(), 0])
    extent = (np.zeros(4) if bounds.isEmpty() else
              np.asarray([bounds.left() - area.left(), area.bottom() - bounds.bottom(),
                          bounds.width(), bounds.height()]))
    return position, extent


def plot_geometry(widget_ref):
    def geometry(axis, inner, frame=None):
        widget = widget_ref()
        if widget is None:
            raise Unsupported("Plot geometry is unavailable after closing its axis")
        rect = C.QRectF(widget.rect())
        if inner:
            # MATLAB InnerPosition is the allocated plot rectangle before an aspect constraint.
            view = PlotView.prepare(None, staged_plot_spec(axis), None)
            rect = view.available_area(rect, widget.fontMetrics())
        if frame is not None:
            parent = widget.window() if frame == "window" else widget.parentWidget()
            if parent is not None:
                origin = widget.mapTo(parent, C.QPoint(0, 0))
                return np.asarray([origin.x() + rect.left() + 1,
                                   parent.height() - origin.y() - rect.bottom() + 1,
                                   rect.width(), rect.height()])
        return np.asarray([rect.x(), rect.y(), rect.width(), rect.height()])
    return geometry


def graphics_at_view(stage, widget):
    """Snapshot the current view before the MATLAB-authored Studio handoff."""
    view = widget.plot_view
    spec = view.spec
    x = view.viewport[:2]
    y = view.viewport[2:]
    right = stage.right_y
    if right is not None:
        bounds = view.right_viewport or spec.right_y.limits
        right = replace(right, y_bounds=tuple(10 ** bound for bound in bounds) if spec.right_y.logarithmic else bounds)
    return replace(stage, x_bounds=tuple(10 ** bound for bound in x) if spec.log_x else x,
                   y_bounds=tuple(10 ** bound for bound in y) if spec.log_y else y, right_y=right,
                   labels={}, rulers={}, resize_callback=None)


def resize_plot(axis):
    def resize(view):
        if view.spec.log_x or view.spec.log_y:
            raise Unsupported("Size callbacks on logarithmic axes are not linked")
        left, right, bottom, top = view.viewport
        axis.x_bounds, axis.y_bounds = (left, right), (bottom, top)
        if axis.panel is not None and axis.panel.resize_callback is not None:
            axis.panel.resize_callback.function(axis.panel, {})
        if axis.resize_callback is not None:
            axis.resize_callback.function(axis, {})
        spec = staged_plot_spec(axis)
        default = view.default_viewport or fit(view.spec)
        original_x, original_y = view.viewport[:2], view.viewport[2:]
        view.spec, view.viewport = spec, fit(spec)
        x_default = view.viewport[:2] if original_x == default[:2] else default[:2]
        y_default = view.viewport[2:] if original_y == default[2:] else default[2:]
        view.default_viewport = (*x_default, *y_default)
        view.right_viewport = spec.right_y.limits if spec.right_y is not None else None
    return resize


def notify_y_limits(axis, bounds, peers=()):
    data = tuple(10 ** bound for bound in bounds) if axis.y_scale == "log" else bounds
    graphics_limits(axis, "y_bounds", data, side="left")
    updated = graphics_get_limits(axis, "y_bounds", "left")
    for peer, widget_ref in peers:
        widget = widget_ref()
        if widget is not None:
            view = widget.plot_view
            view.viewport = (*view.viewport[:2], *graphics_get_limits(peer, "y_bounds", "left"))
            widget.update()
    return transformed_domain(updated, axis.y_scale == "log")


def notify_linked_x_limits(axis, peers, bounds):
    graphics_limits(axis, "x_bounds", bounds)
    for _, widget_ref in peers:
        widget = widget_ref()
        if widget is not None:
            view = widget.plot_view
            view.viewport = (*bounds, *view.viewport[2:])
            widget.update()


def renderer_for_callback(callback, node, palette=None):
    """Run a generated MATLAB renderer against isolated graphics state."""
    if isinstance(callback, RendererFactory):
        callback = callback.create()
    config = node["Configuration"]
    if palette is not None:
        palette = np.asarray(palette)
        if (palette.ndim != 2 or palette.shape[1] != 3 or not len(palette)
                or palette.dtype.kind not in "iuf" or not np.all((palette >= 0) & (palette <= 1))):
            raise Unsupported("Invalid declared MATLAB graphics palette")

    def labels(key):
        values = config.get(key, [])
        if isinstance(values, str):
            values = [values]
        return values or (node["AxisIds"] if key == "AxisTitles" else [""] * len(node["AxisIds"]))

    defaults = dict(zip(node["AxisIds"], zip(labels("AxisTitles"), labels("XLabels"), labels("YLabels"), strict=True),
                        strict=True))

    axis_names = tuple(defaults)

    def prepare(wrapper, model, revision):
        axes = {axis.objectName(): axis for axis in wrapper.findChildren(Axis)}
        if axes.keys() != defaults.keys():
            raise Unsupported("Renderer axes must match the declaration")
        auxiliary = wrapper.property("auxiliaryPlot")
        # MATLAB's auxiliary windows start with ordinary untitled UIAxes.
        staging = {name: GraphicsAxis() if auxiliary else GraphicsAxis(*titles)
                   for name, titles in defaults.items()}
        stack = None
        stacked = config.get("Layout") == "stack"
        if stacked and not auxiliary:
            stack = next((layout for layout in wrapper.findChildren(W.QVBoxLayout)
                          if all(layout.indexOf(axis) >= 0 for axis in axes.values())), None)
            if stack is None:
                raise Unsupported("Stacked renderer axes must share one vertical layout")
        for row, (name, stage) in enumerate(staging.items(), start=1):
            widget = axes[name]
            if widget.graphics_snapshot is not None:
                previous = widget.graphics_snapshot(widget)
                # Native axes retain explicit minor-grid settings across rerenders.
                stage.x_minor_grid = previous.x_minor_grid
                stage.y_minor_grid = previous.y_minor_grid
                stage.z_minor_grid = previous.z_minor_grid
                stage.x_minor_tick = previous.x_minor_tick
                stage.y_minor_tick = previous.y_minor_tick
            if palette is not None:
                stage.color_order = palette.copy()
            if stacked:
                stage.layout = GraphicsAxisLayout(row, row, len(staging))
            stage.geometry = plot_geometry(ref(axes[name]))
            if len(axes) == 1:
                stage.panel = GraphicsPanel()
        token = GRAPHICS_PALETTE.set(palette)
        try:
            callback(staging, model)
        finally:
            GRAPHICS_PALETTE.reset(token)
        for axis in staging.values():
            if axis.tight:
                axis.x_bounds, axis.y_bounds = graphics_tight_bounds(axis.vectors)
        widgets = {id(stage): ref(axes[name]) for name, stage in staging.items()}
        links = {}
        for name, stage in staging.items():
            for dimension, group in (("x", stage.linked_x_axes), ("y", stage.linked_y_axes)):
                if any(id(peer) not in widgets or getattr(peer, f"{dimension}_scale") != "linear"
                       or dimension == "y" and peer.right_y is not None for peer in group):
                    raise Unsupported("Linked axes must belong to the same renderer and have linear linked rulers")
                links[(name, dimension)] = tuple((peer, widgets[id(peer)]) for peer in group if peer is not stage)
        hidden = set()
        if stack is not None:
            for stage in staging.values():
                for covered_name in axis_names[stage.layout.row:stage.layout.end]:
                    covered = staging[covered_name]
                    if covered.axes_visible or covered.layout.end != covered.layout.row:
                        raise Unsupported("An axis row span requires each covered axis to be off and unspanned")
                    hidden.add(covered_name)
        specs = {name: staged_plot_spec(stage) for name, stage in staging.items()}
        toolbar_axes = {name for name, stage in staging.items() if stage.toolbar.visible}
        apply = prepare_axes(axes, specs, revision, toolbar_axes=toolbar_axes)

        def commit():
            apply()
            for name, stage in staging.items():
                axes[name].graphics_snapshot = partial(graphics_at_view, stage)
                if stack is not None:
                    widget = axes[name]
                    weights = config.get("RowWeights")
                    stretch = (int(sum(weights[stage.layout.row-1:stage.layout.end])) if weights
                               else stage.layout.end - stage.layout.row + 1 if hidden else 0)
                    stack.setStretchFactor(widget, stretch)
                    widget.setHidden(name in hidden)
                if links[(name, "x")]:
                    axes[name].plot_view.x_limits_changed = (
                        lambda bounds, axis=stage, peers=links[(name, "x")]:
                        notify_linked_x_limits(axis, peers, bounds))
                if stage.y_limit_listeners or links[(name, "y")]:
                    axes[name].plot_view.y_limits_changed = (
                        lambda bounds, axis=stage, peers=links[(name, "y")]: notify_y_limits(axis, bounds, peers))
                if stage.resize_callback is not None or (stage.panel is not None and stage.panel.resize_callback is not None):
                    axes[name].plot_view.size_changed = resize_plot(stage)
        return commit
    return prepare
