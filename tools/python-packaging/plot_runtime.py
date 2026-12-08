"""Shared Qt plotting and prepared viewport updates."""
from dataclasses import dataclass, field, replace
from math import cos, isfinite, log10, radians, sin
import re
from weakref import ref

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from graphics_colors import DEFAULT_STAGE_LINE_COLORS, GRAPHICS_PALETTE
from graphics_raster import image_pixels, qt_image
from matlab_subset import AxesAnnotation, AxesGuide, AxisInteraction, GraphicsSurface, GraphicsArea, GraphicsAxis, GraphicsAxisLayout, GraphicsBar, GraphicsBoxChart, GraphicsLine, GraphicsPanel, GraphicsPatch, LineAppearance, NumericalError, graphics_tight_bounds, graphics_limits, graphics_get_limits, graphics_tick_labels, padded_plot_bounds, mapped_raster, is_graphics
from matlab_values import RendererFactory
from workbench import Axis, Unsupported


def axis_pen(pen, color):
    result = G.QPen(pen)
    if color is not None:
        result.setColor(G.QColor(0, 0, 0, 0) if color == "none" else G.QColor.fromRgbF(*color))
    return result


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
    colorbar: tuple | None = None
    legend_order: tuple | None = None
    legend_location: str = "best"
    legend_box: bool = True
    legend_orientation: str = "vertical"
    legend_columns: int | None = None
    legend_symbols: tuple = ()
    legend_font_size: float | None = None
    raster_domain: tuple | None = None
    background: tuple | None = None
    x_grid: bool | None = None
    y_grid: bool | None = None
    grid_alpha: float = .15
    minor_grid_alpha: float = .15
    x_minor_grid: bool = False
    y_minor_grid: bool = False
    x_minor_ticks: tuple = ()
    y_minor_ticks: tuple = ()
    x_ticks: tuple = ()
    x_tick_labels: tuple = ()
    x_tick_rotation: float = 0.
    y_ticks: tuple = ()
    y_tick_labels: tuple = ()
    y_tick_rotation: float = 0.
    x_axis_location: str = "bottom"
    y_axis_location: str = "left"
    label_sizes: dict = field(default_factory=dict)
    label_fonts: dict = field(default_factory=dict)
    title_alignment: str | None = None
    title_position: tuple | None = None
    label_pixel_offsets: dict = field(default_factory=dict)

    tick_font_name: str | None = None
    tick_font_size: float | None = None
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


