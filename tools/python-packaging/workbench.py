"""Experimental Qt consumer of the extracted workbench subset."""
from html import escape
from copy import deepcopy
from decimal import Decimal
from functools import partial
import logging
import re
import os
from math import ceil, isfinite
from pathlib import Path
from time import perf_counter

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from callback_runtime import ExportCancelled
from matlab_table import Table, propose_table_edit
from matlab_values import Cell, CellRows, Unsupported as MatlabUnsupported
from sdk_links import list_selection, table_cell_selection
from session_log import SessionLog, SessionLogViewer
from interaction_runtime import AnchorPath, Interval, PairedAnchors, PointSlots, Rectangle, RegionSelection, ScaleReference

def _file_preview(path):
    """Read a bounded prefix on demand without invoking an App importer."""
    if not path.is_file():
        return "Unavailable", None
    try:
        identity = f"{path.stat().st_size} B"
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp"}:
            reader = G.QImageReader(str(path))
            size = reader.size()
            if not size.isValid():
                return "Unreadable · " + identity, None
            detail = f"{size.width()} × {size.height()}"
            count = reader.imageCount()
            if count != 1 or size.width()*size.height() > 16_000_000:
                return f"{detail} · {count} frames", None
            if size.width() > 84 or size.height() > 42:
                size.scale(84, 42, C.Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(size)
            image = reader.read()
            return ("Unreadable · " + identity, None) if image.isNull() else (detail, image)
        with path.open("rb") as stream:
            data = stream.read(8193)
    except OSError:
        return "Unreadable", None
    for prefix, kind in ((b"MATLAB ", "MAT"), (b"%PDF-", "PDF"), (b"\x89HDF\r\n\x1a\n", "HDF5"),
                         (b"RIFF", "RIFF"), (b"PK\x03\x04", "ZIP"), (b"\x1f\x8b", "GZIP")):
        if data.startswith(prefix):
            return f"{kind} · {identity}", None
    if any(b < 32 and b not in (9, 10, 13) for b in data):
        return identity, None
    lines = data.decode("utf-8", errors="replace").splitlines()
    if len(data) > 8192:
        lines = lines[:-1]
    lines = [line.strip() for line in lines if line.strip()]
    values = []
    for index, line in enumerate(lines[:81]):
        line = re.sub(r" *([,;\t]) *", r"\1", line)
        parts = re.split(r"[,;\t]| +", line)
        if not values:
            column = min(2, len(parts))
        try:
            row = [float(x) for x in (parts if index == 0 else parts[:column])]
            if len(row) < column or not all(map(isfinite, row)):
                raise ValueError
        except ValueError:
            if index == 0:
                continue
            break
        values.append(row[column-1])
        if len(values) == 80:
            break
    if len(values) < 4 or not isfinite(max(values)-min(values)):
        return lines[0][:24] if lines else identity, None
    low, high = min(values), max(values)
    heights = [21 if high == low else 40-round(37*((v-low)/(high-low))) for v in values]
    image = G.QImage(80, 42, G.QImage.Format.Format_RGB32)
    image.fill(G.QColor(237, 246, 252))
    painter = G.QPainter(image)
    painter.setPen(G.QPen(G.QColor(13, 95, 155), 2))
    painter.drawPolyline(G.QPolygon([C.QPoint(round(i*79/(len(values)-1)), y) for i, y in enumerate(heights)]))
    painter.end()
    return f"Column {column} · {len(values)} rows", image


class Unsupported(ValueError):
    pass


def checked_state(value):
    if not isinstance(value, dict) or isinstance(value, Table):
        raise Unsupported("Application state must be a scalar struct")
    return value


def add_layout_column(layout, widget, width):
    if width == "fit":
        widget.setSizePolicy(W.QSizePolicy.Policy.Fixed, widget.sizePolicy().verticalPolicy())
    elif width not in (None, "1x"):
        widget.setFixedWidth(max(1, round(width)))
    layout.addWidget(widget, int(width == "1x"))


def bind_callback(callback, accepts_payload, context):
    """Adapt the declaration's MATLAB event signature to the Qt dispatcher."""
    def update(state, node, value):
        args = (state, value, context) if accepts_payload else (state, context)
        return callback(*args)
    return update


def binding(state, path):
    parts = path.split(".")
    if len(parts) < 2 or not all(part.isidentifier() for part in parts):
        raise Unsupported(f"Unsupported binding: {path}")
    *containers, leaf = parts
    parent = state
    for part in containers:
        if not isinstance(parent, dict) or part not in parent:
            raise Unsupported(f"Unknown binding: {path}")
        parent = parent[part]
    if not isinstance(parent, dict) or leaf not in parent:
        raise Unsupported(f"Unknown binding: {path}")
    return parent, leaf


def workbench_font(pixel_size=12, *, bold=False):
    font = G.QFont()
    font.setFamilies(["Helvetica", "Arial"])
    font.setPixelSize(pixel_size)
    font.setBold(bold)
    return font


class PrecisionInput(W.QDoubleSpinBox):
    stepped = C.Signal()

    def __init__(self, display_format="", *, stepper=False):
        super().__init__()
        self.display_format = display_format or "%11.4g"
        self.editing_value = False
        self.number_validator = G.QDoubleValidator(self)
        self.number_validator.setNotation(G.QDoubleValidator.Notation.ScientificNotation)
        self.setDecimals(323)
        self.setKeyboardTracking(False)
        if not stepper:
            self.setButtonSymbols(W.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setAlignment(C.Qt.AlignmentFlag.AlignRight)

    def stepBy(self, steps):
        previous = self.value()
        super().stepBy(steps)
        if previous != self.value():
            self.stepped.emit()

    def textFromValue(self, value):
        if self.editing_value:
            return self.locale().toString(float(value), "g", 17)
        return (self.display_format % value).strip()

    def valueFromText(self, text):
        if not self.editing_value and text == self.textFromValue(self.value()):
            return self.value()
        value, ok = self.locale().toDouble(text)
        return value if ok and isfinite(value) and self.minimum() <= value <= self.maximum() else self.value()

    def validate(self, text, cursor):
        if not self.editing_value and text == self.textFromValue(self.value()):
            return G.QValidator.State.Acceptable, text, cursor
        self.number_validator.setLocale(self.locale())
        self.number_validator.setRange(self.minimum(), self.maximum(), self.decimals())
        return self.number_validator.validate(text, cursor)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.editing_value = True
        self.lineEdit().setText(self.textFromValue(self.value()))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.editing_value = False
        self.lineEdit().setText(self.textFromValue(self.value()))


def readonly_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(line, str) for line in value):
        return "\n".join(value)
    raise Unsupported("Readonly field requires scalar text or a list of text lines")


class ReadonlyField(W.QPlainTextEdit):
    """Selectable text with the sizing policy of the MATLAB readout."""

    def __init__(self, text, policy, *, max_lines=None):
        super().__init__()
        self.policy = policy
        self.max_lines = max_lines
        self.font_size = policy.get("ReadonlyFontSize", 12)
        font = workbench_font(self.font_size)
        # The native readout uses Arial metrics for wrapping and line spacing.
        font.setFamilies(["Arial", "Helvetica"])
        self.setFont(font)
        self.setReadOnly(True)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(G.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        size = W.QSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Preferred)
        size.setHeightForWidth(True)
        self.setSizePolicy(size)
        self.setPlainText(text)

    def setPlainText(self, text):
        if text != self.toPlainText():
            super().setPlainText(text)
            self.setToolTip(text)
            self.updateGeometry()

    def heightForWidth(self, width):
        capacity = max(8, int((width - 12) / (0.58 * self.font_size)))
        # MATLAB counts UTF-16 code units; supplementary characters occupy two wide units.
        units = (sum(4 if ord(char) > 0xffff else 1 + (ord(char) > 255) for char in line)
                 for line in self.toPlainText().split("\n"))
        lines = sum(max(1, ceil(count / capacity)) for count in units)
        if self.max_lines is not None:
            lines = min(lines, self.max_lines)
        return max(self.minimumSizeHint().height(), self.policy.get("ReadonlyChromeHeight", 14)
                   + lines * self.policy.get("ReadonlyLineHeight", 20) - self.vertical_inset())

    def vertical_inset(self):
        _, bottom, _, top = self.policy.get("ReadonlyInset", (4, 3, 4, 3))
        return bottom + top

    def minimumSizeHint(self):
        return C.QSize(24, self.policy.get("ReadonlyMinimumHeight", 38) - self.vertical_inset())

    def sizeHint(self):
        width = self.policy.get("ReadonlyDefaultWidth", 210)
        return C.QSize(width, self.heightForWidth(width))


class WorkbenchSlider(W.QSlider):
    """Paint a native-style track while retaining Qt's input and accessibility."""

    def __init__(self):
        super().__init__(C.Qt.Orientation.Horizontal)

    def paintEvent(self, event):
        option = W.QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        kind = W.QStyle.ComplexControl.CC_Slider
        handle = style.subControlRect(kind, option, W.QStyle.SubControl.SC_SliderHandle)
        track = C.QRectF(8.5, self.height() / 2 - 2.5, self.width() - 17, 5)
        thumb = C.QPointF(handle.center().x() + .5, track.center().y())
        edge = G.QColor("#7d7d7d" if self.isEnabled() else "#c4c9ce")
        face = self.palette().color(G.QPalette.ColorRole.Base)
        if self.hasFocus() and self.isEnabled():
            edge = self.palette().color(G.QPalette.ColorRole.Highlight)
        painter = G.QPainter(self)
        painter.setPen(edge)
        painter.setBrush(face)
        painter.drawRect(track)
        filled = C.QRectF(track)
        if option.upsideDown:
            filled.setLeft(thumb.x())
        else:
            filled.setRight(thumb.x())
        painter.fillRect(filled.intersected(track).adjusted(.5, .5, -.5, -.5), G.QColor("#bfbfbf"))
        left, right = thumb.x() - 7, thumb.x() + 7
        top, shoulder = thumb.y() - 7, thumb.y() + 2
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        painter.drawPolygon(G.QPolygonF([
            C.QPointF(left, top), C.QPointF(right, top), C.QPointF(right, shoulder),
            C.QPointF(thumb.x(), thumb.y() + 7), C.QPointF(left, shoulder),
        ]))
        painter.drawLine(C.QPointF(left + 3, top + 3), C.QPointF(right - 3, top + 3))


class RangeInput(W.QWidget):
    def __init__(self, node_id, label, limits, value, commit):
        super().__init__()
        row = W.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.fields = []
        row.setSpacing(8)
        for name in ("Lower", "Upper"):
            column = W.QVBoxLayout()
            column.setSpacing(4)
            row.addLayout(column, 1)
            caption_text = f"{label} · {name}" if label and name == "Lower" else name
            caption = W.QLabel(caption_text)
            caption.setFixedHeight(22)
            caption.setToolTip(caption_text)
            field = PrecisionInput()
            field.setObjectName(f"{node_id}_{name.lower()}")
            field.setAccessibleName(f"{label} · {name}" if label else name)
            caption.setBuddy(field)
            column.addWidget(caption)
            field.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Expanding)
            column.addWidget(field, 1)
            field.editingFinished.connect(lambda: commit(np.array(self.value())))
            self.fields.append(field)
        self.set_limits(limits)
        self.set_value(value)

    def value(self):
        return [field.value() for field in self.fields]

    def limits(self):
        return self.fields[0].minimum(), self.fields[0].maximum()

    def set_limits(self, limits):
        for field in self.fields:
            field.setRange(*limits)

    def set_value(self, value):
        for field, bound in zip(self.fields, np.asarray(value).ravel(), strict=True):
            field.setValue(float(bound))


def plot_image(panels, resolution):
    bounds = C.QRectF()
    for _, rectangle in panels:
        bounds = bounds.united(rectangle)
    scale = resolution / 96
    image = G.QImage(round(bounds.width() * scale), round(bounds.height() * scale), G.QImage.Format.Format_RGB32)
    if image.isNull():
        raise Unsupported("Could not allocate an image for the selected plots.")
    image.fill(G.QColor("white"))
    image.setDotsPerMeterX(round(resolution / .0254))
    image.setDotsPerMeterY(round(resolution / .0254))
    with G.QPainter(image) as painter:
        painter.scale(scale, scale)
        for axis, rectangle in panels:
            painter.save()
            painter.translate(rectangle.topLeft() - bounds.topLeft())
            painter.setFont(axis.font())
            painter.setPen(axis.palette().text().color())
            if axis.plot_view is not None:
                axis.plot_view.paint(painter, C.QRectF(C.QPointF(), rectangle.size()))
            painter.restore()
    return image


_detached_plots = set()


