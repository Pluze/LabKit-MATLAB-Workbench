"""Qt editors for source-declared interactions on linear plot axes."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G

from matlab_values import Cell, Text, Unsupported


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
        self.gesture = self.preview = None
        self.axis.update_editor_instruction()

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

class RegionSelection(PlotEditor):
    kind = "regionSelection"

    def __init__(self, axis, configuration, commit):
        super().__init__(axis, configuration, commit)
        style = configuration["Style"]
        self.pen.setColor(G.QColor.fromRgbF(*style.get("color", (1, 1, 1))))
        self.pen.setWidthF(style.get("lineWidth", 1.2))
        self.pen.setStyle({
            "-": C.Qt.PenStyle.SolidLine, "--": C.Qt.PenStyle.DashLine,
            ":": C.Qt.PenStyle.DotLine, "-.": C.Qt.PenStyle.DashDotLine,
        }[style.get("lineStyle", "--")])
        self.threshold = style.get("pointThreshold", 2)

    def clamp(self, point):
        size = self.model["ImageSize"]
        return np.clip(point, 1, size[::-1]) if size else point

    def press(self, mouse):
        area = self.area()
        if area is None or not area.contains(mouse):
            return False
        self.gesture = self.clamp(self.map_point(area, mouse))
        return True

    def move(self, mouse):
        area = self.area()
        if self.gesture is None or area is None:
            return False
        end = self.clamp(self.map_point(area, mouse))
        self.preview = (np.minimum(self.gesture, end), np.maximum(self.gesture, end))
        self.axis.update()
        return True

    def release(self, mouse):
        if not self.move(mouse):
            return False
        first, last = self.preview
        point = self.map_point(self.area(), mouse)
        self.gesture = self.preview = None
        self.axis.update()
        extent = last - first
        if np.max(extent) > self.threshold:
            self.commit("interactionChanged", np.r_[first, extent])
        else:
            self.commit("backgroundPressed", point)
        return True

    def paint(self, painter):
        area = self.area()
        if area is None or self.preview is None:
            return
        first, last = (self.map_point(area, point, to_screen=True) for point in self.preview)
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        painter.setBrush(C.Qt.BrushStyle.NoBrush)
        painter.drawRect(C.QRectF(first, last).normalized())
        painter.restore()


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



class PointSlots(ImagePointEditor):
    kind = "pointSlots"

    def __init__(self, axis, configuration, commit):
        super().__init__(axis, configuration, commit)
        style = configuration["Style"]
        self.fill = G.QColor.fromRgbF(*style.get("color", (.05, .45, .95)))
        self.pen.setColor(G.QColor.fromRgbF(*style.get("selectedColor", (1, .9, .15))))
        self.place_selected = style.get("placeSelectedOnBackground", False)
        self.cursor = None

    def location(self, mouse, *, clip=False):
        point = super().location(mouse, clip=clip)
        if point is None:
            return None
        return np.clip(point, 1, self.model["ImageSize"][::-1])

    def nearest(self, point):
        points = self.endpoints()
        outlines = self.model.get("Outlines", [])
        for i in reversed(range(len(outlines))):
            path = self.outline_path(outlines[i]["vertices"] + points[i])
            if path.contains(C.QPointF(*point)):
                return i
        bounds = self.model["HitBounds"]
        origin, size = bounds[:, :2], bounds[:, 2:]
        offset = point - origin
        hit = ((offset >= 0) & (offset <= size)).all(axis=1)
        radii = size / 2
        ellipse_hit = np.sum(((offset - radii) / np.maximum(radii, np.finfo(float).eps)) ** 2, axis=1) <= 1
        hit &= ~self.model["HitEllipse"] | ellipse_hit
        distances = np.linalg.norm(points - point, axis=1)
        valid = np.isfinite(distances)
        if not valid.any():
            return None
        hits = hit & valid
        index = int(np.argmin(np.where(hits if hits.any() else valid, distances, np.inf)))
        left, right, bottom, top = self.axis.plot_view.viewport
        return index if hits[index] or distances[index] <= .025 * max(1, right - left, top - bottom) else None

    def press(self, mouse):
        point = self.location(mouse)
        if point is None:
            return False
        if self.model.get("DrawShape"):
            self.gesture = (None, point, self.model["Selected"])
            self.cursor = point
            return True
        if self.model["BackgroundOnly"]:
            self.commit("backgroundPressed", point)
            return True
        points = self.endpoints().copy()
        index = self.nearest(point)
        selected = self.model["Selected"]
        if index is None:
            missing = np.flatnonzero(~np.isfinite(points).all(axis=1))
            if len(missing) or self.place_selected:
                slot = self.model["Slot"]
                index = slot if slot in missing or not len(missing) else missing[0]
                points[index] = point
                self.commit("interactionChanged", points)
                return True
        self.gesture = (index, point, selected)
        self.cursor = point
        self.axis.update()
        return True

    def move(self, mouse):
        if self.gesture is None:
            return False
        point = self.location(mouse, clip=True)
        if point is None:
            return False
        self.cursor = point
        index, start, selected = self.gesture
        if index is not None:
            points = self.endpoints().copy()
            moving = np.flatnonzero(np.isfinite(points).all(axis=1)) if self.model["Locked"] else (
                selected if index in selected else [index])
            if len(moving) == 1 and not self.model["Locked"] and not self.model.get("Outlines"):
                points[index] = point
            else:
                group = points[moving] + point - start
                low = 1 - group.min(axis=0)
                high = np.asarray(self.model["ImageSize"][::-1]) - group.max(axis=0)
                points[moving] = group + np.minimum(np.maximum(0, low), high)
            self.preview = points
        self.axis.update()
        return True

    def release(self, mouse):
        if not self.move(mouse):
            return False
        index, start, selected = self.gesture
        points, point = self.preview, self.cursor
        self.gesture = self.preview = self.cursor = None
        if self.model.get("DrawShape") and not np.array_equal(start, point):
            self.commit("interactionChanged", {"reason": Text("draw"), "endpoints": np.vstack((start, point))})
        elif index is None:
            if np.max(np.abs(point - start)) <= 2:
                self.commit("backgroundPressed", point)
            else:
                candidates = self.endpoints()
                inside = ((candidates >= np.minimum(start, point))
                          & (candidates <= np.maximum(start, point))).all(axis=1)
                self.commit("selectionChanged", np.flatnonzero(inside) + 1)
        else:
            if self.model.get("Outlines"):
                indices = selected if index in selected else [index]
                self.commit("interactionChanged", {
                    "reason": Text("moveSet" if len(indices) > 1 else "move"), "points": points,
                    "selectedIndex": index+1, "selectedIndices": np.asarray(indices)+1, "changedIndex": index+1})
            else:
                self.commit("interactionChanged", points)
            if index not in selected:
                self.commit("selectionChanged", np.array([index + 1]))
        self.axis.update()
        return True

    @staticmethod
    def outline_path(vertices):
        path = G.QPainterPath()
        start = True
        for x, y in vertices:
            if np.isnan(x) or np.isnan(y):
                path.closeSubpath()
                start = True
            elif start:
                path.moveTo(x, y)
                start = False
            else:
                path.lineTo(x, y)
        path.closeSubpath()
        return path

    def paint(self, painter):
        area = self.area()
        if area is None:
            return
        points = self.preview if self.preview is not None else self.endpoints()
        painter.save()
        painter.setClipRect(area)
        painter.setPen(self.pen)
        for index, point in enumerate(points):
            if np.isfinite(point).all():
                center = self.map_point(area, point, to_screen=True)
                if self.model.get("Outlines"):
                    item = self.model["Outlines"][index]
                    vertices = item["vertices"] + point
                    screen = np.array([self.map_point(area, p, to_screen=True).toTuple() for p in vertices])
                    pen = G.QPen(G.QColor.fromRgbF(*item["color"]))
                    pen.setWidthF(3 if index in self.model["Selected"] else 1.5)
                    painter.setPen(pen)
                    painter.setBrush(C.Qt.BrushStyle.NoBrush)
                    painter.drawPath(self.outline_path(screen))
                    label = self.map_point(area, point + item["labelOffset"], to_screen=True)
                    painter.drawText(C.QRectF(label.x()-36, label.y()-12, 72, 24),
                                     C.Qt.AlignmentFlag.AlignCenter, item["label"])
                    continue
                painter.setBrush(self.fill)
                painter.drawEllipse(center, 4, 4)
                if index in self.model["Selected"]:
                    painter.setBrush(C.Qt.BrushStyle.NoBrush)
                    painter.drawEllipse(center, 6, 6)
        if self.gesture is not None and self.gesture[0] is None:
            pen = G.QPen(self.pen)
            pen.setStyle(C.Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(C.Qt.BrushStyle.NoBrush)
            first = self.map_point(area, self.gesture[1], to_screen=True)
            second = self.map_point(area, self.cursor, to_screen=True)
            shape = self.model.get("DrawShape")
            if shape == "circle":
                radius = C.QLineF(first, second).length()
                painter.drawEllipse(first, radius, radius)
            elif shape == "line":
                painter.drawLine(first, second)
                length = np.linalg.norm(self.gesture[1]-self.cursor) * self.model["DistanceScale"]
                painter.drawText((first+second)*.5, f"{length:.4g} {self.model['DistanceUnit']}")
            else:
                painter.drawRect(C.QRectF(first, second).normalized())
        painter.restore()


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