@dataclass
class PlotView:
    spec: PlotSpec
    revision: object
    viewport: tuple
    size_changed: object = None
    y_limits_changed: object = None
    x_limits_changed: object = None
    right_viewport: tuple | None = None

    @classmethod
    def prepare(cls, previous, spec, revision):
        same_revision = previous is not None and previous.revision == revision
        bounds = previous.viewport if same_revision else fit(spec)
        right_bounds = spec.right_y.limits if spec.right_y is not None else None
        if right_bounds is not None and same_revision and previous.right_viewport is not None:
            right_bounds = previous.right_viewport
        return cls(spec, revision, bounds, right_viewport=right_bounds)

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

    def zoom(self, fraction_x, fraction_y, steps):
        left, right, bottom, top = self.viewport
        factor = 1.2 ** max(-10, min(10, -steps))
        x = left + (right - left) * fraction_x

        def scaled_limits(lower, upper, reversed_axis):
            fraction = 1 - fraction_y if reversed_axis else fraction_y
            center = lower + (upper - lower) * fraction
            return center + (lower - center) * factor, center + (upper - center) * factor

        y_limits = scaled_limits(bottom, top, self.spec.reverse_y)
        if self.spec.right_y is not None:
            right_bottom, right_top = self.right_viewport or self.spec.right_y.limits
            self.right_viewport = scaled_limits(right_bottom, right_top, self.spec.right_y.reversed)
        x_limits = (x + (left - x) * factor, x + (right - x) * factor)
        self.set_limits(x_limits, y_limits)

    def restore_limits(self):
        left, right, bottom, top = fit(self.spec)
        self.right_viewport = self.spec.right_y.limits if self.spec.right_y is not None else None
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

    def data_tip(self, rect, metrics, point):
        explicit = self.spec.interactions is not None
        if not self.spec.default_interactivity or explicit and AxisInteraction.DATA_TIP not in self.spec.interactions:
            return ""
        area = self.plot_area(rect, metrics)
        if not area.contains(point):
            return ""
        nearest, text = 8 ** 2, ""
        for line in self.spec.lines:
            if not line.visible or not (line.data_tip_rows or explicit):
                continue
            log_y = self.spec.log_y_for(line)
            for index, (x, y) in enumerate(zip(line.x, line.y, strict=True)):
                if (x is None or y is None or (self.spec.log_x and x <= 0)
                        or (log_y and y <= 0)):
                    continue
                pixel = self.point_position(area, log10(x) if self.spec.log_x else x,
                                            log10(y) if log_y else y, line.right_axis)
                distance = (pixel.x() - point.x()) ** 2 + (pixel.y() - point.y()) ** 2
                if distance < nearest and area.contains(pixel):
                    nearest = distance
                    text = "\n".join(f"{row.label}: {row.values[index]:g}" for row in line.data_tip_rows)
                    if not text:
                        text = f"X: {x:g}\nY: {y:g}"
        return text

    def legend_layout(self, rect, metrics):
        labels = [label.split("\n") for label in self.spec.legend]
        count = len(labels)
        horizontal = self.spec.legend_orientation == "horizontal"
        columns = min(count, self.spec.legend_columns or (count if horizontal else 1))
        rows = (count + columns - 1) // columns
        positions = [divmod(index, columns) if horizontal else divmod(index, rows)[::-1]
                     for index in range(count)]
        widths = [0] * columns
        heights = [0] * rows
        for (row, column), lines in zip(positions, labels, strict=True):
            width = max(metrics.horizontalAdvance(line) for line in lines) + 36
            widths[column] = max(widths[column], width)
            heights[row] = max(heights[row], len(lines) * metrics.height())
        maximum = rect.width() - 16 if self.spec.legend_location == "southoutside" else rect.width() * .45
        scale = min(1, max(0, maximum) / sum(widths))
        return labels, positions, [width * scale for width in widths], heights

    def label_extra(self, name):
        return max(0, round(self.spec.label_sizes.get(name, 0) * 4 / 3) - 16)

    def label_spacing(self, name):
        return 16 + self.label_extra(name)

    def axis_label_lines(self, role):
        outward = 1 if role == "x_label" and self.spec.x_axis_location != "top" else -1
        return [(outward * index * self.label_spacing(role), line)
                for index, line in enumerate(getattr(self.spec, role).split("\n"))]

    @staticmethod
    def styled_label_font(font, size, settings, default_family=None):
        if size is not None:
            font.setPointSizeF(size)
        family = settings.get("FontName", default_family)
        if family is not None:
            font.setFamily(family)
        if "FontWeight" in settings:
            font.setBold(settings["FontWeight"] == "bold")
        return font

    @classmethod
    def apply_label_font(cls, painter, size, settings, default_family=None):
        painter.setFont(cls.styled_label_font(painter.font(), size, settings, default_family))

    def label_font(self, painter, name):
        self.apply_label_font(painter, self.spec.label_sizes.get(name),
                              self.spec.label_fonts.get(name, {}), self.spec.tick_font_name)

    def tick_font(self, font):
        if self.spec.tick_font_name is not None:
            font.setFamily(self.spec.tick_font_name)
        if self.spec.tick_font_size is not None:
            font.setPointSizeF(self.spec.tick_font_size)
        return font

    def available_area(self, rect, metrics):
        right_margin = 76 if self.spec.colorbar else 18
        if self.spec.right_y is not None:
            ruler = self.spec.right_y
            label_width = self.y_tick_width(metrics, ruler.labels, ruler.tick_rotation)
            right_margin = max(48, 26 + label_width) + ruler.title.count("\n") * max(16, round((ruler.label_size or 0) * 4 / 3))
        legend_bottom = 0
        if self.spec.legend and self.spec.legend_location.endswith("outside"):
            if self.spec.legend_font_size is not None:
                font = G.QFont(G.QGuiApplication.font())
                font.setPointSizeF(self.spec.legend_font_size)
                legend_metrics = G.QFontMetricsF(font)
            else:
                legend_metrics = metrics or G.QFontMetricsF(G.QGuiApplication.font())
            _, _, widths, heights = self.legend_layout(rect, legend_metrics)
            if self.spec.legend_location == "southoutside":
                legend_bottom = sum(heights) + 16
            else:
                right_margin += sum(widths) + 8
        title_lines = max(1, len(self.spec.title.splitlines()))
        y_margin = max(48, 26 + self.y_tick_width(metrics, self.spec.y_tick_labels, self.spec.y_tick_rotation))
        y_margin += self.label_extra("y_label") + self.spec.y_label.count("\n") * self.label_spacing("y_label")
        if self.spec.y_axis_location == "right":
            left_margin = 18
            right_margin += y_margin
        else:
            left_margin = y_margin
        if not self.spec.colorbar and self.spec.right_y is None and self.spec.y_axis_location == "left" and not self.spec.legend:
            right_margin = min(right_margin, max(4, rect.width() - left_margin - 12))
        top = 24 + 16 * (title_lines - 1) + title_lines * self.label_extra("title")
        bottom = 42 if self.spec.x_tick_labels else 24
        bottom += (self.label_extra("x_label") + self.tick_rotation_space(metrics)
                   + self.spec.x_label.count("\n") * self.label_spacing("x_label"))
        if self.spec.x_axis_location == "top":
            top += bottom - 12
            bottom = 12
        return C.QRectF(rect).adjusted(left_margin, top, -right_margin, -bottom - legend_bottom)

    def tick_rotation_space(self, metrics):
        if not metrics or not self.spec.x_tick_rotation:
            return 0
        width = max((metrics.horizontalAdvance(label) for label in self.spec.x_tick_labels), default=0)
        return width * abs(sin(radians(self.spec.x_tick_rotation)))

    def plot_area(self, rect, metrics=None):
        area = self.available_area(rect, metrics)
        if area.width() <= 0 or area.height() <= 0:
            return area
        box_ratio = self.spec.box_aspect
        if self.spec.equal_data_units or self.spec.data_aspect is not None:
            left, right, bottom, top = self.viewport
            data_x, data_y = self.spec.data_aspect or (1., 1.)
            box_ratio = ((right - left) / data_x) / ((top - bottom) / data_y)
        if box_ratio is None:
            return area
        height = min(area.height(), area.width() / box_ratio)
        width = height * box_ratio
        center = area.center()
        return C.QRectF(center.x() - width / 2, center.y() - height / 2, width, height)

    def paint_axis_marks(self, painter, area):
        painter.save()
        if self.spec.axis_stroke_width is not None:
            pen = painter.pen()
            pen.setWidthF(self.spec.axis_stroke_width)
            painter.setPen(pen)
        x_pen = axis_pen(painter.pen(), self.spec.x_color)
        y_pen = axis_pen(painter.pen(), self.spec.y_color)
        if self.spec.boxed and self.spec.x_color is None and self.spec.y_color is None:
            painter.drawRect(area)
        else:
            painter.setPen(x_pen)
            if self.spec.boxed or self.spec.x_axis_location == "top":
                painter.drawLine(area.topLeft(), area.topRight())
            if self.spec.boxed or self.spec.x_color is not None and self.spec.x_axis_location == "bottom":
                painter.drawLine(area.bottomLeft(), area.bottomRight())
            painter.setPen(y_pen)
            if self.spec.boxed or self.spec.y_axis_location == "right":
                painter.drawLine(area.topRight(), area.bottomRight())
            if self.spec.boxed or self.spec.y_color is not None and self.spec.y_axis_location == "left":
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
            for tick in self.spec.x_ticks:
                if left <= tick <= right:
                    x = area.left() + (tick - left) / (right - left) * area.width()
                    painter.drawLine(C.QPointF(x, x_edge + x_side * inward),
                                     C.QPointF(x, x_edge + x_side * outward))
            painter.setPen(y_pen)
            for tick in self.spec.y_ticks:
                if bottom <= tick <= top:
                    fraction = (tick - bottom) / (top - bottom)
                    y = (area.top() + fraction * area.height() if self.spec.reverse_y
                         else area.bottom() - fraction * area.height())
                    painter.drawLine(C.QPointF(y_edge + y_side * inward, y),
                                     C.QPointF(y_edge + y_side * outward, y))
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

    def paint_right_y(self, painter, area):
        ruler = self.spec.right_y
        painter.save()
        painter.setPen(axis_pen(painter.pen(), ruler.color))
        painter.drawLine(area.topRight(), area.bottomRight())
        bottom, top = self.right_viewport or ruler.limits
        metrics = painter.fontMetrics()
        for tick, label in zip(ruler.ticks, ruler.labels, strict=True):
            if bottom <= tick <= top:
                point = self.point_position(area, self.viewport[1], tick, True)
                painter.drawLine(point, point + C.QPointF(4, 0))
                self.paint_y_tick_label(painter, point + C.QPointF(7, 0), label, ruler.tick_rotation, right=True)
        width = self.y_tick_width(metrics, ruler.labels, ruler.tick_rotation)
        painter.translate(area.right() + width + 13, area.top())
        painter.rotate(90)
        self.apply_label_font(painter, ruler.label_size, ruler.label_font, self.spec.tick_font_name)
        spacing = max(16, round((ruler.label_size or 0) * 4 / 3))
        for index, line in enumerate(ruler.title.split("\n")):
            painter.drawText(0, -3 - index * spacing, line)
        painter.restore()

    def paint_grid(self, painter, area):
        left, right, bottom, top = self.viewport
        for axis, low, high in (("x", left, right), ("y", bottom, top)):
            spec = self.spec
            major_enabled = getattr(spec, f"{axis}_grid")
            if major_enabled is None:
                major_enabled = spec.grid
            minor_enabled = getattr(spec, f"{axis}_minor_grid")
            if not (major_enabled or minor_enabled):
                continue
            logarithmic = spec.log_x if axis == "x" else spec.log_y
            ticks = spec.x_ticks if axis == "x" else spec.y_ticks
            major = tuple(log10(tick) for tick in ticks if tick > 0) if logarithmic else ticks
            anchors = major or tuple(np.linspace(low, high, 6))
            if minor_enabled:
                ticks = getattr(spec, f"{axis}_minor_ticks")
                if ticks:
                    minor = tuple(log10(tick) for tick in ticks if tick > 0) if logarithmic else ticks
                else:
                    minor = tuple(start + (end - start) * subdivision / 5
                                  for start, end in zip(anchors, anchors[1:]) for subdivision in range(1, 5))
                pen = G.QPen(G.QColor.fromRgbF(.1294, .1294, .1294, spec.minor_grid_alpha))
                pen.setStyle(C.Qt.PenStyle.DotLine)
                painter.setPen(pen)
                self.paint_grid_lines(painter, area, axis, low, high, minor)
            if major_enabled:
                painter.setPen(G.QColor.fromRgbF(.1294, .1294, .1294, spec.grid_alpha))
                self.paint_grid_lines(painter, area, axis, low, high, anchors)

    def paint_grid_lines(self, painter, area, axis, low, high, ticks):
        for tick in ticks:
            if not low < tick < high:
                continue
            if axis == "x":
                x = self.point_position(area, tick, low).x()
                painter.drawLine(C.QPointF(x, area.top()), C.QPointF(x, area.bottom()))
            else:
                y = self.point_position(area, low, tick).y()
                painter.drawLine(C.QPointF(area.left(), y), C.QPointF(area.right(), y))

    def title_text(self, area, metrics):
        dx, dy = self.spec.label_pixel_offsets.get("title", (0, 0))
        for index, title in enumerate(self.spec.title.splitlines()):
            x, y = 16, 20 + self.label_extra("title")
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
            y += (16 + self.label_extra("title")) * index
            yield C.QPointF(x + dx, y - dy), title

    def axis_label_position(self, area, metrics, role):
        dx, dy = self.spec.label_pixel_offsets.get(role, (0, 0))
        if role == "x_label":
            offset = ((36 if self.spec.x_tick_labels else 17)
                      + self.tick_rotation_space(metrics) + self.label_extra(role))
            y = area.top() - offset if self.spec.x_axis_location == "top" else area.bottom() + offset
            return area.left() + dx, y - dy, 0
        extra = self.label_extra(role)
        if self.spec.y_axis_location == "right":
            width = self.y_tick_width(metrics, self.spec.y_tick_labels, self.spec.y_tick_rotation)
            return area.right() + 18 + width + extra + dx, area.top() - dy, 90
        return 15 + extra + dx, area.bottom() - dy, -90

    def paint(self, painter, rect):
        area = self.plot_area(rect, painter.fontMetrics())
        if area.width() <= 0 or area.height() <= 0:
            return
        if self.spec.background is not None:
            painter.fillRect(area, G.QColor.fromRgbF(*self.spec.background))
        painter.save()
        self.label_font(painter, "title")
        for anchor, title in self.title_text(area, painter.fontMetrics()):
            painter.drawText(anchor, title)
        painter.restore()
        if self.spec.axes_visible:
            painter.save()
            painter.setFont(self.tick_font(painter.font()))
            left, right, bottom, top = self.viewport
            x_top = self.spec.x_axis_location == "top"
            y_right = self.spec.y_axis_location == "right"
            x_tick_baseline = area.top() - 6 if x_top else area.bottom() + 16
            y_tick_anchor = area.right() + 6 if y_right else area.left() - 6
            tick_pen = painter.pen()
            painter.setPen(axis_pen(tick_pen, self.spec.x_color))
            for tick, label in zip(self.spec.x_ticks, self.spec.x_tick_labels):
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
            metrics = painter.fontMetrics()
            painter.setPen(axis_pen(tick_pen, self.spec.y_color))
            for tick, label in zip(self.spec.y_ticks, self.spec.y_tick_labels):
                if bottom <= tick <= top:
                    fraction = (tick - bottom) / (top - bottom)
                    y = (area.top() + area.height() * fraction if self.spec.reverse_y
                         else area.bottom() - area.height() * fraction)
                    self.paint_y_tick_label(painter, C.QPointF(y_tick_anchor, y), label,
                                            self.spec.y_tick_rotation, right=y_right)
            painter.restore()
            for role, color in (("x_label", self.spec.x_color), ("y_label", self.spec.y_color)):
                painter.save()
                painter.setPen(axis_pen(painter.pen(), color))
                self.label_font(painter, role)
                x, y, angle = self.axis_label_position(area, metrics, role)
                painter.translate(x, y)
                painter.rotate(angle)
                for offset, line in self.axis_label_lines(role):
                    painter.drawText(C.QPointF(0, offset), line)
                painter.restore()
            if self.spec.axes_layer == "bottom":
                self.paint_axis_marks(painter, area)
            if self.spec.right_y is not None:
                self.paint_right_y(painter, area)
        if self.spec.colorbar:
            self.paint_colorbar(painter, area)
        painter.save()
        painter.setClipRect(area.adjusted(-1, -1, 1, 1))
        if self.spec.axes_visible:
            self.paint_grid(painter, area)
        left, right, bottom, top = self.viewport
        def line_color(index):
            if index < len(self.spec.lines) and self.spec.lines[index].color is not None:
                return G.QColor.fromRgbF(*self.spec.lines[index].color)
            return G.QColor(DEFAULT_STAGE_LINE_COLORS[index % len(DEFAULT_STAGE_LINE_COLORS)])

        styles = {"-": C.Qt.PenStyle.SolidLine, "--": C.Qt.PenStyle.DashLine,
                  ":": C.Qt.PenStyle.DotLine, "-.": C.Qt.PenStyle.DashDotLine,
                  "none": C.Qt.PenStyle.NoPen}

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
                for x0, x1, y0, y1, color in item.rectangles():
                    bounds = C.QRectF(position(x0, y0), position(x1, y1)).normalized()
                    painter.fillRect(bounds, G.QColor.fromRgbF(*color, item.alpha))
                    if item.edge is not None:
                        painter.setPen(G.QPen(G.QColor.fromRgbF(*item.edge), item.edge_width))
                        painter.drawRect(bounds)
                if item.baseline["LineStyle"] == "-":
                    painter.setPen(G.QColor("#555555"))
                    if item.horizontal:
                        painter.drawLine(position(0, bottom), position(0, top))
                    else:
                        painter.drawLine(position(left, 0), position(right, 0))
                continue
            if isinstance(item, GraphicsArea):
                if item.x:
                    ordered = sorted(zip(item.x, item.y, strict=True), key=lambda point: point[0])
                    points = [position(ordered[0][0], item.base)]
                    points.extend(position(x, y) for x, y in ordered)
                    points.append(position(ordered[-1][0], item.base))
                    painter.setPen(C.Qt.PenStyle.NoPen if item.edge is None
                                   else G.QPen(G.QColor.fromRgbF(*item.edge), item.width))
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
                               else G.QPen(G.QColor.fromRgbF(*item.edge)))
                painter.setBrush(G.QColor.fromRgbF(*item.color, item.alpha))
                painter.drawPolygon(G.QPolygonF(points))
                painter.setBrush(C.Qt.BrushStyle.NoBrush)
                continue
            index, line = item, self.spec.lines[item]
            if not line.visible:
                continue
            color = line_color(index)
            width = line.width or self.spec.line_width
            appearance = line.appearance
            pen = G.QPen(color, width, styles[appearance.style])
            for first, last in self.spec.bars(line):
                painter.setPen(G.QPen(color, width))
                start = self.point_position(area, *first, line.right_axis)
                end = self.point_position(area, *last, line.right_axis)
                painter.drawLine(start, end)
                if line.cap_size:
                    half = line.cap_size / 2
                    shift = C.QPointF(half, 0) if first[0] == last[0] else C.QPointF(0, half)
                    painter.drawLine(end - shift, end + shift)
            for segment in self.spec.segments(line):
                points = [self.point_position(area, x, y, line.right_axis) for x, y in segment]
                painter.setPen(pen)
                if len(points) == 1:
                    painter.drawPoint(points[0])
                else:
                    painter.drawPolyline(G.QPolygonF(points))
                if appearance.marker:
                    edge = G.QColor.fromRgbF(*appearance.marker_edge) if appearance.marker_edge else color
                    painter.setPen(G.QPen(edge, width))
                    painter.setBrush(G.QBrush(G.QColor.fromRgbF(*appearance.marker_face))
                                     if appearance.marker_face else C.Qt.BrushStyle.NoBrush)
                    radius = appearance.marker_size / 2
                    for point in points:
                        if appearance.marker == ".":
                            painter.setBrush(edge)
                            painter.drawEllipse(point, radius / 3, radius / 3)
                        elif appearance.marker == "x":
                            for direction in (-1, 1):
                                offset = C.QPointF(radius, direction * radius)
                                painter.drawLine(point - offset, point + offset)
                        elif appearance.marker == "s":
                            painter.drawRect(C.QRectF(point.x() - radius, point.y() - radius,
                                                       2 * radius, 2 * radius))
                        else:
                            painter.drawEllipse(point, radius, radius)
                    painter.setBrush(C.Qt.BrushStyle.NoBrush)
                elif self.spec.marker_size:
                    radius = self.spec.marker_size / 2
                    for point in points:
                        painter.drawEllipse(point, radius, radius)
        for guide in self.spec.guides:
            vertical = guide.dimension == "x"
            logarithmic = self.spec.log_x if vertical else self.spec.log_y
            if logarithmic and guide.value <= 0:
                continue
            coordinate = log10(guide.value) if logarithmic else guide.value
            painter.setPen(G.QPen(G.QColor.fromRgbF(*guide.color), guide.width, styles[guide.style]))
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
                    painter.drawText(C.QPointF(), guide.label)
                    painter.restore()
                    continue
                label_x = {"left": x - label_width - 3, "center": x - label_width / 2,
                           "right": x + 3}[guide.horizontal]
                label_y = {"top": area.top() + metrics.height(), "middle": area.center().y(),
                           "bottom": area.bottom() - 3}[guide.vertical]
            else:
                y = position(left, coordinate).y()
                painter.drawLine(C.QPointF(area.left(), y), C.QPointF(area.right(), y))
                label_x = {"left": area.left() + 3, "center": area.center().x() - label_width / 2,
                           "right": area.right() - label_width - 3}[guide.horizontal]
                label_y = {"top": y - 3, "middle": y + metrics.ascent() / 2,
                           "bottom": y + metrics.height()}[guide.vertical]
            if guide.label:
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
            self.paint_axis_marks(painter, area)
        if self.spec.legend:
            painter.save()
            if self.spec.legend_font_size is not None:
                font = painter.font()
                font.setPointSizeF(self.spec.legend_font_size)
                painter.setFont(font)
            metrics = painter.fontMetrics()
            labels, positions, widths, heights = self.legend_layout(rect, metrics)
            width, height = sum(widths), metrics.height()
            location = self.spec.legend_location
            colorbar_gap = 66 if self.spec.colorbar else 8
            if location == "southoutside":
                x = max(rect.left() + 8, min(area.center().x() - width / 2, rect.right() - width - 8))
                y = rect.bottom() - sum(heights) - 16
            else:
                x = (area.right() + colorbar_gap if location in ("eastoutside", "northeastoutside")
                     else area.right() - width - 4)
                y = area.top() + 4
            box = C.QRectF(x, y, width, sum(heights) + 8)
            painter.setClipRect(box)
            painter.fillRect(box, G.QColor("#ffffff"))
            painter.setPen(G.QColor("#161616"))
            if self.spec.legend_box:
                painter.drawRect(box.adjusted(0, 0, -1, -1))
            for index, ((row, column), label_lines) in enumerate(zip(positions, labels, strict=True)):
                x = box.left() + sum(widths[:column])
                y = box.top() + 4 + sum(heights[:row])
                line_index = index if self.spec.legend_order is None else self.spec.legend_order[index]
                symbol = self.spec.legend_symbols[index] if self.spec.legend_symbols else None
                marker_width = min(20, widths[column] - 6)
                if isinstance(symbol, GraphicsPatch):
                    color = G.QColor.fromRgbF(*symbol.color, symbol.alpha)
                    painter.fillRect(C.QRectF(x + 5, y + height / 4, marker_width, height / 2), color)
                else:
                    if isinstance(symbol, AxesGuide):
                        pen = G.QPen(G.QColor.fromRgbF(*symbol.color), symbol.width, styles[symbol.style])
                    else:
                        line_width = self.spec.lines[line_index].width if line_index < len(self.spec.lines) else None
                        pen = G.QPen(line_color(line_index), line_width or self.spec.line_width)
                    painter.setPen(pen)
                    painter.drawLine(C.QPointF(x + 5, y + height / 2),
                                     C.QPointF(x + 5 + marker_width, y + height / 2))
                painter.setPen(G.QColor("#161616"))
                for label in label_lines:
                    display = metrics.elidedText(label, C.Qt.TextElideMode.ElideRight, max(0, round(widths[column] - 35)))
                    painter.drawText(C.QPointF(x + 30, y + metrics.ascent()), display)
                    y += height
            painter.restore()


    def paint_colorbar(self, painter, area):
        ramp, limits, label = self.spec.colorbar
        bounds = C.QRectF(area.right() + 10, area.top(), 12, area.height())
        painter.drawImage(bounds, ramp)
        painter.drawRect(bounds)
        for fraction in (0, 0.5, 1):
            value = limits[1] + fraction * (limits[0] - limits[1])
            y = bounds.top() + fraction * bounds.height()
            painter.drawText(C.QPointF(bounds.right() + 5, y + 4), f"{value:g}")
        painter.save()
        painter.translate(bounds.right() + 52, bounds.bottom())
        painter.rotate(-90)
        painter.drawText(C.QRectF(0, -12, bounds.height(), 16), C.Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()


def raster_spec(axis):
    raster = mapped_raster(axis) if axis.indexed_raster is not None else axis.raster
    colorbar = None
    if axis.colorbar is not None:
        if axis.indexed_raster is None or axis.indexed_raster[1] is None or axis.colormap is None:
            raise Unsupported("A linked colorbar requires a scaled image and an explicit colormap")
        label = axis.colorbar.label["String"]
        if not isinstance(label, str):
            raise Unsupported("Colorbar label must be scalar text")
        ramp = qt_image(image_pixels(axis.colormap[::-1, None, :]))
        colorbar = (ramp, axis.indexed_raster[1], label)
    return qt_image(raster) if raster is not None else None, colorbar


def fit(spec):
    points = [(point, line.right_axis) for line in spec.lines for segment in spec.segments(line) for point in segment]
    points.extend((point, line.right_axis) for line in spec.lines for bar in spec.bars(line) for point in bar)
    for item in spec.paint_order:
        if isinstance(item, GraphicsArea) and item.x:
            points.extend((point, False) for point in zip(item.x, item.y, strict=True))
            points.append(((item.x[0], item.base), False))
        if isinstance(item, GraphicsBar):
            points.extend((point, False) for x0, x1, y0, y1, _ in item.rectangles()
                          for point in ((x0, y0), (x1, y1)))
    if not points:
        return (*(spec.x_domain or (0, 1)), *(spec.y_domain or (0, 1)))

    xs = [x for (x, _), _ in points]
    ys = [y for (_, y), right in points if not right]
    return (*(spec.x_domain or padded_plot_bounds(xs)), *(spec.y_domain or (padded_plot_bounds(ys) if ys else (0, 1))))


def paint_order(axis):
    indices = {line: index for index, line in enumerate(axis.vectors)}
    return tuple(indices[item] if isinstance(item, GraphicsLine) else item
                 for child in axis.paint_order
                 for item in (child.parts if isinstance(child, GraphicsBoxChart) else (child,))
                 if isinstance(item, (GraphicsLine, GraphicsPatch, GraphicsBar, GraphicsArea)))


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
    raster, colorbar = raster_spec(axis)
    log_x, log_y = axis.x_scale == "log", axis.y_scale == "log"
    if (log_x or log_y) and (raster is not None or axis.data_aspect_mode == "manual"):
        raise Unsupported("Logarithmic raster and equal-data-unit plots are not linked")
    if (log_x or log_y) and any(isinstance(item, GraphicsArea) for item in axis.paint_order):
        raise Unsupported("Area plots require linear axes")
    bars = [item for item in axis.paint_order if isinstance(item, GraphicsBar)]
    if bars and ((log_x or log_y) or any(item.baseline["LineStyle"] not in ("-", "none") for item in bars)):
        raise Unsupported("Bar plots require linear axes and a solid or hidden baseline")
    if (log_x and axis.x_tick_labels) or (log_y and axis.y_tick_labels):
        raise Unsupported("Custom logarithmic tick labels are not linked")
    x_ticks, x_labels = graphics_tick_labels(axis, "x")
    y_ticks, y_labels = graphics_tick_labels(axis, "y", "left")
    if axis.y_tick_label_mode is None and not y_labels:
        y_labels = tuple(format(tick, "g") for tick in y_ticks)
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
        if raster is not None or axis.data_aspect_mode == "manual" or any(not isinstance(item, GraphicsLine) for item in axis.paint_order):
            raise Unsupported("Dual Y rulers link ordinary line axes")
        log_right = right_y.y_scale == "log"
        if log_right and right_y.y_bounds is None:
            coordinates = [log10(y) for line in axis.vectors if line.y_side == "right"
                           for y in line.y if isfinite(y) and y > 0]
            bounds = padded_plot_bounds(coordinates) if coordinates else (0, 1)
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
                                right_y.label_fonts.get("y_label", {}).copy())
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
    return PlotSpec(axis.title, axis.x_label, axis.y_label, axis.grid,
                       tuple(Line.from_vectors(line.x, line.y, color=line.color, width=line.width,
                                               appearance=line.appearance, visible=line.visible,
                                               bars=line.error_arms, cap_size=line.cap_size or 0,
                                               data_tip_rows=line.data_tip_template["DataTipRows"]
                                               if line.data_tip_template else (), right_axis=line.y_side == "right")
                             for line in axis.vectors),
                       axis.line_width, labels, log_x=log_x, log_y=log_y,
                       x_domain=transformed_domain(axis.x_bounds, log_x),
                       y_domain=transformed_domain(axis.y_bounds, log_y), legend_order=legend_order,
                       legend_location=axis.legend_location, legend_box=axis.legend_box,
                       legend_orientation=axis.legend_handle.orientation if axis.legend_handle is not None else "vertical",
                       legend_columns=axis.legend_handle.columns if axis.legend_handle is not None else None,
                       legend_symbols=legend_symbols,
                       legend_font_size=axis.legend_handle.font_size if axis.legend_handle is not None else None,
                       annotations=tuple(replace(note, owner=None) for note in axis.annotations),
                       equal_data_units=axis.equal_data_units,
                       data_aspect=axis.data_aspect_ratio[:2] if axis.data_aspect_mode == "manual" else None,
                       box_aspect=(axis.plot_box_aspect_ratio[0] / axis.plot_box_aspect_ratio[1]
                                   if axis.plot_box_aspect_mode == "manual" else None),
                       guides=tuple(axis.guides), paint_order=paint_order(axis),
                       raster=raster, reverse_y=axis.reverse_y, boxed=axis.boxed,
                       axes_visible=axis.axes_visible, colorbar=colorbar, raster_domain=axis.raster_domain,
                       background=axis.background,
                       x_grid=False if axis.x_ticks_manual and not x_ticks else axis.x_grid,
                       y_grid=False if axis.y_ticks_manual and not y_ticks else axis.y_grid,
                       grid_alpha=axis.grid_alpha, minor_grid_alpha=axis.minor_grid_alpha,
                       x_minor_grid=axis.x_minor_grid, y_minor_grid=axis.y_minor_grid,
                       x_minor_ticks=axis.x_minor_ticks, y_minor_ticks=axis.y_minor_ticks, x_ticks=x_ticks, x_tick_labels=x_labels, x_tick_rotation=axis.x_tick_rotation,
                       x_axis_location=axis.x_axis_location, y_axis_location=axis.y_axis_location,
                       y_tick_rotation=axis.y_tick_rotation, y_ticks=y_ticks, y_tick_labels=y_labels,
                       label_sizes=axis.label_sizes.copy(),
                       label_fonts={**{name: settings.copy() for name, settings in axis.label_fonts.items()},
                                    "title": {"FontWeight": "bold", **axis.label_fonts.get("title", {})}},
                       title_alignment=axis.title_alignment or "center", title_position=axis.title_position,
                       label_pixel_offsets=axis.label_pixel_offsets.copy(),
                       tick_font_name=axis.tick_font_name, tick_font_size=axis.tick_font_size,
                       tick_length=axis.tick_lengths[0] if axis.tick_lengths is not None else 0,
                       tick_direction=axis.tick_direction,
                       axes_layer=axis.axes_layer, axis_stroke_width=axis.axis_stroke_width,
                       default_interactivity=axis.default_interactivity, interactions=axis.interactions, right_y=right_ruler,
                       x_color=axis.x_color, y_color=axis.y_color)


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
    view = PlotView(staged_plot_spec(axis), None, ())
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
        lines = list(view.title_text(area, label_metrics))
        anchor = lines[0][0]
        bounds = C.QRectF()
        for point, line in lines:
            if line:
                bounds = bounds.united(C.QRectF(label_metrics.tightBoundingRect(line)).translated(point))
    else:
        x, y, angle = view.axis_label_position(area, G.QFontMetrics(view.tick_font(G.QFont(font))), role)
        anchor = C.QPointF(x, y)
        transform = G.QTransform().translate(x, y).rotate(angle)
        bounds = C.QRectF()
        for offset, line in view.axis_label_lines(role):
            if line:
                ink = C.QRectF(label_metrics.tightBoundingRect(line)).translated(0, offset)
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
            layout = PlotSpec(axis.title, legend=axis.legend, legend_location=axis.legend_location,
                              legend_orientation=axis.legend_handle.orientation if axis.legend_handle else "vertical",
                              legend_columns=axis.legend_handle.columns if axis.legend_handle else None,
                              colorbar=bool(axis.colorbar))
            rect = PlotView(layout, None, ()).available_area(rect, widget.fontMetrics())
        if frame is not None:
            parent = widget.window() if frame == "window" else widget.parentWidget()
            if parent is not None:
                origin = widget.mapTo(parent, C.QPoint(0, 0))
                return np.asarray([origin.x() + rect.left() + 1,
                                   parent.height() - origin.y() - rect.bottom() + 1,
                                   rect.width(), rect.height()])
        return np.asarray([rect.x(), rect.y(), rect.width(), rect.height()])
    return geometry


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
        view.spec, view.viewport = spec, fit(spec)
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
        return values or [""] * len(node["AxisIds"])

    defaults = dict(zip(node["AxisIds"], zip(labels("AxisTitles"), labels("XLabels"), labels("YLabels"), strict=True),
                        strict=True))

    axis_names = tuple(defaults)

    def prepare(wrapper, model, revision):
        axes = {axis.objectName(): axis for axis in wrapper.findChildren(Axis)}
        if axes.keys() != defaults.keys():
            raise Unsupported("Renderer axes must match the declaration")
        staging = {name: GraphicsAxis(*titles) for name, titles in defaults.items()}
        stack = None
        if config.get("Layout") == "stack":
            stack = next((layout for layout in wrapper.findChildren(W.QVBoxLayout)
                          if all(layout.indexOf(axis) >= 0 for axis in axes.values())), None)
            if stack is None:
                raise Unsupported("Stacked renderer axes must share one vertical layout")
        for row, (name, stage) in enumerate(staging.items(), start=1):
            if stack is not None:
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
                if stack is not None:
                    widget = axes[name]
                    stretch = stage.layout.end - stage.layout.row + 1 if hidden else 0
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