class Axis(W.QWidget):
    def __init__(self, title, scroll_zoom="xy", *, open_plot_in_studio=None, adjust_plot_style=None):
        super().__init__()
        self.title = title
        self.scroll_zoom = scroll_zoom
        self._wheel_mode = None
        self.series = None
        self.plot_view = None
        self.graphics_snapshot = None
        self.open_plot_in_studio = open_plot_in_studio
        self.adjust_plot_style = adjust_plot_style
        self.studio_handoff_active = False
        self.pan_origin = None
        self.tip_origin = None
        self.pan_enabled = True
        self.data_tips_enabled = True
        self.editors = []
        self.toolbar = None

        self.setMinimumSize(250, 70)
        self.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Expanding)

    def set_toolbar_visible(self, visible):
        if visible and self.toolbar is None:
            toolbar = W.QToolButton(self)
            toolbar.setText("⋯")
            toolbar.setAccessibleName("Plot tools")
            toolbar.setFixedSize(22, 20)
            toolbar.setStyleSheet("""
                QToolButton { border: 0; border-radius: 3px; background: #f5f5f5; color: #616161; padding: 0; }
                QToolButton:hover, QToolButton:focus { background: #e8e8e8; }
                QToolButton::menu-indicator { image: none; width: 0; }
            """)
            toolbar.setPopupMode(W.QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = W.QMenu(toolbar)
            menu.addAction("Zoom in", lambda: self.toolbar_zoom(1))
            menu.addAction("Zoom out", lambda: self.toolbar_zoom(-1))
            menu.addAction("Restore view", self.restore_plot_limits)
            pan = menu.addAction("Pan")
            pan.setCheckable(True)
            pan.setChecked(self.pan_enabled)
            pan.toggled.connect(lambda checked: setattr(self, "pan_enabled", checked))
            tips = menu.addAction("Data tips")
            tips.setCheckable(True)
            tips.setChecked(self.data_tips_enabled)
            tips.toggled.connect(lambda checked: setattr(self, "data_tips_enabled", checked))
            menu.addAction("Export plot…", self.export_plot)
            toolbar.setMenu(menu)
            self.toolbar = toolbar
        if self.toolbar is not None:
            self.toolbar.setVisible(visible)
            self.position_toolbar()

    def position_toolbar(self):
        if self.toolbar is not None and not self.toolbar.isHidden():
            area = self.plot_view.plot_area(self.rect(), self.fontMetrics()) if self.plot_view else C.QRectF(self.rect())
            x = min(self.width() - self.toolbar.width(), round(area.right()) - self.toolbar.width())
            y = round(area.top()) - self.toolbar.height()
            self.toolbar.move(max(0, x), max(0, y))

    def export_plot(self):
        if self.plot_view is None:
            return
        path, _ = W.QFileDialog.getSaveFileName(self, "Export plot", "plot.png", "PNG image (*.png)")
        if path:
            image = plot_image([(self, C.QRectF(self.rect()))], 96)
            if not image.save(path):
                W.QMessageBox.warning(self, "Export plot", "Could not save the plot image.")

    def toolbar_zoom(self, steps):
        if self.plot_view is not None and self.plot_view.zoom_enabled:
            self.plot_view.zoom(.5, .5, steps)
            self.position_toolbar()
            self.update()

    def restore_plot_limits(self):
        if self.plot_view is not None:
            self.plot_view.restore_limits()
            self.position_toolbar()
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        view = self.plot_view
        if view is not None and view.size_changed is not None:
            owner = self.window()
            if isinstance(owner, Workbench) and owner._closed:
                return
            try:
                view.size_changed(view)
            except (ValueError, OSError, MatlabUnsupported) as exc:
                if not isinstance(owner, Workbench):
                    raise
                owner.set_status(str(exc))
            self.update()
        self.position_toolbar()

    def active_editor(self):
        return next((editor for editor in reversed(self.editors) if editor.model is not None), None)

    def update_editor_instruction(self):
        editor = self.active_editor()
        instruction = editor.instruction if editor is not None else ""
        self.setToolTip(instruction)
        if self.plot_view is not None:
            self.plot_view.instruction = instruction
        self.position_toolbar()
        self.update()

    def mousePressEvent(self, event):
        if event.button() != C.Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        position = event.position()
        editor = self.active_editor()
        if editor and editor.press(position):
            event.accept()
            return
        view = self.plot_view
        if view is not None and view.plot_area(self.rect(), self.fontMetrics()).contains(position):
            if self.pan_enabled and view.pan_enabled:
                self.pan_origin = (view.revision, position)
            if self.data_tips_enabled and view.data_tips_enabled and view.spec.lines:
                self.tip_origin = (view.revision, position)
            if self.pan_origin is not None or self.tip_origin is not None:
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        editor = self.active_editor()
        if (event.button() == C.Qt.MouseButton.LeftButton and editor
                and editor.double_click(event.position())):
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        if self.tip_origin is not None:
            _, origin = self.tip_origin
            if (event.position() - origin).manhattanLength() > W.QApplication.startDragDistance():
                self.tip_origin = None
        if self.pan_origin is not None:
            revision, origin = self.pan_origin
            view = self.plot_view
            if (event.buttons() & C.Qt.MouseButton.LeftButton and view is not None
                    and view.pan_enabled and view.revision == revision):
                area = view.plot_area(self.rect(), self.fontMetrics())
                delta = event.position() - origin
                view.pan(delta.x() / area.width(), delta.y() / area.height())
                self.pan_origin = (revision, event.position())
                self.update()
                event.accept()
                return
            self.pan_origin = None
        editor = self.active_editor()
        if editor and editor.move(event.position()):
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == C.Qt.MouseButton.LeftButton and (self.pan_origin or self.tip_origin):
            view = self.plot_view
            if (self.tip_origin and view is not None and view.revision == self.tip_origin[0]
                    and (event.position() - self.tip_origin[1]).manhattanLength() <= W.QApplication.startDragDistance()):
                tip = view.nearest_tip(self.rect(), self.fontMetrics(), event.position())
                if tip is not None:
                    extend = bool(event.modifiers() & C.Qt.KeyboardModifier.ShiftModifier)
                    if not extend:
                        view.pinned_tips = (tip,)
                    elif tip not in view.pinned_tips:
                        view.pinned_tips += (tip,)
                    self.update()
            self.tip_origin = self.pan_origin = None
            event.accept()
            return
        editor = self.active_editor()
        if (event.button() == C.Qt.MouseButton.LeftButton and editor
                and editor.release(event.position())):
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def wheel_choices(self):
        if self.plot_view and self.plot_view.spec.right_y is not None:
            return (("x", "X only"), ("left", "Left Y only"), ("right", "Right Y only"),
                    ("both", "X + both Y axes"))
        return (("xy", "X + Y"), ("x", "X only"), ("y", "Y only"))

    def wheel_mode(self):
        choices = dict(self.wheel_choices())
        if self._wheel_mode is None:
            initial = self.scroll_zoom if "xy" in choices else "x"
        else:
            initial = self._wheel_mode
        self._wheel_mode = initial if initial in choices else next(iter(choices))
        return self._wheel_mode

    def open_detached_plot(self):
        from matlab_subset import (AxesGuide, GraphicsHandles, GraphicsLine, GraphicsPatch, close_figure,
                                   copy_graphics_object, graphics_legend, staged_figure)
        from plot_runtime import PlotView, graphics_at_view, staged_plot_spec

        snapshot = self.graphics_snapshot(self)
        if snapshot.right_y is not None:
            message = ("Editable standalone copying cannot preserve both Y axes. "
                       "Use Copy this plot or Send this plot to Studio instead.")
            if os.environ.get("LABKIT_GUI_TEST_MODE") == "hidden":
                raise Unsupported(message)
            W.QMessageBox.warning(self, "Open axes in new figure", message)
            return
        figure = staged_figure(Visible="off")
        copied = copy_graphics_object(snapshot, figure)
        if copied.raster_handle is None:
            copied.data_aspect_mode = "auto"
            copied.plot_box_aspect_mode = "auto"
        else:
            copied.equal_data_units = True
        named = GraphicsHandles(item for item in copied.paint_order
                                if (name := getattr(item, "display_name", "")) and not name.startswith("_")
                                and getattr(item, "handle_visible", True)
                                and isinstance(item, (GraphicsLine, GraphicsPatch, AxesGuide)))
        if named:
            graphics_legend(copied, named)

        dialog = W.QDialog()
        dialog.setObjectName("labkitAxesPopout")
        dialog.setWindowTitle(snapshot.title or "LabKit Plot")
        dialog.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setFont(self.font())
        palette = self.palette()
        palette.setColor(G.QPalette.ColorRole.Window, G.QColor("white"))
        palette.setColor(G.QPalette.ColorRole.Text, G.QColor("#212121"))
        dialog.setPalette(palette)
        layout = W.QVBoxLayout(dialog)
        layout.setContentsMargins(12, 0, 12, 8)
        layout.setSpacing(8)
        toolbar = W.QHBoxLayout()
        toolbar.setSpacing(0)
        layout.addLayout(toolbar)
        axis = Axis(snapshot.title, open_plot_in_studio=self.open_plot_in_studio,
                    adjust_plot_style=self.adjust_plot_style)
        axis.graphics_snapshot = partial(graphics_at_view, copied)
        layout.addWidget(axis, 1)

        def redraw():
            current = axis.plot_view
            spec = staged_plot_spec(copied)
            if current is not None:
                current.spec = spec
            else:
                axis.plot_view = PlotView.prepare(None, spec, None)
            axis.position_toolbar()
            axis.update()

        def add_tool(label, callback):
            button = W.QPushButton(label)
            toolbar.addWidget(button, 1)
            button.clicked.connect(callback)
            return button

        adjust_style = self.adjust_plot_style

        def adjust(command):
            adjust_style(copied, command, _m_nargout=0)
            redraw()

        if adjust_style is not None:
            for label, kind in (("Font", "font"), ("Line", "line"), ("Axes", "axes"), ("Grid", "grid")):
                add_tool(f"{label} +", partial(adjust, kind + "Increase"))
                add_tool(f"{label} -", partial(adjust, kind + "Decrease"))

        def rotate_ticks():
            copied["XTickLabelRotation"] = 0. if copied.x_tick_rotation else 45.
            rotation.setText("X labels -" if copied.x_tick_rotation else "X labels /")
            redraw()

        rotation = add_tool("X labels -" if copied.x_tick_rotation else "X labels /", rotate_ticks)
        rotation.setToolTip("Switch X-axis tick labels between angled and horizontal.")
        add_tool("Send to Studio", axis.send_to_studio)
        dialog.resize(max(650, self.width()), max(420, self.height()))
        layout.setGeometry(dialog.rect())
        redraw()
        axis.set_toolbar_visible(True)
        _detached_plots.add(dialog)

        def release():
            close_figure(figure)
            _detached_plots.discard(dialog)

        dialog.finished.connect(release)
        if os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
            dialog.show()
        return dialog

    def send_to_studio(self, *, profile=False):
        if self.graphics_snapshot is None or self.studio_handoff_active:
            return
        self.studio_handoff_active = True
        W.QApplication.setOverrideCursor(C.Qt.CursorShape.WaitCursor)
        try:
            if self.open_plot_in_studio is None:
                raise Unsupported("Figure Studio is not available in this LabKit installation.")
            if not profile:
                return self.open_plot_in_studio(self.graphics_snapshot(self))

            from cProfile import Profile
            from io import StringIO
            from pstats import Stats

            profiler = Profile()
            with profiler:
                editor = self.open_plot_in_studio(self.graphics_snapshot(self))
            report = StringIO()
            Stats(profiler, stream=report).strip_dirs().sort_stats("cumulative").print_stats(25)
            summary = report.getvalue().strip()
            owner = self.window()
            if isinstance(owner, Workbench):
                owner.session_log.record("info", "plots.studio_profile", "Studio handoff profile\n" + summary,
                                         "performance", "developer")
            if isinstance(editor, Workbench):
                editor.session_log.record("info", "plots.studio_profile", "Studio handoff profile\n" + summary,
                                          "performance", "developer")
            return editor
        except (OSError, ValueError, MatlabUnsupported) as error:
            if os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
                W.QMessageBox.warning(self, "Figure Studio", str(error))
            else:
                raise
        finally:
            W.QApplication.restoreOverrideCursor()
            self.studio_handoff_active = False

    def plot_menu(self, tip=None):
        menu = W.QMenu(self)
        if tip is not None:
            def remove_tip():
                view = self.plot_view
                if view is not None:
                    view.pinned_tips = tuple(pinned for pinned in view.pinned_tips if pinned != tip)
                    self.update()
            menu.addAction("Delete Data Tip", remove_tip)
        if self.graphics_snapshot is not None:
            menu.addAction("Open axes in new figure", self.open_detached_plot)
        menu.addAction("Copy this plot", lambda: W.QApplication.clipboard().setImage(
            plot_image([(self, C.QRectF(self.rect()))], 300)))
        if self.graphics_snapshot is not None:
            menu.addAction("Send this plot to Studio", self.send_to_studio)
        owner = self.window()
        if isinstance(owner, Workbench):
            menu.addAction("Copy selected plots...", owner.copy_selected_plots)
        if self.graphics_snapshot is not None:
            diagnostics = menu.addMenu("Plot diagnostics")
            diagnostics.addAction("Profile Studio handoff", partial(self.send_to_studio, profile=True))
        if not self.plot_view.zoom_enabled:
            return menu
        choices = self.wheel_choices()
        mode = self.wheel_mode()
        wheel = menu.addMenu("Mouse wheel: " + dict(choices)[mode])
        group = G.QActionGroup(wheel)
        for value, label in choices:
            action = wheel.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == mode)
            action.setData(value)
            group.addAction(action)

        def select(action):
            self._wheel_mode = action.data()
            wheel.setTitle("Mouse wheel: " + action.text())

        group.triggered.connect(select)
        return menu

    def contextMenuEvent(self, event):
        view = self.plot_view
        if view is None:
            return super().contextMenuEvent(event)
        tip = None
        if view.pinned_tips:
            area = view.plot_area(self.rect(), self.fontMetrics())
            for pinned in reversed(view.pinned_tips):
                anchor, box = view.tip_layout(self.rect(), area, pinned)
                if area.contains(anchor) and box.adjusted(-4, -4, 4, 4).contains(C.QPointF(event.pos())):
                    tip = pinned
                    break
        menu = self.plot_menu(tip)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def wheelEvent(self, event):
        if self.plot_view is None:
            return super().wheelEvent(event)
        editor = self.active_editor()
        if isinstance(editor, Interval) and editor.scroll(event.position(), -event.angleDelta().y() / 120):
            event.accept()
            return
        if not self.plot_view.zoom_enabled:
            return super().wheelEvent(event)
        area = self.plot_view.plot_area(self.rect(), self.fontMetrics())
        if area.contains(event.position()) and event.angleDelta().y():
            x = (event.position().x() - area.left()) / area.width()
            y = (area.bottom() - event.position().y()) / area.height()
            self.plot_view.zoom(x, y, event.angleDelta().y() / 120,
                                mode=self.wheel_mode(), clamp_image=True)
            self.position_toolbar()
            self.update()
            event.accept()
        else:
            super().wheelEvent(event)

    def event(self, event):
        if event.type() == C.QEvent.Type.ToolTip and self.data_tips_enabled and self.plot_view is not None:
            tip = self.plot_view.data_tip(self.rect(), self.fontMetrics(), event.pos())
            if tip:
                W.QToolTip.showText(event.globalPos(), "<qt>" + escape(tip).replace("\n", "<br>") + "</qt>", self)
                return True
        return super().event(event)

    def paintEvent(self, event):
        painter = G.QPainter(self)
        painter.setPen(self.palette().text().color())
        if self.plot_view is not None:
            self.plot_view.paint(painter, self.rect(), retain_legend=True)
            editor = self.active_editor()
            if editor:
                editor.paint(painter)
            painter.end()
            return
        painter.drawText(16, 20, self.title)
        bounds = self.rect().adjusted(20, 30, -15, -20)
        painter.drawRect(bounds)
        if self.series is not None:
            x, y, label = self.series
            left, bottom = min(x), min(y)
            width, height = max(x) - left or 1, max(y) - bottom or 1
            points = [
                C.QPointF(bounds.left() + bounds.width() * (a - left) / width,
                          bounds.bottom() - bounds.height() * (b - bottom) / height)
                for a, b in zip(x, y, strict=True)
            ]
            painter.drawPolyline(G.QPolygonF(points))
            painter.drawText(bounds.left(), bounds.bottom() + 15, label)
        painter.end()


