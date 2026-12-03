"""Qt editors for source-declared interactions on linear plot axes."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G

from matlab_subset import Cell, Unsupported


class PlotEditor:
    def __init__(self, axis, configuration, commit):
        self.axis = axis
        self.commit = commit
        style = configuration["Style"]
        self.pen = G.QPen(G.QColor.fromRgbF(*style.get("color", (1, 1, 0))))
        self.pen.setWidthF(style.get("lineWidth", 1.5))
        self.instruction = configuration["Instruction"]
        self.model = None
        self.gesture = None
        self.preview = None

    def updates(self, value):
        return [(self, value)]

    def update(self, value):
        self.model = value if value["Enabled"] else None
        if self.model is not None:
            self.axis.setToolTip(self.instruction)
        elif self.axis.toolTip() == self.instruction:
            self.axis.setToolTip("")
        self.gesture = self.preview = None
        self.axis.update()

    def area(self):
        view = self.axis.plot_view
        if self.model is None or view is None or view.spec.log_x or view.spec.log_y:
            return None
        area = view.plot_area(self.axis.rect(), self.axis.fontMetrics())
        return area if area.width() > 0 and area.height() > 0 else None

    def map_point(self, area, point, *, to_screen=False):
        view = self.axis.plot_view
        left, right, bottom, top = view.viewport
        if to_screen:
            x, y = (point[0] - left) / (right - left), (point[1] - bottom) / (top - bottom)
            return C.QPointF(area.left() + x * area.width(),
                             area.top() + y * area.height() if view.spec.reverse_y
                             else area.bottom() - y * area.height())
        x = (point.x() - area.left()) / area.width()
        y = ((point.y() - area.top()) if view.spec.reverse_y
             else (area.bottom() - point.y())) / area.height()
        return np.array([left + x * (right - left), bottom + y * (top - bottom)])

    def double_click(self, mouse):
        return False


class Rectangle(PlotEditor):
    kind = "rectangle"

    def __init__(self, axis, configuration, commit):
        super().__init__(axis, configuration, commit)
        style = configuration["Style"]
        self.movable = style.get("movable", True)
        self.resizable = style.get("resizable", True)

    def constrain(self, rect):
        shape = self.model["ImageSize"]
        if shape:
            lo, hi, minimum = np.ones(2), np.array(shape[::-1]), np.ones(2)
        else:
            left, right, bottom, top = self.axis.plot_view.viewport
            lo, hi = np.array([left, bottom]), np.array([right, top])
            minimum = (hi - lo) * 1e-6
        size = np.maximum(rect[2:], minimum)
        size *= min(1, *np.divide(hi - lo, size))
        return np.r_[np.clip(rect[:2], lo, hi - size), size]

    def corners(self, rect):
        x, y, width, height = rect
        return [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]

    def paint(self, painter):
        area = self.area()
        if area is None:
            return
        rect = self.preview if self.preview is not None else self.constrain(self.model["Position"])
        corners = [self.map_point(area, point, to_screen=True) for point in self.corners(rect)]
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(C.Qt.BrushStyle.NoBrush)
        painter.drawRect(C.QRectF(corners[0], corners[2]).normalized())
        if self.resizable:
            for corner in corners:
                painter.drawRect(C.QRectF(corner.x() - 3, corner.y() - 3, 6, 6))
        painter.restore()

    def press(self, mouse):
        area = self.area()
        if area is None or not area.contains(mouse):
            return False
        rect = self.constrain(self.model["Position"])
        corners = self.corners(rect)
        point = self.map_point(area, mouse)
        handle = next((i for i, corner in enumerate(corners)
                       if (self.map_point(area, corner, to_screen=True) - mouse).manhattanLength() <= 7), None)
        inside = np.all(point >= rect[:2]) and np.all(point <= rect[:2] + rect[2:])
        opposite = corners[(handle + 2) % 4] if self.resizable and handle is not None else None
        self.gesture = (mouse, point, rect, opposite, bool(inside and self.movable))
        return True

    def move(self, mouse):
        if self.gesture is None:
            return False
        area = self.area()
        if area is None:
            return False
        start, point, rect, opposite, translate = self.gesture
        if (mouse - start).manhattanLength() < 3:
            self.preview = None
        elif opposite is not None:
            target = self.map_point(area, mouse)
            self.preview = self.constrain(np.r_[np.minimum(target, opposite), np.abs(target - opposite)])
        elif translate:
            self.preview = self.constrain(np.r_[rect[:2] + self.map_point(area, mouse) - point, rect[2:]])
        self.axis.update()
        return True

    def release(self, mouse):
        if not self.move(mouse):
            return False
        start, point, position, _, _ = self.gesture
        preview = self.preview
        self.gesture = self.preview = None
        self.axis.update()
        if preview is not None and not np.array_equal(preview, position):
            self.commit("interactionChanged", preview)
        elif (mouse - start).manhattanLength() < 3:
            self.commit("backgroundPressed", point)
        return True

class ImagePointEditor(PlotEditor):
    def endpoints(self):
        return np.asarray(self.model["Points"], dtype=float).reshape(-1, 2)

    def location(self, mouse, *, clip=False):
        area = self.area()
        size = self.model["ImageSize"] if self.model else []
        if area is None or not size or not (clip or area.contains(mouse)):
            return None
        point = self.map_point(area, mouse)
        upper = np.asarray(size[::-1]) + .5
        if clip:
            return np.clip(point, .5, upper)
        return point if np.all(point >= .5) and np.all(point <= upper) else None

    def nearest(self, point):
        points = self.endpoints()
        if not len(points):
            return None
        distance = np.linalg.norm(points - point, axis=1)
        left, right, bottom, top = self.axis.plot_view.viewport
        index = int(np.argmin(distance))
        return index if distance[index] <= .025 * max(1, right - left, top - bottom) else None

    def press(self, mouse):
        point = self.location(mouse)
        if point is None:
            return False
        self.gesture = self.nearest(point)
        return self.gesture is not None

    def move(self, mouse):
        if self.gesture is None:
            return False
        point = self.location(mouse, clip=True)
        if point is None:
            return False
        self.preview = self.endpoints()
        self.preview[self.gesture] = point
        self.axis.update()
        return True

    def release(self, mouse):
        if not self.move(mouse):
            return False
        points = self.preview
        self.gesture = self.preview = None
        self.axis.update()
        self.commit("interactionChanged", points)
        return True



class PairedPointEditor(ImagePointEditor):
    def __init__(self, axis, configuration, commit):
        super().__init__(axis, configuration, commit)
        self.capacity = configuration["Style"].get("maxPoints", np.inf)

    def paint(self, painter):
        area = self.area()
        if area is None:
            return
        points = self.preview if self.preview is not None else self.endpoints()
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(G.QColor.fromRgbF(0, .45, .95))
        for point in points:
            painter.drawEllipse(self.map_point(area, point, to_screen=True), 4, 4)
        painter.restore()

    def append(self, point):
        points = self.endpoints()
        if len(points) < self.capacity:
            self.commit("interactionChanged", np.vstack((points, point)))

    def press(self, mouse):
        point = self.location(mouse)
        if point is None:
            return False
        self.gesture = self.nearest(point)
        if self.gesture is None:
            self.append(point)
        return True


class PairedAnchors:
    kind = "pairedAnchors"

    def __init__(self, axes, configuration, commit):
        self.axis_ids = configuration["Axes"]
        self.editors = []
        for axis_id in self.axis_ids:
            axis = axes[axis_id]
            editor = PairedPointEditor(
                axis, configuration,
                lambda event, points, i=len(self.editors): self.edit(commit, i, event, points))
            axis.editors.append(editor)
            self.editors.append(editor)

    def edit(self, commit, index, event, points):
        values = Cell(editor.endpoints() for editor in self.editors)
        values[index] = points
        commit(event, values)

    def updates(self, value):
        if not value["Enabled"]:
            return [(editor, value) for editor in self.editors]
        point_sets = value["PointSets"]
        if isinstance(point_sets, dict):
            if any(key not in point_sets for key in self.axis_ids):
                raise Unsupported("Paired anchor values must provide points for each axis")
            point_sets = [point_sets[key] for key in self.axis_ids]
        if len(point_sets) != len(self.editors):
            raise Unsupported("Paired anchor values must provide one point set per axis")
        return [(editor, {
            "Points": np.asarray(points).reshape(-1, 2).tolist(),
            "ImageSize": value["ImageSize"], "Enabled": value["Enabled"],
        }) for editor, points in zip(self.editors, point_sets, strict=True)]


class ScaleReference(ImagePointEditor):
    kind = "scaleReference"

    def paint(self, painter):
        area = self.area()
        if area is None:
            return
        points = self.preview if self.preview is not None else self.endpoints()
        screen = [self.map_point(area, point, to_screen=True) for point in points]
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(C.Qt.BrushStyle.NoBrush)
        if len(screen) == 2:
            painter.drawLine(*screen)
        for point in screen:
            painter.drawEllipse(point, 4, 4)
        painter.restore()

    def double_click(self, mouse):
        point = self.location(mouse)
        if point is None:
            return False
        points = self.endpoints()
        index = self.nearest(point)
        if index is not None:
            self.commit("interactionChanged", np.delete(points, index, axis=0))
        elif len(points) < 2:
            self.commit("interactionChanged", np.vstack((points, point)))
        else:
            nearest = np.argmin(np.linalg.norm(points - point, axis=1))
            points[nearest] = point
            self.commit("interactionChanged", points)
        self.gesture = self.preview = None
        self.axis.update()
        return True


class AnchorPath(ImagePointEditor):
    kind = "anchorPath"

    def __init__(self, axis, configuration, commit, entries):
        super().__init__(axis, configuration, commit)
        style = configuration["Style"]
        self.closed = style.get("closed", False)
        self.style = style.get("style", "Curve")
        self.capacity = style.get("maxPoints", np.inf)
        self.curve = entries["runtime.anchorCurve"]
        self.insert = entries["runtime.insertAnchor"]
        self._cached_curve = None
        self._curve_key = None

    def paint(self, painter):
        area = self.area()
        if area is None or not self.model["ImageSize"]:
            return
        points = self.preview if self.preview is not None else self.endpoints()
        size = self.model["ImageSize"]
        key = tuple(size), points.tobytes()
        if key != self._curve_key:
            self._cached_curve, _ = self.curve(points, size, Style=self.style, Closed=self.closed)
            self._curve_key = key
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(C.Qt.BrushStyle.NoBrush)
        if len(self._cached_curve) >= 2:
            painter.drawPolyline(G.QPolygonF([self.map_point(area, point, to_screen=True)
                                              for point in self._cached_curve]))
        for point in points:
            painter.drawEllipse(self.map_point(area, point, to_screen=True), 4, 4)
        painter.restore()

    def double_click(self, mouse):
        point = self.location(mouse)
        if point is None:
            return False
        points = self.endpoints()
        index = self.nearest(point)
        if index is None:
            points = self.insert(points, point, self.model["ImageSize"], self.style,
                                 self.closed, self.capacity)
        else:
            points = np.delete(points, index, axis=0)
        self.gesture = self.preview = None
        self.commit("interactionChanged", points)
        return True


class Interval(PlotEditor):
    kind = "interval"

    def __init__(self, axis, configuration, commit):
        super().__init__(axis, configuration, commit)
        style = configuration["Style"]
        color = style.get("color", (0.2, 0.55, 1))
        self.pen.setColor(G.QColor.fromRgbF(*color))
        self.pen.setStyle(C.Qt.PenStyle.DotLine)
        self.pen.setWidthF(style.get("lineWidth", 1))
        self.face = G.QColor.fromRgbF(*style.get("faceColor", color), style.get("faceAlpha", 0.12))

    def paint(self, painter):
        area = self.area()
        if area is None:
            return
        bounds = self.preview if self.preview is not None else self.model["Range"]
        if len(bounds) != 2:
            return
        left, right = [self.map_point(area, (point, 0), to_screen=True).x() for point in bounds]
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(self.face)
        painter.drawRect(C.QRectF(left, area.top(), right - left, area.height()))
        painter.restore()

    def press(self, mouse):
        area = self.area()
        if area is None or not area.contains(mouse):
            return False
        self.gesture = self.map_point(area, mouse)[0]
        self.preview = [self.gesture, self.gesture]
        self.axis.update()
        return True

    def move(self, mouse):
        area = self.area()
        if area is None or self.gesture is None:
            return False
        self.preview = sorted((self.gesture, self.map_point(area, mouse)[0]))
        self.axis.update()
        return True

    def release(self, mouse):
        if not self.move(mouse):
            return False
        bounds = self.preview
        self.gesture = self.preview = None
        self.axis.update()
        if bounds[0] < bounds[1]:
            self.commit("interactionChanged", np.array(bounds))
        return True

    def scroll(self, mouse, count):
        area = self.area()
        if area is None or not count or not area.contains(mouse):
            return False
        self.commit("scrolled", {"type": "IntervalScroll", "Anchor": float(self.map_point(area, mouse)[0]),
                                 "Count": float(count)})
        return True
