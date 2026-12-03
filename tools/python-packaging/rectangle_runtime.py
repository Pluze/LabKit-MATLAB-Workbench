"""Qt editor for a source-declared rectangle on a linear plot axis."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G


class Rectangle:
    def __init__(self, axis, configuration, commit):
        self.axis = axis
        self.commit = commit
        style = configuration["Style"]
        self.pen = G.QPen(G.QColor.fromRgbF(*style.get("color", (1, 1, 0))))
        self.pen.setWidthF(style.get("lineWidth", 1.5))
        self.movable = style.get("movable", True)
        self.resizable = style.get("resizable", True)
        axis.setToolTip(configuration["Instruction"])
        self.model = None
        self.gesture = None
        self.preview = None

    def update(self, value):
        self.model = value if value["Enabled"] else None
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