def create_plot_axes(node, open_plot_in_studio, adjust_plot_style, *, auxiliary=False):
    names = node["AxisIds"]
    config = node["Configuration"]
    if auxiliary:
        titles, zoom_modes = [""] * len(names), ["xy"] * len(names)
    else:
        titles = config.get("AxisTitles") or names
        zoom_modes = config.get("ScrollZoomAxes") or ["xy"] * len(names)
    if isinstance(titles, str):
        titles = [titles]
    if isinstance(zoom_modes, str):
        zoom_modes = [zoom_modes]
    axes = {}
    for name, title, zoom in zip(names, titles, zoom_modes, strict=True):
        axis = Axis(title, zoom, open_plot_in_studio=open_plot_in_studio,
                    adjust_plot_style=adjust_plot_style)
        axis.setObjectName(name)
        axes[name] = axis
    return axes


class RailButton(W.QPushButton):
    def __init__(self, text, *, bold=False, allow_wrap=False):
        super().__init__(text)
        self.bold_label = bold
        self.allow_wrap = allow_wrap
        self.setFont(workbench_font(14, bold=bold))
        self.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        if self.property("role") == "header-action":
            metrics = G.QFontMetrics(workbench_font(14, bold=True))
            hint.setWidth(metrics.horizontalAdvance(self.text().replace("&&", "&")) + 12)
        else:
            # Fit the text within the rail instead of widening the entire pane.
            hint.setWidth(0)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        font = workbench_font(14, bold=self.bold_label or self.property("role") == "header-action")
        label = self.text().replace("&&", "&")
        available = (self.file_label_rect().width() if self.allow_wrap
                     else self.contentsRect().width() - 12)
        while G.QFontMetrics(font).horizontalAdvance(label) > available and font.pixelSize() > 12:
            if self.wrapped_label(label, font, available):
                break
            font.setPixelSize(font.pixelSize() - 1)
        if font != self.font():
            self.setFont(font)

    def file_label_rect(self):
        option = W.QStyleOptionButton()
        self.initStyleOption(option)
        return self.style().subElementRect(W.QStyle.SubElement.SE_PushButtonContents, option, self)

    def wrapped_label(self, label, font, available):
        metrics = G.QFontMetrics(font)
        if not self.allow_wrap or 2 * metrics.lineSpacing() > self.height() - 4:
            return ""
        for split in reversed([index for index, char in enumerate(label) if char == " "]):
            upper, lower = label[:split].rstrip(), label[split:].lstrip()
            if upper and lower and max(metrics.horizontalAdvance(upper), metrics.horizontalAdvance(lower)) <= available:
                return upper + "\n" + lower
        return ""

    def paintEvent(self, event):
        if self.allow_wrap:
            label = self.text().replace("&&", "&")
            available = self.file_label_rect().width()
            wrapped = (self.wrapped_label(label, self.font(), available)
                       if self.fontMetrics().horizontalAdvance(label) > available else "")
            if wrapped:
                option = W.QStyleOptionButton()
                self.initStyleOption(option)
                option.text = wrapped.replace("&", "&&")
                with W.QStylePainter(self) as painter:
                    painter.drawControl(W.QStyle.ControlElement.CE_PushButton, option)
                return
        super().paintEvent(event)


class WorkbenchChoice(W.QComboBox):
    def paintEvent(self, event):
        option = W.QStyleOptionComboBox()
        self.initStyleOption(option)
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.ComplexControl.CC_ComboBox, option)
        field = self.style().subControlRect(W.QStyle.ComplexControl.CC_ComboBox, option,
                                            W.QStyle.SubControl.SC_ComboBoxEditField, self)
        option.currentText = self.fontMetrics().elidedText(option.currentText,
                                                           C.Qt.TextElideMode.ElideRight, max(1, field.width()))
        painter.drawControl(W.QStyle.ControlElement.CE_ComboBoxLabel, option)
        center = C.QPointF(self.width() - 12, self.height() / 2)
        painter.setPen(C.Qt.PenStyle.NoPen)
        painter.setBrush(G.QColor("#616161" if self.isEnabled() else "#c1c2c4"))
        painter.drawPolygon(G.QPolygonF((center + C.QPointF(-4, -2), center + C.QPointF(4, -2),
                                         center + C.QPointF(0, 3))))
        painter.end()


class PlotModes(W.QWidget):
    def __init__(self, modes, policy, activate):
        super().__init__()
        self.setProperty("role", "workspace-navigation")
        layout = W.QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(policy.get("ButtonGap", 8))
        columns = ceil(len(modes) / ceil(len(modes) / 3))
        self.buttons = {}
        for index, label in enumerate(modes):
            button = RailButton(label.replace("&", "&&"), bold=True, allow_wrap=True)
            button.setCheckable(True)
            button.setFixedHeight(policy.get("ButtonHeight", 48))
            button.clicked.connect(lambda _, value=label: activate(value))
            layout.addWidget(button, *divmod(index, columns))
            layout.setColumnStretch(index % columns, 1)
            self.buttons[label] = button
        self.select(modes[0])

    def select(self, value):
        self.selected = value
        for label, button in self.buttons.items():
            button.setChecked(label == value)


class PageNavigation(W.QWidget):
    def __init__(self, pages, policy, *, sidebar=False):
        super().__init__()
        self.pages = pages
        self.sidebar = sidebar
        self.setProperty("role", "control-navigation" if sidebar else "workspace-navigation")
        self.setSizePolicy(W.QSizePolicy.Policy.Preferred if sidebar else W.QSizePolicy.Policy.Expanding,
                           W.QSizePolicy.Policy.Fixed)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.grid = W.QGridLayout()
        layout.addLayout(self.grid)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(policy.get("ButtonGap", 8))
        self.target_height = policy.get("ButtonHeight", 48)
        self.buttons = []
        self.columns = 0
        self.button_width = 96
        for index in range(pages.count()):
            title = pages.tabText(index)
            button = RailButton(title.replace("&", "&&"), bold=True, allow_wrap=True)
            button.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
            page = pages.widget(index)
            content = page.widget() if isinstance(page, W.QScrollArea) else page
            button.setObjectName(content.objectName() + ".navigate")
            button.setCheckable(True)
            button.setFixedHeight(self.target_height)
            button.clicked.connect(lambda _checked=False, index=index: self.select(index))
            self.button_width = max(self.button_width, button.fontMetrics().horizontalAdvance(title) + 24)
            self.buttons.append(button)
        self.pages.currentChanged.connect(self.sync)
        self.sync(pages.currentIndex())
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        gap = self.grid.spacing()
        capacity = 2 if self.sidebar else max(1, (self.contentsRect().width() + gap) // (self.button_width + gap))
        rows = ceil(len(self.buttons) / capacity)
        columns = ceil(len(self.buttons) / rows)
        if columns == self.columns:
            return
        for column in range(max(columns, self.columns)):
            self.grid.setColumnStretch(column, int(column < columns))
        self.columns = columns
        for index, button in enumerate(self.buttons):
            self.grid.addWidget(button, *divmod(index, columns))
        self.setFixedHeight(rows * self.target_height + (rows - 1) * gap)

    def select(self, index):
        self.pages.setCurrentIndex(index)
        self.sync(self.pages.currentIndex())

    def sync(self, index):
        for number, button in enumerate(self.buttons):
            button.setChecked(number == index)


class DividerHandle(W.QSplitterHandle):
    section_drag = None

    def mousePressEvent(self, event):
        splitter = self.splitter()
        if isinstance(splitter, ControlSections) and event.button() == C.Qt.MouseButton.LeftButton:
            section = splitter.indexOf(self) - 1
            self.section_drag = (section, splitter.sizes()[section], event.globalPosition().y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.section_drag is None:
            super().mouseMoveEvent(event)
            return
        section, height, start = self.section_drag
        self.splitter().resize_section(section, height + event.globalPosition().y() - start)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.section_drag is None:
            super().mouseReleaseEvent(event)
            return
        self.section_drag = None
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = G.QPainter(self)
        bounds = self.rect()
        center = bounds.center()
        rule = self.palette().color(G.QPalette.ColorRole.Mid)
        grip = self.palette().color(G.QPalette.ColorRole.PlaceholderText)
        painter.setPen(rule)
        if self.orientation() == C.Qt.Orientation.Horizontal:
            edge = bounds.right()
            painter.drawLine(edge, bounds.top(), edge, bounds.bottom())
            painter.fillRect(edge - 1, center.y() - 14, 2, 28, grip)
        else:
            painter.drawLine(bounds.left(), center.y(), bounds.right(), center.y())
            painter.fillRect(center.x() - 14, center.y(), 28, 2, grip)
        painter.end()


class WorkbenchSplitter(W.QSplitter):
    def createHandle(self):
        return DividerHandle(self.orientation(), self)


class ControlSections(WorkbenchSplitter):
    """Keep user resize offsets when a section grows or shrinks with its contents."""

    def __init__(self, children, policy):
        super().__init__(C.Qt.Orientation.Vertical)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(policy.get("SplitterThickness", 24))
        self.resize_minimum = policy.get("MinimumResizableRowHeight", 80)
        self.preferred = []
        self.user_offsets = [0] * len(children)
        for child in children:
            if child.minimumHeight() == child.maximumHeight():
                # A compact note keeps its authored initial height, while its
                # row can acquire more space when the divider is dragged.
                container = W.QWidget()
                layout = W.QVBoxLayout(container)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.addWidget(child)
                self.addWidget(container)
            else:
                self.addWidget(child)
        self.splitterMoved.connect(self.remember_offsets)
        self.refresh_heights()

    def resize_section(self, index, height):
        height = max(self.resize_minimum, round(height))
        self.user_offsets[index] = height - self.preferred[index]
        self.apply_heights()

    def remember_offsets(self):
        self.user_offsets = [actual - default for actual, default in zip(self.sizes(), self.preferred, strict=True)]

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.refresh_heights()

    def refresh_heights(self):
        sections = [self.widget(i) for i in range(self.count())]
        preferred = []
        for section in sections:
            layout = section.layout()
            height = layout.totalHeightForWidth(self.width()) if layout and layout.hasHeightForWidth() else -1
            preferred.append(max(section.minimumHeight(), section.minimumSizeHint().height(),
                                 height if height >= 0 else section.sizeHint().height()))
        if self.preferred == preferred:
            return
        self.preferred = preferred
        self.apply_heights()

    def apply_heights(self):
        heights = []
        for index, (default, offset) in enumerate(zip(self.preferred, self.user_offsets, strict=True)):
            section = self.widget(index)
            heights.append(max(section.minimumHeight(), section.minimumSizeHint().height(), default + offset))
        self.setFixedHeight(sum(heights) + self.handleWidth() * (len(heights) - 1))
        self.setSizes(heights)


class WrappedCheckBox(W.QCheckBox):
    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        option = W.QStyleOptionButton()
        self.initStyleOption(option)
        text_rect = self.style().subElementRect(W.QStyle.SubElement.SE_CheckBoxContents, option, self)
        option.text = ""
        painter = W.QStylePainter(self)
        painter.drawControl(W.QStyle.ControlElement.CE_CheckBox, option)
        alignment = C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignVCenter
        mode = int(alignment) | int(C.Qt.TextFlag.TextWordWrap) | int(C.Qt.TextFlag.TextShowMnemonic)
        painter.drawItemText(text_rect, mode, self.palette(), self.isEnabled(), self.text(),
                             G.QPalette.ColorRole.WindowText)
        painter.end()


class TableValueDelegate(W.QStyledItemDelegate):
    """Format displayed numbers independently of the editor's stored value."""

    NUMBER_DISPLAY = C.Qt.ItemDataRole.UserRole + 1

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        displayed = index.data(self.NUMBER_DISPLAY)
        if displayed is not None:
            option.text = displayed


class WorkbenchTable(W.QTableWidget):
    """Give native-sized table headings room and scroll overflowing columns."""

    HEADER_HEIGHT = 27

    def __init__(self, preferred_height=None):
        super().__init__()
        self.preferred_height = preferred_height
        self._column_layout = None
        self.horizontalHeader().setMinimumSectionSize(75)
        self.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeMode.Interactive)
        self.verticalHeader().setMinimumSectionSize(23)
        self.verticalHeader().setDefaultSectionSize(23)

    def sizeHint(self):
        size = super().sizeHint()
        if self.preferred_height is not None:
            size.setHeight(self.preferred_height)
        return size

    def setRowCount(self, count):
        previous = self.rowCount()
        super().setRowCount(count)
        # Native table rows advance 70 logical pixels per three rows.
        # Distribute the rounding across rows instead of accumulating it.
        for row in range(previous + (1 - previous) % 3, count, 3):
            self.setRowHeight(row, 24)

    def setHorizontalHeaderLabels(self, labels):
        super().setHorizontalHeaderLabels(labels)
        self.fit_columns(self.viewport().width())

    def updateGeometries(self):
        super().updateGeometries()
        self.fit_columns(self.viewport().width())

    def fit_columns(self, available):
        count = self.columnCount()
        if not count:
            return
        header = self.horizontalHeader()
        labels = tuple(str(self.model().headerData(column, C.Qt.Orientation.Horizontal))
                       for column in range(count))
        layout = (labels, header.font().toString(), available)
        if layout == self._column_layout:
            return
        self._column_layout = layout
        metrics = header.fontMetrics()
        widths = [max(header.minimumSectionSize(), metrics.horizontalAdvance(label) + 19) for label in labels]
        extra, remainder = divmod(max(0, available - sum(widths)), count)
        for column, width in enumerate(widths):
            self.setColumnWidth(column, width + extra + (column < remainder))


class PlotOptions(W.QScrollArea):
    """Reflow a headed workspace's plot and option pane at the native breakpoint."""

    def __init__(self, plot, options, widths, layout_policy):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(W.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.panels = (plot, options)
        self.widths = widths
        self.layout_policy = layout_policy
        self.width_limits = [(item.minimumWidth(), item.maximumWidth()) for item in self.panels]
        self.minimum_heights = [item.minimumHeight() for item in self.panels]
        self.stacked = None
        content = W.QWidget()
        self.grid = W.QGridLayout(content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(layout_policy.get("ContentSpacing", 8))
        self.setWidget(content)
        self.reflow()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        policy = self.layout_policy
        stacked = self.width() < policy.get("PlotOptionsStackBreakpoint", 760)
        if self.stacked != stacked:
            self.stacked = stacked
            for index, (panel, width, limits) in enumerate(zip(self.panels, self.widths, self.width_limits, strict=True)):
                self.grid.removeWidget(panel)
                panel.setMinimumWidth(limits[0])
                panel.setMaximumWidth(limits[1])
                alignment = C.Qt.AlignmentFlag(0)
                if not stacked and isinstance(width, (int, float)):
                    panel.setFixedWidth(round(width))
                elif not stacked and width == "fit":
                    alignment = C.Qt.AlignmentFlag.AlignLeft
                self.grid.addWidget(panel, index if stacked else 0, 0 if stacked else index, alignment)
                self.grid.setColumnStretch(index, int(stacked and index == 0 or not stacked and width == "1x"))
            self.setVerticalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAsNeeded if stacked
                                            else C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        minimum_heights = self.minimum_heights
        if stacked:
            available_height = self.window().height() - policy.get("PlotStackWindowReserve", 420)
            minimum_heights = (max(policy.get("PlotStackMinimumHeight", 340), available_height),
                               policy.get("PlotOptionsStackHeight", 250))
        for panel, height in zip(self.panels, minimum_heights, strict=True):
            panel.setMinimumHeight(height)


class Workbench(W.QWidget):
    committed = C.Signal(str, object)
    posted = C.Signal(str, object)

    def __init__(self, document, handlers, *, initial_state, source_picker=None, prepare_view=None,
                 manage_sources=False, file_panels=None, close_resources=None, interaction_entries=None,
                 session_log=None, open_plot_in_studio=None):
        super().__init__()
        if document["schema"] != 1:
            raise Unsupported("Unknown experiment declaration schema")
        self.nodes = {node["Id"]: node for node in document["nodes"]}
        self.parents = {child: node for node in self.nodes.values() for child in node["ChildIds"]}
        self.interactions = {}
        self.state = deepcopy(checked_state(initial_state))
        self.handlers = handlers
        self.source_picker = source_picker
        self.file_panels = file_panels
        self.session_log = session_log if session_log is not None else SessionLog()
        self.log_viewer = None
        self.close_resources = close_resources
        self.open_plot_in_studio = open_plot_in_studio
        self._closed = False
        self.close_prompt = None
        self.closing_confirmed = False
        self._transition_depth = 0
        self._posted_events = {}
        self._posted_timer = C.QTimer(self)
        self._posted_timer.setSingleShot(True)
        self._posted_timer.timeout.connect(self._drain_posted_events)
        self.posted.connect(self._retain_posted_event)
        self.interaction_entries = interaction_entries or {}
        self.manage_sources = manage_sources or file_panels is not None
        self.sliders = {}
        self.control_sections = []
        self.auxiliary_plots = {}
        self.prepare_view = prepare_view
        self.controls = {}
        self.writers = {}
        definition = document["definition"]
        self.display_name = definition.get("DisplayName", definition["Title"])
        self.setWindowTitle(definition["Title"])
        appearance = document.get("appearance")
        self.layout_policy = document.get("layoutPolicy", {})
        policy = self.layout_policy
        inset = policy.get("OuterInset", 24)
        initial_rail = policy.get("ControlPaneWidth", 316)
        header_top = policy.get("HeaderTopInset", 16)
        header_height = policy.get("HeaderContentHeight", 48)
        header_gap = policy.get("HeaderBottomGap", 11)
        self.setFont(workbench_font(13))
        if appearance:
            self.use_appearance(appearance)

        root, = [node for node in self.nodes.values() if node["Kind"] == "workbench"]
        children = [self.nodes[child_id] for child_id in root["ChildIds"]]
        has_workspace = any(child["Kind"] == "workspace" for child in children)
        action = root["Configuration"]["HeaderAction"]
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        splitter = WorkbenchSplitter()
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(policy.get("SplitterThickness", 24))
        layout.addWidget(splitter, 1)

        controls = W.QWidget()
        controls.setObjectName("workbenchSidebar")
        vertical = W.QVBoxLayout(controls)
        vertical.setSpacing(0)
        vertical.setContentsMargins(0, 0, 0, 0)
        rail_end = max(0, inset - splitter.handleWidth()) if has_workspace else inset
        full_header_height = header_top + header_height + header_gap
        if has_workspace and appearance:
            controls.setAutoFillBackground(True)
            sidebar_palette = controls.palette()
            sidebar_palette.setColor(G.QPalette.ColorRole.Window, G.QColor.fromRgbF(*appearance["Background"]))
            controls.setPalette(sidebar_palette)
        splitter.addWidget(controls)

        header = W.QWidget()
        header.setObjectName("workbenchBrand")
        header.setFixedHeight(full_header_height)
        header_layout = W.QVBoxLayout(header)
        header_layout.setContentsMargins(inset, header_top, rail_end, 0)
        header_layout.setSpacing(0)
        brand_row = W.QWidget()
        brand_row.setFixedHeight(header_height)
        header_layout.addWidget(brand_row)
        brand = W.QHBoxLayout(brand_row)
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setSpacing(8)
        header_layout.addStretch()
        if has_workspace:
            rule = W.QFrame()
            rule.setFixedHeight(1)
            if appearance:
                line_color = G.QColor.fromRgbF(*appearance["Line"]).name()
                rule.setStyleSheet(f"background: {line_color}")
            header_layout.addWidget(rule)
        vertical.addWidget(header)
        mark_path = Path(__file__).with_name("labkit-perspective.svg")
        if mark_path.is_file():
            mark = W.QLabel()
            size = 28
            mark.setPixmap(G.QIcon(str(mark_path)).pixmap(C.QSize(size, size), 2.0))
            mark.setFixedWidth(size)
            mark.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            brand.addWidget(mark)
        self.tools_button = W.QPushButton("LabKit")
        self.tools_button.setObjectName("labkitToolsButton")
        self.tools_button.setFixedSize(68, header_height)
        self.tools_button.setToolTip("Open LabKit tools")
        self.tools_button.setFont(workbench_font(14, bold=True))
        brand.addWidget(self.tools_button)
        family = W.QLabel(definition.get("Family", ""))
        family.setObjectName("labkitFamily")
        family.setFont(workbench_font(13))
        family.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
        brand.addWidget(family)
        if not has_workspace:
            brand.addWidget(W.QLabel(definition.get("DisplayName", definition["Title"])))
        brand.addStretch()
        if not has_workspace and action:
            button = self.build(action)
            button.setProperty("role", "header-action")
            button.setFixedHeight(header_height)
            brand.addWidget(button)

        control_pane = W.QWidget()
        control_pane.setObjectName("workbenchControlPane")
        control_layout = W.QVBoxLayout(control_pane)
        control_layout.setContentsMargins(inset, 0, rail_end, 16)
        control_layout.setSpacing(7)
        vertical.addWidget(control_pane, 1)
        self.pages = W.QTabWidget()
        self.pages.setObjectName("workbenchControls")
        self.pages.tabBar().hide()
        self.pages.setDocumentMode(True)
        control_nodes = [child for child in children if child["Kind"] != "workspace" and child["Id"] != action]
        task_pages = ((len(control_nodes) > 1 or root["Configuration"].get("LinkedPages")) and all(child["Kind"] == "tab" for child in control_nodes))
        def control_scroll(content):
            page = W.QScrollArea()
            page.verticalScrollBar().setObjectName("workbenchControlScroll")
            page.setWidgetResizable(True)
            page.setFrameShape(W.QFrame.Shape.NoFrame)
            page.setWidget(content)
            if appearance:
                color = G.QColor.fromRgbF(*appearance["Background" if has_workspace else "Surface"])
                viewport_palette = page.viewport().palette()
                viewport_palette.setColor(G.QPalette.ColorRole.Base, color)
                page.viewport().setPalette(viewport_palette)
                content_palette = content.palette()
                content_palette.setColor(G.QPalette.ColorRole.Window, color)
                content.setPalette(content_palette)
            return page

        if not task_pages:
            group = W.QWidget()
            content_layout = W.QVBoxLayout(group)
            content_layout.setContentsMargins(0, 0, 0, 0)
            content_layout.setSpacing(7)
            control_area = control_scroll(group)
            title = W.QLabel("DATA WORKSPACE")
            title.setObjectName("workbenchDataTitle")
            font = title.font()
            font.setBold(True)
            font.setPixelSize(12)
            title.setFont(font)
            title.setFixedHeight(18)
            title.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
            control_layout.addWidget(title)
            control_layout.addWidget(control_area, 1)
        for child in control_nodes:
            child_id = child["Id"]
            if task_pages:
                self.pages.addTab(control_scroll(self.build(child_id)), child["Configuration"]["Title"])
            else:
                widget = self.build(child_id)
                if child["Kind"] == "dataTable":
                    widget.setFixedHeight(self.layout_policy.get("TableHeight", 202))
                content_layout.addWidget(widget)
        if not task_pages:
            content_layout.addStretch()
        if self.pages.count() > 1:
            control_layout.addWidget(PageNavigation(self.pages, policy, sidebar=True))
        if self.pages.count():
            control_layout.addWidget(self.pages, 1)
        if has_workspace:
            controls.setMinimumWidth(policy.get("MinimumControlPaneWidth", 260))
            workspace = W.QWidget()
            workspace.setObjectName("workbenchWorkspace")
            workspace.setMinimumWidth(policy.get("MinimumWorkspaceWidth", 360))
            body = W.QVBoxLayout(workspace)
            body.setSpacing(header_gap)
            body.setContentsMargins(0, header_top, 0, 22)
            title_bar = W.QHBoxLayout()
            title_bar.setContentsMargins(inset, 0, inset, 0)
            title = W.QLabel(definition.get("DisplayName", definition["Title"]))
            font = title.font()
            font.setBold(True)
            font.setPixelSize(policy.get("TitleFontSize", 20))
            title.setFont(font)
            title.setObjectName("labkitAppTitle")
            title.setMinimumHeight(header_height)
            title_bar.addWidget(title)
            body.addLayout(title_bar)
            workspace_node, = [child for child in children if child["Kind"] == "workspace"]
            views = self.build(workspace_node["Id"])
            body.addWidget(views, 1)
            if root["Configuration"].get("LinkedPages"):
                self.pages.setCurrentIndex(views.currentIndex())
                self.pages.currentChanged.connect(views.setCurrentIndex)
                views.currentChanged.connect(self.pages.setCurrentIndex)
                title_bar.addStretch()
            elif isinstance(views, W.QTabWidget) and views.count():
                title_bar.addStretch()
                navigation = PageNavigation(views, policy)
                navigation.setContentsMargins(inset, 0, inset, 0)
                body.insertWidget(1, navigation)
            else:
                title_bar.addStretch()
            if action:
                button = self.build(action)
                button.setProperty("role", "header-action")
                button.setFixedHeight(header_height)
                title_bar.addWidget(button)
            splitter.addWidget(workspace)
            splitter.setStretchFactor(0, 0)
            splitter.setStretchFactor(1, 1)
        version = definition.get("AppVersion", "")
        updated = definition.get("Updated", "")
        footer = W.QLabel(f"{definition['Title']} v{version} ({updated})" if version else definition["Title"])
        footer.setObjectName("labkitAppFooter")
        footer.setFixedHeight(22)
        footer.setContentsMargins(inset, 2, rail_end, 2)
        footer.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
        footer.setFont(workbench_font(12))
        vertical.addWidget(footer)
        self.status = W.QLabel()
        self.status.setTextFormat(C.Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
        self.status.hide()
        layout.addWidget(self.status)
        self.install_tools()
        G.QShortcut(G.QKeySequence.StandardKey.Close, self, self.request_close)
        self.cancel_close_shortcut = G.QShortcut(G.QKeySequence("Escape"), self, self.cancel_close)
        self.cancel_close_shortcut.setEnabled(False)
        self.sync()
        if self.prepare_view:
            self.apply_view(self.prepare_view(self, self.state))
        _, _, width, height = policy.get("InitialFigurePosition", (0, 0, 1440, 900))
        self.resize(width, height)
        if has_workspace:
            splitter.setSizes([initial_rail, width - initial_rail - splitter.handleWidth()])

    def set_status(self, message):
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def use_appearance(self, appearance):
        palette = W.QStyleFactory.create("Fusion").standardPalette()
        roles = G.QPalette.ColorRole
        for role, key in ((roles.Window, "Surface"), (roles.Base, "Surface"),
                          (roles.AlternateBase, "Background"), (roles.Button, "Paper"),
                          (roles.Text, "Text"), (roles.WindowText, "Text"),
                          (roles.ButtonText, "Text"), (roles.Highlight, "Primary"),
                          (roles.HighlightedText, "OnPrimary"), (roles.ToolTipBase, "Paper"),
                          (roles.ToolTipText, "Text"), (roles.PlaceholderText, "Muted"), (roles.Mid, "Line")):
            palette.setColor(role, G.QColor.fromRgbF(*appearance[key]))
        for role in (roles.Text, roles.WindowText, roles.ButtonText):
            palette.setColor(G.QPalette.ColorGroup.Disabled, role, G.QColor("#a7b0b9"))
        palette.setColor(G.QPalette.ColorGroup.Disabled, roles.Highlight, G.QColor.fromRgbF(*appearance["Line"]))
        palette.setColor(G.QPalette.ColorGroup.Inactive, roles.Highlight, G.QColor("#d2d2d2"))
        palette.setColor(G.QPalette.ColorGroup.Inactive, roles.HighlightedText, G.QColor.fromRgbF(*appearance["Text"]))
        # Qt gives reparented controls and menus the application defaults.
        application = W.QApplication.instance()
        application.setPalette(palette)
        font = workbench_font()
        if application.font() != font:
            application.setFont(font)
        self.setAutoFillBackground(True)
        self.setPalette(palette)
        colors = {key: G.QColor.fromRgbF(*value).name() for key, value in appearance.items()}
        self.setStyleSheet(f"""
            QPushButton {{
                background: {colors['Paper']}; color: {colors['Text']};
                border: 1px solid #98a9bf; border-radius: 8px; padding: 2px 4px;
            }}
            QPushButton:hover:enabled, QPushButton:focus:enabled {{ border-color: {colors['Primary']}; }}
            QPushButton:pressed:enabled {{ background: {colors['Line']}; }}
            QPushButton:disabled {{ color: #a7b0b9; border-color: #c4c9ce; }}
            QLineEdit, QDoubleSpinBox, QPlainTextEdit, QListWidget {{
                background: {colors['Surface']}; border: 1px solid #98a9bf; border-radius: 6px;
            }}
            QLineEdit, QDoubleSpinBox {{ padding: 2px 5px; }}
            QDoubleSpinBox {{ padding-right: 0; }}
            QDoubleSpinBox:disabled {{
                background: #f8fafc; border-color: #d2d3d5; color: #a7b0b9;
            }}
            WorkbenchChoice {{
                background: {colors['Surface']}; color: {colors['Text']};
                border: 1px solid #98a9bf; border-radius: 8px; padding: 2px 6px;
            }}
            WorkbenchChoice:focus {{ border-color: {colors['Primary']}; }}
            WorkbenchChoice:disabled {{ color: #aeb5bc; border-color: #c8c8c8; }}
            QWidget#workbenchWorkspace QLabel:disabled {{ color: #aeb5bc; }}
            QWidget#workbenchControlPane WorkbenchChoice:disabled {{
                background: #f8fafc; color: #a7b0b9; border-color: #c4c9ce;
            }}
            WorkbenchChoice::drop-down {{ subcontrol-origin: padding; width: 20px; border: 0; }}
            WorkbenchChoice::down-arrow {{ width: 0; height: 0; }}
            QLineEdit:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{ border-color: {colors['Primary']}; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
            QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0; }}
            QScrollBar::handle {{ background: #bcbcbc; border-radius: 4px; min-width: 18px; min-height: 18px; }}
            QScrollBar::handle:hover {{ background: #9e9e9e; }}
            QWidget#workbenchControlPane QScrollBar:vertical {{ width: 15px; }}
            QWidget#workbenchControlPane QScrollBar::handle:vertical {{ margin-right: 7px; }}
            QWidget#workbenchControlPane QScrollBar#workbenchControlScroll::handle:vertical {{
                margin-left: 4px; margin-right: 3px;
            }}
            PlotOptions QScrollBar:vertical {{ width: 16px; }}
            PlotOptions QScrollBar::handle:vertical {{ margin-left: 4px; margin-right: 4px; }}
            QTableWidget QScrollBar:vertical {{ width: 15px; margin-top: {WorkbenchTable.HEADER_HEIGHT}px; }}
            QTableWidget QScrollBar::handle:vertical {{ margin-left: 4px; margin-right: 3px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
            QSlider::groove:horizontal {{ height: 5px; border: 0; background: #bfbfbf; }}
            QSlider::handle:horizontal {{
                width: 14px; margin: -4px 0; border: 1px solid #9fa4a8; border-radius: 2px;
                background: {colors['Surface']};
            }}
            QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{ border-color: {colors['Primary']}; }}
            QSlider::handle:horizontal:disabled {{ background: {colors['Background']}; border-color: #c4c9ce; }}
            QPushButton[role="header-action"]:enabled {{
                background: {colors['Primary']}; color: {colors['OnPrimary']};
                border-color: {colors['Primary']}; font-weight: bold;
            }}
            QPushButton[role="header-action"]:disabled {{
                background: #aac3dc; color: {colors['OnPrimary']}; border-color: #aac3dc; font-weight: bold;
            }}
            QWidget[role="control-navigation"] QPushButton,
            QWidget[role="workspace-navigation"] QPushButton {{
                background: {colors['Surface']}; color: {colors['Muted']};
                border: 1px solid #a4b3c6; border-radius: 8px;
            }}
            QWidget[role="control-navigation"] QPushButton:checked,
            QWidget[role="workspace-navigation"] QPushButton:checked {{
                background: {colors['Selected']}; color: {colors['Primary']}; border-color: {colors['Primary']};
            }}
            QTabWidget::pane {{ border: 0; }}
            QSplitter::handle:horizontal {{ background: {colors['Background']}; border: 0; }}
            QSplitter::handle:vertical {{ border: 0; }}
        """)

    def install_tools(self):
        menu = W.QMenu(self.tools_button)
        menu.addAction("Copy Main Plots", self.copy_plots)
        menu.addAction("Copy Current Interface", lambda: W.QApplication.clipboard().setPixmap(self.grab()))
        menu.addSeparator()
        menu.addMenu("Diagnostics").addAction("Open Session Log...", self.open_session_log)
        self.tools_button.setMenu(menu)

    def open_session_log(self):
        if self.log_viewer is None:
            self.log_viewer = SessionLogViewer(self)
            self.log_viewer.finished.connect(self._forget_log_viewer)
        else:
            self.log_viewer.refresh()
        if os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
            self.log_viewer.show()
            self.log_viewer.raise_()
            self.log_viewer.activateWindow()
        return self.log_viewer

    def _forget_log_viewer(self):
        self.log_viewer = None

    def prepare_auxiliary_plot(self, node, source, render, value):
        target = node["Id"]
        request = int(value["WindowRequest"])
        previous, dialog = self.auxiliary_plots.get(target, (0, None))

        def close():
            self.auxiliary_plots.pop(target, None)
            if dialog is not None:
                dialog.close()

        if request == 0:
            return close
        if dialog is None and request == previous:
            return lambda: None

        opened = dialog is None
        if opened:
            # Keep a new window unattached and hidden until the complete
            # snapshot commits. A rejected presentation owns no new window.
            dialog = W.QDialog()
            dialog.setFont(self.font())
            palette = self.palette()
            palette.setColor(G.QPalette.ColorRole.Window, G.QColor("#f2f2f2"))
            palette.setColor(G.QPalette.ColorRole.Text, G.QColor("#212121"))
            dialog.setPalette(palette)
            dialog.setProperty("auxiliaryPlot", True)
            dialog.setObjectName("labkitPlotWindow." + target)
            dialog.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.resize(1100, 760)
            layout = W.QGridLayout(dialog)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(8)
            axes = create_plot_axes(node, self.open_plot_in_studio,
                                    self.interaction_entries.get("runtime.adjustPlotStyle"), auxiliary=True)
            columns = min(2, len(axes))
            for index, axis in enumerate(axes.values()):
                layout.addWidget(axis, index // columns, index % columns)
            layout.setGeometry(dialog.rect())
        apply = render(dialog, value["Model"], value["ViewRevision"])
        if not callable(apply):
            raise Unsupported(f"Auxiliary plot renderer did not prepare an update: {target}")

        def remember_close():
            current = self.auxiliary_plots.get(target)
            if current is not None and current[1] is dialog:
                self.auxiliary_plots[target] = (current[0], None)

        def commit():
            if opened:
                dialog.setParent(self, C.Qt.WindowType.Dialog)
                dialog.finished.connect(remember_close)
            title = source.findChild(W.QLabel, target + "_title")
            dialog.setWindowTitle(title.text() if title is not None and title.text() else self.display_name)
            apply()
            self.auxiliary_plots[target] = (request, dialog)
            if request != previous and os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
                dialog.show()
                dialog.raise_()
                dialog.activateWindow()

        return commit

    def workspace_axes(self):
        workspace = self.findChild(W.QWidget, "workbenchWorkspace") or self
        return [axis for axis in workspace.findChildren(Axis) if axis.window() is self]

    def copy_plots(self):
        axes = [axis for axis in self.workspace_axes() if axis.isVisibleTo(self)]
        if not axes:
            self.set_status("The current workspace page has no plots.")
            return
        panels = [(axis, C.QRectF(C.QRect(axis.mapTo(self, C.QPoint()), axis.size()))) for axis in axes]
        W.QApplication.clipboard().setImage(plot_image(panels, 150))

    def copy_selected_plots(self):
        axes = self.workspace_axes()
        if not axes:
            return
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Copy Selected Plots")
        dialog.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = W.QVBoxLayout(dialog)
        layout.addWidget(W.QLabel("Select plots to copy together in a grid."))
        choices = W.QListWidget()
        choices.setSelectionMode(W.QAbstractItemView.SelectionMode.ExtendedSelection)
        layout.addWidget(choices)
        for axis in axes:
            owner = axis.parentWidget()
            while owner is not None:
                node = self.nodes.get(owner.objectName())
                if node and node["Kind"] == "workspacePage":
                    break
                owner = owner.parentWidget()
            title = node["Configuration"]["Title"] if owner is not None else "Workspace"
            item = W.QListWidgetItem(f"{title} — {axis.title}")
            choices.addItem(item)
            item.setSelected(axis.isVisibleTo(self))
        if not choices.selectedItems():
            choices.item(0).setSelected(True)
        buttons = W.QDialogButtonBox(
            W.QDialogButtonBox.StandardButton.Ok | W.QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        accept = buttons.button(W.QDialogButtonBox.StandardButton.Ok)
        choices.itemSelectionChanged.connect(lambda: accept.setEnabled(bool(choices.selectedItems())))

        def copy_selection():
            selected = [axes[row] for row in sorted(index.row() for index in choices.selectedIndexes())]
            if not selected:
                return
            columns = ceil(len(selected) ** .5)
            panels = [(axis, C.QRectF(index % columns * 500, index // columns * 350, 500, 350))
                      for index, axis in enumerate(selected)]
            W.QApplication.clipboard().setImage(plot_image(panels, 150))
            dialog.accept()

        buttons.accepted.connect(copy_selection)
        buttons.rejected.connect(dialog.reject)
        dialog.resize(440, 385)
        if os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
            dialog.open()
        return dialog

    @property
    def project(self):
        return self.state["project"]

    def container(self, node, widget):
        config = node["Configuration"]
        direction = config.get("Layout", "vertical")
        children = node["ChildIds"]
        declared = [self.nodes[child] for child in children]
        buttons_only = bool(declared) and all(child["Kind"] == "button" for child in declared)
        actions = buttons_only and direction in ("auto", "horizontal") and not config.get("ColumnWidths")
        spacing = self.layout_policy.get("ContentSpacing", 8)
        if actions:
            layout = W.QGridLayout(widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(spacing)
            columns = 1 if any(len(child["Configuration"]["Label"]) > 17 for child in declared) else min(2, len(children))
            for column in range(columns):
                layout.setColumnStretch(column, 1)
            for index, child in enumerate(children):
                row, column = divmod(index, columns)
                span = columns if index == len(children) - 1 and column == 0 else 1
                layout.addWidget(self.build(child), row, column, 1, span)
            return layout
        layout = W.QHBoxLayout(widget) if direction == "horizontal" else W.QVBoxLayout(widget)
        layout.setSpacing(spacing)
        table_stack = (direction != "horizontal" and node["Kind"] == "workspacePage"
                       and len(declared) > 1 and all(child["Kind"] == "dataTable" for child in declared))
        if table_stack:
            # The native grid distributes the last pixel upward from its bottom edge.
            layout.setDirection(W.QBoxLayout.Direction.BottomToTop)
        owner = self.parents.get(node["Id"])
        row_inset = self.layout_policy.get("WorkspaceGroupVerticalInset", 4)
        if node["Kind"] == "group":
            workspace_row = (direction == "horizontal" and owner and owner["Kind"] == "workspacePage"
                             and not self.grows(node["Id"]))
            if workspace_row:
                layout.setContentsMargins(0, row_inset, 0, row_inset)
                layout.setSpacing(self.layout_policy.get("ButtonGap", 8))
            else:
                layout.setContentsMargins(0, 0, 0, 0)
        else:
            left, bottom, right, top = self.layout_policy.get("ContentPadding", (8, 8, 8, 8))
            layout.setContentsMargins(left, top, right, bottom)
        widths = config.get("ColumnWidths") or [None] * len(children)
        for child, width in zip(children, widths, strict=True):
            component = self.build(child)
            table_row = direction != "horizontal" and node["Kind"] != "workspacePage" and len(children) > 1 and (
                self.nodes[child]["Kind"] == "dataTable")
            if table_row:
                component.setFixedHeight(self.layout_policy.get("TableHeight", 202))
                layout.addWidget(component)
            elif direction != "horizontal" and self.grows(child):
                weight = 1
                if node["Kind"] == "workspacePage" and config["Heading"] and len(children) > 1:
                    plot = self.nodes[child]
                    single_axis = plot["Kind"] == "plotArea" and plot["Configuration"]["Layout"] == "single"
                    weight = 128 if single_axis else 100
                if table_stack:
                    layout.insertWidget(0, component, weight)
                else:
                    layout.addWidget(component, weight)
            else:
                add_layout_column(layout, component, width)
        return layout

    def grows(self, node_id):
        node = self.nodes[node_id]
        if node["Kind"] == "fileList":
            config = node["Configuration"]
            maximum = config["MaxFiles"]
            is_collection = config["SelectionMode"] == "multiple" or isinstance(maximum, (int, float)) and maximum > 1
            return is_collection and self.file_collection_fills_tab(node_id)
        return node["Kind"] in ("plotArea", "dataTable", "workspace") or any(
            self.grows(child) for child in node["ChildIds"])

    def file_collection_fills_tab(self, node_id):
        parent = self.parents.get(node_id)
        while parent and len(parent["ChildIds"]) == 1:
            if parent["Kind"] == "tab":
                return True
            if parent["Kind"] != "section":
                return False
            parent = self.parents.get(parent["Id"])
        return False

    def build_control_page(self, node):
        page = W.QWidget()
        layout = W.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        children = [self.build(child) for child in node["ChildIds"]]
        if len(children) == 1:
            grows = self.grows(node["ChildIds"][0])
            alignment = C.Qt.AlignmentFlag(0) if grows else C.Qt.AlignmentFlag.AlignTop
            layout.addWidget(children[0], int(grows), alignment)
            return page
        if children:
            divider = ControlSections(children, self.layout_policy)
            divider.setObjectName(node["Id"] + ".sectionSplitter")
            self.control_sections.append(divider)
            layout.addWidget(divider)
            layout.addStretch()
        return page

    def build_status_panel(self, node):
        node_id = node["Id"]
        config = node["Configuration"]
        lines = config["Text"]
        text = "\n".join(lines) if isinstance(lines, list) else lines
        title = config["Title"]
        presentation = config["Presentation"]
        if presentation == "note":
            note = W.QLabel(text)
            note.setTextFormat(C.Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            font = note.font()
            font.setPixelSize(12)
            note.setFont(font)
            note.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
            note.setFixedHeight(18 * config["Lines"] + 4)
            return note

        panel = W.QWidget()
        layout = W.QVBoxLayout(panel)
        heading = W.QLabel(title)
        heading.setObjectName(node_id + ".heading")
        heading.setTextFormat(C.Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        if presentation == "label":
            panel.setAutoFillBackground(True)
            panel.setBackgroundRole(G.QPalette.ColorRole.AlternateBase)
            layout.setContentsMargins(8, 3, 8, 3)
            layout.setSpacing(0)
            content = W.QLabel(text)
            content.setTextFormat(C.Qt.TextFormat.PlainText)
            content.setWordWrap(True)
            font = content.font()
            font.setPixelSize(16)
            font.setBold(True)
            content.setFont(font)
            heading.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
            caption_font = heading.font()
            caption_font.setPixelSize(12)
            heading.setFont(caption_font)
            layout.addWidget(content, 1)
            heading.setFixedHeight(16)
            layout.addWidget(heading)
            panel.setFixedHeight(25 + 19 * config["Lines"])
        else:
            owner = self.parents.get(node_id)
            if owner and owner["Kind"] == "section":
                owner_title = owner["Configuration"]["Title"]
                if len(owner["ChildIds"]) == 1 and title == "Status":
                    title = owner_title
                elif len(owner["ChildIds"]) > 1 and title == owner_title:
                    title = ""
            left, bottom, right, top = self.layout_policy.get("ReadonlyInset", (4, 3, 4, 3))
            layout.setContentsMargins(left, top, right, bottom)
            layout.setSpacing(4)
            if title not in ("", "Status"):
                heading.setText(title)
                font = heading.font()
                font.setBold(True)
                font.setPixelSize(self.layout_policy.get("ReadonlyFontSize", 12))
                heading.setFont(font)
                heading.setFixedHeight(18)
                layout.addWidget(heading)
            else:
                heading.deleteLater()
            content = ReadonlyField(text, self.layout_policy, max_lines=max(6, config["Lines"]))
            content.setAccessibleName(title if title else "Status")
            layout.addWidget(content)
        content.setObjectName(node_id)
        self.controls[node_id] = content
        return panel

    def build_workspace_page(self, node, widget):
        config = node["Configuration"]
        node_id = node["Id"]
        frame = W.QVBoxLayout(widget)
        inset = self.layout_policy.get("OuterInset", 24)
        frame.setContentsMargins(inset, 12, inset, 12)
        frame.setSpacing(12)
        header = W.QWidget()
        heading = W.QVBoxLayout(header)
        heading.setContentsMargins(0, 0, 0, 0)
        heading.setSpacing(0)

        def label(role, text, height, size):
            item = W.QLabel(text)
            item.setObjectName(node_id + "." + role)
            item.setTextFormat(C.Qt.TextFormat.PlainText)
            item.setFixedHeight(height)
            font = item.font()
            font.setPixelSize(size)
            font.setBold(role == "heading")
            item.setFont(font)
            if role != "heading":
                item.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
            return item

        height = 28 if config["Heading"] else 0
        row = W.QHBoxLayout()
        row.addWidget(label("heading", config["Heading"], height, 20), 1)
        context = label("context", "", height, 12)
        context.setAlignment(C.Qt.AlignmentFlag.AlignRight | C.Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(context)
        self.controls[node_id] = context
        heading.addLayout(row)
        if config["Subtitle"]:
            heading.addWidget(label("subtitle", config["Subtitle"], 18, 12))
        frame.addWidget(header)
        header.setVisible(bool(config["Heading"] or config["Subtitle"]))
        content = W.QWidget()
        layout = self.container(node, content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        frame.addWidget(content, 1)
        if config["Note"]:
            frame.addWidget(label("note", config["Note"], 22, 12))

    def is_control_node(self, node_id):
        while owner := self.parents.get(node_id):
            if owner["Kind"] in ("workspace", "workspacePage"):
                return False
            node_id = owner["Id"]
        return True

    def section_heading(self, node):
        title = node["Configuration"]["Title"]
        label = W.QLabel(title)
        label.setObjectName(node["Id"] + ".heading")
        label.setTextFormat(C.Qt.TextFormat.PlainText)
        in_controls = self.is_control_node(node["Id"])
        label.setWordWrap(not in_controls)
        caption = title == title.upper()
        group = node["Kind"] == "group"
        font = label.font()
        font.setPixelSize(13 if caption or group else 16)
        font.setBold(caption or not group)
        label.setFont(font)
        if in_controls:
            label.setSizePolicy(W.QSizePolicy.Policy.Ignored, label.sizePolicy().verticalPolicy())
            label.setContentsMargins(0, 6 if caption else 4 if group else 8, 0, 0)
            if caption:
                label.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
        return label

    def panel_title(self, node):
        title = node["Configuration"]["Title"]
        owner = self.parents.get(node["Id"])
        if not title and owner and owner["Kind"] == "section":
            return owner["Configuration"]["Title"]
        return title

    def has_plot_options(self, node):
        owner = self.parents.get(node["Id"])
        return (node["Configuration"]["Layout"] == "horizontal"
                and owner is not None and owner["Kind"] == "workspacePage"
                and bool(owner["Configuration"]["Heading"])
                and [self.nodes[child]["Kind"] for child in node["ChildIds"]] == ["plotArea", "section"])

    def build(self, node_id):
        node = self.nodes[node_id]
        config = node["Configuration"]
        kind = node["Kind"]
        match kind:
            case "workspace" if node["PageIds"]:
                widget = W.QTabWidget()
                widget.tabBar().hide()
                widget.setDocumentMode(True)
                for page in node["PageIds"]:
                    widget.addTab(self.build(page), self.nodes[page]["Configuration"]["Title"])
                widget.setCurrentIndex(node["PageIds"].index(node["InitialPage"]))
            case "tab":
                widget = self.build_control_page(node)
            case "workspace":
                widget = W.QWidget()
                widget.setAutoFillBackground(True)
                widget.setBackgroundRole(G.QPalette.ColorRole.AlternateBase)
                self.container(node, widget)
            case "workspacePage":
                widget = W.QWidget()
                if any(config[key] for key in ("Heading", "Subtitle", "Note")):
                    self.build_workspace_page(node, widget)
                else:
                    self.container(node, widget)
            case "statusPanel":
                widget = self.build_status_panel(node)
            case "group" if self.has_plot_options(node):
                plot_id, options_id = node["ChildIds"]
                options = self.build(options_id)
                if not self.grows(options_id):
                    options.layout().addStretch(1)
                widget = PlotOptions(self.build(plot_id), options, config["ColumnWidths"] or ["1x", "1x"],
                                     self.layout_policy)
            case "group":
                widget = W.QWidget()
                if config["Title"]:
                    layout = W.QVBoxLayout(widget)
                    layout.setContentsMargins(0, 0, 0, 0)
                    layout.setSpacing(4)
                    heading = self.section_heading(node)
                    in_controls = self.is_control_node(node_id)
                    if in_controls or not self.grows(node_id):
                        heading.setFixedHeight(24)
                        if config["Layout"] in ("vertical", "auto"):
                            spacing = self.layout_policy.get("ContentSpacing", 8)
                            chrome = self.layout_policy.get("SectionChromeHeight", 44)
                            left, _, right, _ = self.layout_policy.get("ContentPadding", (8, 8, 8, 8))
                            if in_controls:
                                left = right = 0
                            layout.setSpacing(spacing)
                            layout.setContentsMargins(left, 0, right, max(0, chrome - heading.height() - spacing))
                    layout.addWidget(heading)
                    content = W.QWidget()
                    layout.addWidget(content, 1)
                    self.container(node, content)
                else:
                    self.container(node, widget)
            case "section":
                widget = W.QWidget()
                layout = self.container(node, widget)
                left, bottom, right, top = self.layout_policy.get("ContentPadding", (8, 8, 8, 8))
                children = node["ChildIds"]
                child_owns_heading = len(children) == 1 and self.nodes[children[0]]["Kind"] in (
                    "plotArea", "dataTable", "statusPanel", "fileList")
                if len(children) > 1:
                    first = self.nodes[children[0]]
                    child_owns_heading = (first["Kind"] == "fileList"
                                          and first["Configuration"]["Label"] == config["Title"])
                has_heading = bool(config["Title"]) and not child_owns_heading
                if self.is_control_node(node_id):
                    left = right = 0
                    if has_heading:
                        top = 0
                        chrome = self.layout_policy.get("SectionChromeHeight", 44)
                        bottom = max(bottom, chrome - 24 - layout.spacing())
                layout.setContentsMargins(left, top, right, bottom)
                if has_heading:
                    heading = self.section_heading(node)
                    heading.setFixedHeight(24)
                    layout.insertWidget(0, heading)
            case "plotArea":
                if config["Layout"] not in ("single", "stack", "pair"):
                    raise Unsupported(f"Plot layout: {config['Layout']}")
                widget = W.QWidget()
                widget.setAutoFillBackground(True)
                widget.setBackgroundRole(G.QPalette.ColorRole.Base)
                view_modes = config.get("ViewModes", [])
                axes_layout_type = W.QHBoxLayout if config["Layout"] == "pair" else W.QVBoxLayout
                layout = W.QVBoxLayout(widget)
                layout.setContentsMargins(2, 2, 2, 2)
                layout.setSpacing(2)
                title = W.QLabel(self.panel_title(node))
                title.setObjectName(node_id + "_title")
                title.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
                title.setFixedHeight(18)
                title.setAlignment(C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignTop)
                title.setTextFormat(C.Qt.TextFormat.PlainText)
                title.setStyleSheet("border: 0; border-bottom: 1px solid #7d7d7d;")
                title.setVisible(bool(title.text()))
                layout.addWidget(title)
                if view_modes:
                    modes = [view_modes] if isinstance(view_modes, str) else view_modes
                    selector = PlotModes(modes, self.layout_policy, partial(self.activate_plot_mode, node))
                    selector.setObjectName(node_id + "_viewMode")
                    self.controls[node_id] = selector
                    layout.addWidget(selector)
                axes_host = W.QWidget()
                if config["Layout"] == "pair":
                    axes_host.setAutoFillBackground(True)
                    axes_host.setBackgroundRole(G.QPalette.ColorRole.AlternateBase)
                axes_layout = axes_layout_type(axes_host)
                axes_layout.setContentsMargins(0, 0, 0, 0)
                axes_layout.setSpacing(12 if config["Layout"] == "pair" else 2)
                layout.addWidget(axes_host, 1)
                axes = create_plot_axes(node, self.open_plot_in_studio,
                                        self.interaction_entries.get("runtime.adjustPlotStyle"))
                widths = (config.get("ColumnWidths") if config["Layout"] == "pair" else None) or [None] * len(axes)
                weights = config.get("RowWeights") or [1] * len(axes)
                for axis, width, weight in zip(axes.values(), widths, weights, strict=True):
                    if config["Layout"] == "stack":
                        # Native axes share the pane height. The hidden page
                        # with the most axes must not set the window minimum.
                        axis.setMinimumHeight(0)
                        axes_layout.addWidget(axis, int(weight))
                        continue
                    if config["Layout"] == "pair":
                        axis.setAutoFillBackground(True)
                        axis.setBackgroundRole(G.QPalette.ColorRole.Base)
                        if width in (None, "1x"):
                            axis.setMinimumWidth(0)
                    add_layout_column(axes_layout, axis, width)
                for interaction in config.get("Interactions", []):
                    settings = interaction["Configuration"]
                    callback = partial(self.commit_interaction, interaction)
                    kind = interaction["Kind"]
                    if kind == "pairedAnchors":
                        editor = PairedAnchors(axes, settings, callback)
                    else:
                        axis = axes[settings["Axis"]]
                        factory = {"rectangle": Rectangle, "scaleReference": ScaleReference,
                                   "interval": Interval, "anchorPath": AnchorPath, "pointSlots": PointSlots,
                                   "regionSelection": RegionSelection}[kind]
                        arguments = (self.interaction_entries,) if factory is AnchorPath else ()
                        editor = factory(axis, settings, callback, *arguments)
                        axis.editors.append(editor)
                    self.interactions[interaction["Id"]] = editor
            case "dataTable":
                panel_title = self.panel_title(node)
                sidebar_title = bool(panel_title and self.is_control_node(node_id))
                title_height = 20
                table_height = self.layout_policy.get("TableHeight", 202) - title_height - 16
                widget = WorkbenchTable(table_height if sidebar_title else None)
                font = G.QFont("Helvetica")
                font.setPixelSize(12)
                widget.setFont(font)
                widget.setItemDelegate(TableValueDelegate(widget))
                palette = widget.palette()
                palette.setColor(G.QPalette.ColorRole.Base, G.QColor("#ffffff"))
                palette.setColor(G.QPalette.ColorRole.AlternateBase, G.QColor("#f5f5f5"))
                palette.setColor(G.QPalette.ColorRole.Text, G.QColor("#212121"))
                palette.setColor(G.QPalette.ColorGroup.Inactive, G.QPalette.ColorRole.HighlightedText,
                                 G.QColor("#212121"))
                palette.setColor(G.QPalette.ColorGroup.Disabled, G.QPalette.ColorRole.Text,
                                 G.QColor("#a4afbb"))
                widget.setPalette(palette)
                widget.setAlternatingRowColors(True)
                widget.setStyleSheet("""
                    QTableWidget { gridline-color: #7d7d7d; border: 1px solid #7d7d7d; }
                    QHeaderView::section, QTableCornerButton::section {
                        background: #f5f5f5;
                        border: 0;
                        color: #212121;
                        border-right: 1px solid #7d7d7d;
                        border-bottom: 1px solid #7d7d7d;
                        padding-left: 4px;
                    }
                    QHeaderView::section:checked { background: #d2d2d2; }
                    QTableWidget:disabled { gridline-color: #c4c9ce; border-color: #c4c9ce; }
                    QHeaderView::section:disabled { color: #a4afbb; border-color: #c4c9ce; }
                """)
                header = widget.horizontalHeader()
                header.setDefaultAlignment(C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignVCenter)
                header.setFixedHeight(WorkbenchTable.HEADER_HEIGHT)
                font.setBold(True)
                header.setFont(font)
                row_header = widget.verticalHeader()
                row_header.setFont(font)
                row_header.setDefaultAlignment(C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignVCenter)
                row_header.setMinimumWidth(40)
                columns = config["Columns"]
                if isinstance(columns, str):
                    columns = [columns]
                widget.setColumnCount(len(columns))
                widget.setHorizontalHeaderLabels(columns)
                row_names = config["RowNames"]
                widget.labkit_table_row_names = [row_names] if isinstance(row_names, str) else row_names
                row_header.setVisible(bool(widget.labkit_table_row_names))
                signals = {signal["Signal"] for signal in node["Signals"]}
                if "cellEdited" in signals:
                    widget.itemChanged.connect(partial(self.edit_table_cell, node, widget))
                else:
                    widget.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
                if "cellSelectionChanged" in signals:
                    widget.itemSelectionChanged.connect(
                        lambda table=widget: self.commit(node, "cellSelectionChanged", table_cell_selection(
                            np.array(sorted((i.row() + 1, i.column() + 1)
                                            for i in table.selectedIndexes())).reshape(-1, 2))))
                if panel_title:
                    table = widget
                    self.controls[node_id] = table
                    table.setObjectName(node_id)
                    widget = W.QWidget()
                    layout = W.QVBoxLayout(widget)
                    widget.setAutoFillBackground(True)
                    palette = widget.palette()
                    palette.setColor(G.QPalette.ColorRole.Window, G.QColor("#f5f5f5"))
                    widget.setPalette(palette)
                    caption_inset = 8 if sidebar_title else 0
                    layout.setContentsMargins(caption_inset, 0, caption_inset, caption_inset)
                    layout.setSpacing(8 if sidebar_title else 0)
                    title = W.QLabel(panel_title)
                    title.setObjectName(node_id + "_title")
                    title.setFixedHeight(title_height)
                    title.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
                    layout.addWidget(title)
                    if sidebar_title:
                        layout.addWidget(table, 1)
                    else:
                        title.setStyleSheet("color: #212121; padding-left: 2px; border: 0; border-bottom: 1px solid #7d7d7d;")
                        table_inset = W.QVBoxLayout()
                        table_inset.setContentsMargins(8, 8, 8, 8)
                        table_inset.addWidget(table)
                        layout.addLayout(table_inset, 1)
            case "fileList":
                widget = self.build_file_panel(node)
            case "button":
                widget = RailButton(config["Label"].replace("&", "&&"))
                widget.setMinimumHeight(self.layout_policy.get("ButtonHeight", 48))
                widget.setToolTip(config["Tooltip"])
                widget.clicked.connect(lambda: self.commit(node, "pressed", None))
            case "field" | "rangeField" | "slider":
                widget = self.field(node)
            case _:
                raise Unsupported(f"Unsupported layout kind: {kind} ({node_id})")
        widget.setObjectName(node_id)
        widget.setEnabled(config.get("Enabled", True))
        return widget

    def build_file_panel(self, node):
        config = node["Configuration"]
        node_id = node["Id"]
        compact = config["SelectionMode"] == "single" and config["MaxFiles"] == 1
        panel = W.QWidget()
        layout = W.QVBoxLayout(panel)
        inset = 2 if compact else 4
        layout.setContentsMargins(0, inset, 0, inset)
        layout.setSpacing(4 if compact else 5)
        label = W.QLabel(config["Label"])
        label.setFixedHeight(22 if compact else 24)
        font = label.font()
        font.setBold(True)
        font.setPixelSize(14 if compact else 16)
        label.setFont(font)
        header = W.QHBoxLayout()
        header.addWidget(label, 1)
        layout.addLayout(header)
        button_height = self.layout_policy.get("ButtonHeight", 48)

        def action(key):
            button = RailButton(config[key].replace("&", "&&"), allow_wrap=True)
            button.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
            button.setObjectName(f"{node_id}_{key}")
            button.setMinimumHeight(button_height)
            button.clicked.connect(lambda: self.change_sources(node_id, key))
            return button

        source_actions = layout
        if not compact:
            source_actions = W.QVBoxLayout()
            source_actions.setSpacing(self.layout_policy.get("ButtonGap", 8))
            layout.addLayout(source_actions)
        if config["ChooseLabel"]:
            choose = action("ChooseLabel")
            choose.setToolTip(config["ChooseTooltip"])
            source_actions.addWidget(choose)
        listing = W.QListWidget()
        listing.setObjectName(node_id + "_list")
        listing.setStyleSheet("""
            QListWidget::item { min-height: 44px; padding-left: 3px; }
            QListWidget::item:!selected { color: #212121; }
            QListWidget::item:selected:!active { background: #bfbfbf; color: #212121; }
        """)
        modes = W.QAbstractItemView.SelectionMode
        multiple = config["SelectionMode"] == "multiple"
        listing.setSelectionMode(modes.ExtendedSelection if multiple else modes.SingleSelection)
        if self.manage_sources and (config["SelectionBind"] or node["Signals"]):
            listing.itemSelectionChanged.connect(
                lambda: self.commit(node, "listSelectionChanged", list_selection(
                    Indices=sorted(index.row() + 1 for index in listing.selectedIndexes()))))
        status = ReadonlyField(config["EmptyText"] if compact else "", self.layout_policy)
        status.setObjectName(f"{node_id}_status")
        status.setAccessibleName(config["Label"])
        if compact:
            panel.setFixedHeight(self.layout_policy.get("CompactFileHeight", 134))
            listing.setParent(panel)
            listing.hide()
        else:
            fills_tab = self.grows(node_id)
            panel.setProperty("fillsTab", fills_tab)
            set_height = panel.setMinimumHeight if fills_tab else panel.setFixedHeight
            set_height(self.layout_policy.get("EmptyFileListHeight", 194))
            status.setFixedHeight(64)
            folders = W.QHBoxLayout()
            folders.setSpacing(self.layout_policy.get("ButtonGap", 8))
            for key in ("FolderLabel", "RecursiveFolderLabel"):
                if config[key]:
                    folders.addWidget(action(key))
            if folders.count():
                source_actions.addLayout(folders)
            empty = W.QLabel(config["EmptyText"])
            empty.setObjectName(node_id + "_empty")
            empty.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setMinimumHeight(30)
            layout.addWidget(empty, 1)
            listing.setMinimumHeight(24)
            listing.setSizePolicy(W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Ignored)
            layout.addWidget(listing, 1)
            listing.hide()
            selection = W.QWidget()
            selection.setObjectName(node_id + "_selectionActions")
            row = W.QHBoxLayout(selection)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(self.layout_policy.get("ButtonGap", 8))
            if multiple:
                select_all = RailButton("Select all")
                select_all.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
                select_all.setObjectName(node_id + "_SelectAll")
                select_all.setMinimumHeight(button_height)
                select_all.clicked.connect(listing.selectAll)
                row.addWidget(select_all, 5)
            else:
                count = W.QLabel()
                count.setObjectName(node_id + "_count")
                font = count.font()
                font.setBold(True)
                count.setFont(font)
                count.setVisible(config["ShowStatus"])
                row.addWidget(count, 5)
            for key, weight in (("RemoveLabel", 7), ("ClearLabel", 5)):
                if config[key]:
                    row.addWidget(action(key), weight)
            layout.addWidget(selection)
            selection.hide()
            status.hide()
        layout.addWidget(status, int(compact))
        toggle = W.QPushButton("Preview")
        toggle.setObjectName(node_id + "_preview")
        toggle.setCheckable(True)
        toggle.hide()
        header.addWidget(toggle)
        preview = W.QPushButton()
        preview.setObjectName(node_id + "_thumbnail")
        preview.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Ignored)
        layout.insertWidget(layout.indexOf(status) if compact else layout.indexOf(listing), preview, 1)
        preview.hide()

        def refresh_preview():
            loaded = listing.count() > 0
            toggle.setVisible(loaded)
            active = loaded and toggle.isChecked()
            toggle.setText(("Name" if compact else "List") if active else "Preview")
            listing.setVisible(loaded and not active and not compact)
            if compact:
                status.setVisible(not active)
            preview.setVisible(active)
            preview.setIcon(G.QIcon())
            if not active:
                return
            row = min((index.row() for index in listing.selectedIndexes()), default=0)
            role = C.Qt.ItemDataRole.UserRole
            path = Path(listing.item(row).data(role))
            detail, image = _file_preview(path)
            lines = [path.name if len(path.name) <= 25 else path.name[:13]+"…"+path.name[-10:], detail]
            prefix = path.stem.rstrip("0123456789")
            if prefix != path.stem:
                paths = (Path(listing.item(i).data(role)) for i in range(listing.count()))
                count = sum(p.suffix.lower() == path.suffix.lower() and p.stem.rstrip("0123456789") == prefix for p in paths)
                if count > 1:
                    lines.append(f"Similar names · {count}")
            preview.setToolTip(str(path) + "\n" + detail)
            preview.setText("\n".join(lines).replace("&", "&&"))
            if image is not None:
                preview.setIconSize(image.size())
                preview.setIcon(G.QIcon(G.QPixmap.fromImage(image)))

        listing.refresh_preview = refresh_preview
        toggle.toggled.connect(refresh_preview)
        preview.clicked.connect(toggle.click)
        return panel

    def change_sources(self, node_id, action):
        node = self.nodes[node_id]
        config = node["Configuration"]
        if self.manage_sources:
            if self.file_panels:
                current = self.file_panels.paths(self.state, node)
            else:
                parent, leaf = binding(self.state, config["Bind"])
                current = parent[leaf]
            removed = set()
            if action == "ChooseLabel" and (self.source_picker is not None or self.file_panels):
                picked = self.file_panels.pick(self, node) if self.file_panels else self.source_picker()
                if not picked:
                    return
                paths = (current + list(picked) if not self.file_panels or config["SelectionMode"] == "multiple"
                         else list(picked))
                if not self.file_panels and not config["AllowDuplicatePaths"]:
                    paths = list(dict.fromkeys(paths))
            elif action in ("FolderLabel", "RecursiveFolderLabel") and self.file_panels:
                try:
                    picked = self.file_panels.pick_folder(node, action == "RecursiveFolderLabel")
                except (ValueError, OSError, MatlabUnsupported) as exc:
                    self.set_status(str(exc))
                    return
                if picked is None:
                    return
                paths = current + picked
            elif action == "ClearLabel":
                paths = []
            elif action == "RemoveLabel":
                if config["SelectionBind"]:
                    selection, key = binding(self.state, config["SelectionBind"])
                    removed = set(selection[key]["Indices"])
                else:
                    listing = self.findChild(W.QListWidget, node_id + "_list")
                    removed = {index.row() + 1 for index in listing.selectedIndexes()}
                paths = [path for i, path in enumerate(current, 1) if i not in removed]
            else:
                self.set_status(f"Source action is not linked: {action}")
                return
            if paths != current or (self.file_panels and action in ("FolderLabel", "RecursiveFolderLabel")):
                self.commit(node, "sourcesChanged", (paths, action, removed) if self.file_panels else paths)
            return
        if self.source_picker is None or action != "ChooseLabel":
            reference = config["PathFilter"]
            self.set_status(f"Source workflow requires {reference['symbol']} ({reference['file']})")
            return
        paths = self.source_picker()
        if paths:
            self.commit(node, "sourcesChanged", paths)

    def field(self, node):
        config = node["Configuration"]
        wrapper = W.QWidget()
        policy = self.layout_policy
        field_height = policy.get("FieldHeight", 48)
        slider_height = policy.get("SliderHeight", 48)
        slider = node["Kind"] == "slider"
        slider_entry = slider and config["ShowValue"]
        label_on_top = config.get("LabelPosition") == "top" and not slider_entry
        if slider_entry:
            tracks = W.QVBoxLayout(wrapper)
            tracks.setContentsMargins(0, 0, 0, 0)
            tracks.setSpacing(4)
            row = W.QHBoxLayout()
            tracks.addLayout(row)
        else:
            row = W.QVBoxLayout(wrapper) if label_on_top else W.QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        kind = config.get("Kind", node["Kind"])
        caption = W.QLabel(config["Label"])
        caption.setObjectName(node["Id"] + "_label")
        caption.setTextFormat(C.Qt.TextFormat.PlainText)
        caption.setWordWrap(True)
        if (config["Label"] or slider) and kind not in ("rangeField", "logical"):
            row.setSpacing(2 if label_on_top else 8)
            if label_on_top:
                caption.setFixedHeight(22)
            elif not slider_entry:
                # MATLAB uses the compact rail label width on styled form rows.
                caption_width = min(policy.get("FormLabelWidth", 145), policy.get("StyledFormLabelWidth", 112))
                owner = self.parents.get(node["Id"])
                if (owner and owner["Kind"] == "group" and owner["Configuration"]["Layout"] == "horizontal"
                        and len(owner["ChildIds"]) > 1):
                    label_units = len(config["Label"].encode("utf-16-le")) // 2
                    minimum = policy.get("InlineFormLabelMinWidth", 44)
                    text_width = policy.get("InlineFormLabelCharacterWidth", 8) * label_units
                    caption_width = min(caption_width, max(minimum, text_width))
                caption.setFixedWidth(caption_width)
            row.addWidget(caption, 1 if slider_entry else 0)
            if slider and not (label_on_top or slider_entry):
                caption.setVisible(bool(config["Label"]))
        commit = partial(self.commit, node, "valueChanged")
        match kind:
            case "choice":
                control = WorkbenchChoice()
                control.view().setStyleSheet("QAbstractItemView::item { min-height: 44px; }")
                control.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                control.setMinimumContentsLength(7)
                choices = config["Choices"]
                control.addItems([choices] if isinstance(choices, str) else choices)
                control.textActivated.connect(lambda text: commit(text))
                def write(value):
                    index = control.findText(value)
                    control.setCurrentIndex(index if index >= 0 else 0)
            case "numeric":
                control = PrecisionInput()
                limits = config["Limits"] or [-1e100, 1e100]
                control.setRange(*limits)
                control.setSingleStep(config["Step"] or 1)
                control.editingFinished.connect(lambda: commit(control.value()))
                write = control.setValue
            case "rangeField":
                control = RangeInput(node["Id"], config["Label"], config["Limits"], config["Value"], commit)
                write = control.set_value
            case "logical":
                control = WrappedCheckBox(config["Label"].replace("&", "&&"))
                control.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.MinimumExpanding)
                control.setToolTip(config["Label"])
                control.clicked.connect(lambda checked: commit(checked))
                write = lambda value: control.setChecked(bool(value))
            case "text":
                control = W.QLineEdit()
                control.editingFinished.connect(lambda: commit(control.text()))
                write = control.setText
            case "readonly":
                control = ReadonlyField(readonly_text(config["Value"]), policy)
                control.setAccessibleName(config["Label"])
                write = lambda value: control.setPlainText(readonly_text(value))
            case "slider":
                bounds = list(config["Limits"])
                control = WorkbenchSlider()
                control.setFixedHeight(slider_height)
                control.setToolTip(config["Label"])
                entry = PrecisionInput(config["ValueDisplayFormat"], stepper=True) if slider_entry else None
                entry_timer = None
                pending_entry = None
                committed_entry = None
                if entry is not None:
                    entry.setObjectName(node["Id"] + "_entry")
                    entry.setToolTip(config["Label"])
                    entry.setFixedWidth(92)
                    entry.setFixedHeight(field_height)
                    entry_timer = C.QTimer(entry)
                    entry_timer.setInterval(200)
                    entry_timer.setSingleShot(True)
                origin = Decimal(0)
                step = Decimal(1)
                steps = positions = 1

                def update_limits(limits):
                    nonlocal origin, step, steps, positions
                    bounds[:] = limits
                    origin = Decimal(str(bounds[0]))
                    span = Decimal(str(bounds[1])) - origin
                    step = Decimal(str(config["Step"])) if config["Step"] else span / 1000
                    steps = round(span / step) if step else 0
                    # Qt stores positions in a signed 32-bit integer. For a
                    # wider domain, sample the declared grid across the range.
                    positions = steps if steps <= 2**31 - 1 else 1_000_000
                    control.setRange(0, positions)
                    if entry is not None:
                        entry.setRange(*bounds)
                        entry.setSingleStep(float(step if config["Step"] else span / 500))

                def value_at(index):
                    grid_index = round(Decimal(index) * steps / positions) if positions else 0
                    value = origin + grid_index * step
                    return min(bounds[1], float(value))

                def index_at(value):
                    offset = Decimal(str(value)) - origin
                    index = round(offset / step * positions / steps) if steps else 0
                    return min(positions, index)

                def write(value):
                    nonlocal committed_entry
                    bounded = min(bounds[1], max(bounds[0], value))
                    if not control.isSliderDown():
                        control.setValue(index_at(bounded))
                    if entry is not None:
                        committed_entry = bounded
                        entry.setValue(bounded)

                def commit_entry(value):
                    if value != committed_entry:
                        commit(value)

                def apply_queued_entry():
                    nonlocal pending_entry
                    if self._closed:
                        pending_entry = None
                        return
                    if self._transition_depth:
                        entry_timer.start()
                        return
                    value, pending_entry = pending_entry, None
                    if value is not None:
                        commit_entry(value)

                def step_entry():
                    nonlocal pending_entry
                    value = entry.value()
                    if entry_timer.isActive():
                        pending_entry = value
                        with C.QSignalBlocker(control):
                            control.setValue(index_at(value))
                    else:
                        commit_entry(value)
                    entry_timer.start()

                def finish_entry():
                    nonlocal pending_entry
                    entry_timer.stop()
                    pending_entry = None
                    commit_entry(entry.value())

                if entry is not None:
                    entry_timer.timeout.connect(apply_queued_entry)
                    entry.stepped.connect(step_entry)
                    entry.editingFinished.connect(finish_entry)

                drag_clock = C.QElapsedTimer()
                committed_drag_index = 0

                def start_drag():
                    nonlocal committed_drag_index, pending_entry
                    if entry_timer is not None:
                        entry_timer.stop()
                        pending_entry = None
                    drag_clock.invalidate()
                    committed_drag_index = control.value()

                def move_drag(index):
                    nonlocal committed_drag_index
                    value = value_at(index)
                    if entry is not None:
                        entry.setValue(value)
                    if config["LiveUpdate"] and index != committed_drag_index and (
                            not drag_clock.isValid() or drag_clock.elapsed() >= 80):
                        if commit(value):
                            committed_drag_index = index
                        drag_clock.start()

                def finish_drag():
                    index = control.sliderPosition()
                    if index != committed_drag_index:
                        commit(value_at(index))
                    elif config["LiveUpdate"]:
                        self.sync()

                def change_value(index):
                    if not control.isSliderDown():
                        commit(value_at(index))

                update_limits(bounds)
                self.sliders[node["Id"]] = (update_limits, write)
                control.sliderPressed.connect(start_drag)
                control.sliderMoved.connect(move_drag)
                control.sliderReleased.connect(finish_drag)
                control.valueChanged.connect(change_value)
                if entry is not None:
                    row.addWidget(entry)
                    tracks.addWidget(control)
            case _:
                raise Unsupported(f"Unsupported field kind: {kind}")
        if kind in ("choice", "numeric", "text"):
            control.setMinimumHeight(field_height)
        if not slider_entry:
            if kind == "readonly":
                left, bottom, right, top = policy.get("ReadonlyInset", (4, 3, 4, 3))
                value_layout = W.QVBoxLayout()
                value_layout.setContentsMargins(left, top, right, bottom)
                value_layout.addWidget(control)
                row.addLayout(value_layout, 1)
            else:
                if kind == "rangeField":
                    wrapper.setMinimumHeight(field_height + 26)
                elif kind != "slider":
                    per_line, max_lines = (32, 3) if kind == "logical" else (30, 2)
                    requested = max(map(len, config["Label"].split("\n")), default=0)
                    lines = min(max_lines, max(1, ceil(requested / per_line)))
                    wrapper.setMinimumHeight(max(field_height, 20 * lines + 6))
                row.addWidget(control, 1)
        self.controls[node["Id"]] = control
        if config["Bind"]:
            binding(self.state, config["Bind"])
            self.writers[config["Bind"]] = (control, write)
        return wrapper

    def activate_plot_mode(self, node, value):
        selector = self.controls[node["Id"]]
        previous = selector.selected
        selector.select(value)
        if previous != value and not self.commit(node, "valueChanged", value):
            selector.select(previous)

    def set_choices(self, node_id, choices):
        control = self.controls[node_id]
        if not isinstance(control, W.QComboBox):
            raise Unsupported(f"Choice update requires a selector: {node_id}")
        with C.QSignalBlocker(control):
            control.clear()
            control.addItems(choices)
        self.sync()

    def sync(self):
        for path, (control, write) in self.writers.items():
            parent, leaf = binding(self.state, path)
            with C.QSignalBlocker(control):
                write(parent[leaf])

    def edit_table_cell(self, node, widget, item):
        flags = C.Qt.ItemFlag
        is_checkbox = bool(item.flags() & flags.ItemIsUserCheckable)
        if not is_checkbox and not item.flags() & flags.ItemIsEditable:
            return
        role = C.Qt.ItemDataRole.UserRole
        row, col = item.row(), item.column()
        edit_source = getattr(widget, "labkit_table_edit_source", None)
        if isinstance(edit_source, Table):
            previous = edit_source[tuple(edit_source)[col]][row]
            if isinstance(previous, np.generic):
                previous = previous.item()
        else:
            previous = item.data(role)
        new = item.checkState() == C.Qt.CheckState.Checked if is_checkbox else item.text()
        with C.QSignalBlocker(widget):
            if is_checkbox:
                item.setCheckState(C.Qt.CheckState.Checked if previous else C.Qt.CheckState.Unchecked)
            else:
                item.setText(str(previous))
        if edit_source is None and isinstance(previous, (int, float)) and not isinstance(previous, bool):
            try:
                new = float(new)
            except ValueError:
                self.set_status("Enter a numeric table value.")
                return
        if previous == new:
            return
        if isinstance(edit_source, Table):
            try:
                previous, new, data = propose_table_edit(edit_source, row, col, new)
            except ValueError as error:
                self.set_status(str(error))
                return
            if previous == new:
                return
        else:
            rows = [[widget.item(r, c).data(role) for c in range(widget.columnCount())]
                    for r in range(widget.rowCount())]
            rows[row][col] = new
            shape = (widget.rowCount(), widget.columnCount())
            data = (Cell((values[0] for values in rows), shape=shape) if shape[1] == 1
                    else CellRows(rows, shape=shape))
        horizontal, vertical = widget.horizontalHeaderItem(col), widget.verticalHeaderItem(row)
        self.commit(node, "cellEdited", {
            "type": "TableCellEdit", "RowIndex": row + 1, "ColumnIndex": col + 1,
            "RowId": vertical.text() if vertical else "", "ColumnId": horizontal.text() if horizontal else "",
            "PreviousValue": previous, "NewValue": new, "Data": data,
        })

    def position_close_prompt(self):
        if self.close_prompt is not None:
            width = min(430, max(160, self.width() - 24))
            height = 156
            x = max(12, (self.width() - width) // 2)
            y = max(12, (self.height() - height) // 2)
            self.close_prompt.setGeometry(x, y, width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_close_prompt()

    def request_close(self):
        if self._closed:
            return
        if self.close_prompt is not None:
            self.confirm_close()
            return
        prompt = W.QFrame(self)
        prompt.setObjectName("labkitAppClosePrompt")
        prompt.setAutoFillBackground(True)
        prompt.setBackgroundRole(G.QPalette.ColorRole.Base)
        prompt.setFrameShape(W.QFrame.Shape.Box)
        grid = W.QGridLayout(prompt)
        grid.setContentsMargins(20, 16, 20, 16)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.setRowStretch(1, 1)
        grid.setColumnStretch(0, 1)
        heading = W.QLabel(f"Close {self.display_name}?")
        heading.setFixedHeight(30)
        font = heading.font()
        font.setBold(True)
        font.setPixelSize(18)
        heading.setFont(font)
        grid.addWidget(heading, 0, 0, 1, 3)
        message = ("An operation is in progress. Closing will end this session."
                   if self._transition_depth else "Choose Cancel to keep this session open.")
        detail = W.QLabel(message)
        detail.setWordWrap(True)
        detail.setForegroundRole(G.QPalette.ColorRole.PlaceholderText)
        grid.addWidget(detail, 1, 0, 1, 3)
        cancel = W.QPushButton("Cancel")
        cancel.setFixedSize(84, 34)
        cancel.clicked.connect(self.cancel_close)
        grid.addWidget(cancel, 2, 1)
        close = W.QPushButton("Close app")
        close.setFixedSize(96, 34)
        close.setProperty("role", "header-action")
        close.clicked.connect(self.confirm_close)
        grid.addWidget(close, 2, 2)
        self.close_prompt = prompt
        self.position_close_prompt()
        self.cancel_close_shortcut.setEnabled(True)
        prompt.show()

    def cancel_close(self):
        if self.close_prompt is not None:
            self.close_prompt.hide()
            self.close_prompt.deleteLater()
            self.close_prompt = None
            self.cancel_close_shortcut.setEnabled(False)

    def confirm_close(self):
        self.cancel_close()
        self.closing_confirmed = True
        self.close()

    def closeEvent(self, event):
        if self.isVisible() and not self.closing_confirmed and self.close_prompt is None:
            event.ignore()
            self.request_close()
            return
        if self._closed:
            super().closeEvent(event)
            return
        self.cancel_close()
        self._closed = True
        self._posted_timer.stop()
        self._posted_events.clear()
        if self.log_viewer is not None:
            self.log_viewer.reject()
        windows = [dialog for _, dialog in self.auxiliary_plots.values() if dialog is not None]
        self.auxiliary_plots.clear()
        for dialog in windows:
            dialog.close()
        if self.close_resources is not None:
            try:
                self.close_resources()
            except ValueError:
                logging.getLogger("labkit.app").exception("App resource cleanup failed")
        super().closeEvent(event)

    @C.Slot(str, object)
    def _retain_posted_event(self, event_id, update):
        if not self._closed:
            self._posted_events[event_id] = update
            self._arm_posted_events()

    def _arm_posted_events(self):
        if self._posted_events and not self._transition_depth and not self._posted_timer.isActive():
            self._posted_timer.start(0)

    def _drain_posted_events(self):
        if self._closed or self._transition_depth:
            return
        pending, self._posted_events = self._posted_events, {}
        self._transition_depth += 1
        try:
            for event_id, update in pending.items():
                if self._closed:
                    break
                try:
                    self._publish_update(update)
                except Exception:
                    logging.getLogger("labkit.app").exception("Posted application event failed: %s", event_id)
        finally:
            self._transition_depth -= 1
            self._arm_posted_events()

    def _publish_update(self, update):
        candidate = checked_state(update(deepcopy(self.state)))
        apply = self.prepare_view(self, candidate) if self.prepare_view else None
        if not self._closed:
            self.publish_state(candidate, apply)

    def start(self, callback, context):
        self._transition_depth += 1
        try:
            self._publish_update(lambda state: callback(state, context))
        finally:
            self._transition_depth -= 1
            self._arm_posted_events()

    def apply_view(self, apply):
        timed = perf_counter() if self.session_log.trace_enabled else None
        if apply:
            apply()
        for divider in self.control_sections:
            divider.refresh_heights()
        if timed is not None:
            self.session_log.record("trace", "presentation.applied", "Applied workbench presentation.",
                                    "presentation", "developer", duration_seconds=perf_counter() - timed)

    def publish_state(self, candidate, apply):
        self.state = candidate
        self.sync()
        self.apply_view(apply)
        self.set_status("")

    def commit_interaction(self, node, event, value):
        if any(signal["Signal"] == event for signal in node["Signals"]):
            self.commit(node, event, value)

    def commit(self, node, event, value):
        candidate = deepcopy(self.state)
        config = node["Configuration"]
        busy_message = config.get("BusyMessage", "") if event == "pressed" and not self._transition_depth else ""
        title = self.windowTitle()
        if busy_message:
            cursor = self.cursor()
            self.setWindowTitle(f"{title} [Working: {busy_message}]")
            self.setCursor(C.Qt.CursorShape.WaitCursor)
            if self.isVisible():
                C.QCoreApplication.sendPostedEvents(self, C.QEvent.Type.UpdateRequest)
        self._transition_depth += 1
        timed = perf_counter() if self.session_log.trace_enabled else None
        try:
            path = config.get("SelectionBind") if event == "listSelectionChanged" else config.get("Bind")
            if self.file_panels and node["Kind"] == "fileList" and event in ("sourcesChanged", "listSelectionChanged"):
                candidate, event, value = self.file_panels.prepare(candidate, node, event, value)
            elif path:
                parent, leaf = binding(candidate, path)
                parent[leaf] = value
            if not self.file_panels and self.manage_sources and event == "sourcesChanged" and config["SelectionBind"]:
                maximum = config["MaxFiles"]
                if isinstance(maximum, (int, float)) and len(value) > maximum:
                    raise Unsupported("File list exceeds its configured capacity")
                selection, key = binding(candidate, config["SelectionBind"])
                count = len(value) if config["SelectionMode"] == "multiple" else min(len(value), 1)
                selection[key] = list_selection(Indices=list(range(1, count + 1)))
            for signal in node["Signals"]:
                if signal["Signal"] == event:
                    ref = signal["Callback"]
                    handler = self.handlers.get(ref["symbol"])
                    if handler is None:
                        raise Unsupported(f"{ref['symbol']} ({ref['file']})")
                    changed = handler(candidate, node, value)
                    if changed is not None:
                        candidate = checked_state(changed)
            apply = self.prepare_view(self, candidate) if self.prepare_view else None
        except ExportCancelled:
            self.sync()
            return False
        except (ValueError, OSError, MatlabUnsupported) as exc:
            self.sync()
            if self.prepare_view:
                self.apply_view(self.prepare_view(self, self.state))
            self.set_status(str(exc))
            self.session_log.record("error", "callback.rejected", "The workbench action could not be applied.",
                                    "runtime", attributes={"target": node["Id"], "signal": event})
            return False
        else:
            self.publish_state(candidate, apply)
            self.committed.emit(node["Id"], value)
            if timed is not None:
                self.session_log.record("trace", "callback.completed", "Committed workbench action.",
                                        "runtime", "developer", attributes={"target": node["Id"], "signal": event},
                                        duration_seconds=perf_counter() - timed)
            return True
        finally:
            if busy_message:
                self.setWindowTitle(title)
                self.setCursor(cursor)
            self._transition_depth -= 1
            self._arm_posted_events()
