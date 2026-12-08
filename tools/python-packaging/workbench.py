"""Experimental Qt consumer of the extracted workbench subset."""
from html import escape
from copy import deepcopy
from decimal import Decimal
from functools import partial
import logging
from pathlib import Path

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from matlab_table import Table, propose_table_edit
from matlab_values import Cell, CellRows, Unsupported as MatlabUnsupported
from sdk_links import list_selection, table_cell_selection
from interaction_runtime import AnchorPath, Interval, PairedAnchors, PointSlots, Rectangle, RegionSelection, ScaleReference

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


class PrecisionInput(W.QDoubleSpinBox):
    def __init__(self, display_format=""):
        super().__init__()
        self.display_format = display_format
        self.setDecimals(12)
        self.setKeyboardTracking(False)

    def textFromValue(self, value):
        if self.display_format:
            return self.display_format % value
        text = super().textFromValue(value)
        locale = self.locale()
        decimal_point = locale.decimalPoint()
        if decimal_point in text:
            text = text.rstrip(locale.zeroDigit()).removesuffix(decimal_point)
        return text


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
            caption.setMinimumHeight(22)
            caption.setToolTip(caption_text)
            field = PrecisionInput()
            field.setObjectName(f"{node_id}_{name.lower()}")
            field.setAccessibleName(f"{label} · {name}" if label else name)
            caption.setBuddy(field)
            column.addWidget(caption)
            column.addWidget(field)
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


class Axis(W.QWidget):
    def __init__(self, title):
        super().__init__()
        self.title = title
        self.series = None
        self.plot_view = None
        self.pan_origin = None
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
            self.toolbar.adjustSize()
            self.toolbar.move(max(0, self.width() - self.toolbar.width() - 4), 0)

    def export_plot(self):
        if self.plot_view is None:
            return
        path, _ = W.QFileDialog.getSaveFileName(self, "Export plot", "plot.png", "PNG image (*.png)")
        if path:
            image = G.QPixmap(self.size())
            image.fill(self.palette().color(G.QPalette.ColorRole.Base))
            painter = G.QPainter(image)
            painter.setPen(self.palette().text().color())
            self.plot_view.paint(painter, self.rect())
            painter.end()
            if not image.save(path):
                W.QMessageBox.warning(self, "Export plot", "Could not save the plot image.")

    def toolbar_zoom(self, steps):
        if self.plot_view is not None and self.plot_view.zoom_enabled:
            self.plot_view.zoom(.5, .5, steps)
            self.update()

    def restore_plot_limits(self):
        if self.plot_view is not None:
            self.plot_view.restore_limits()
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_toolbar()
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
                owner.status.setText(str(exc))
            self.update()

    def active_editor(self):
        return next((editor for editor in reversed(self.editors) if editor.model is not None), None)

    def mousePressEvent(self, event):
        editor = self.active_editor()
        if (event.button() == C.Qt.MouseButton.LeftButton and editor
                and editor.press(event.position())):
            event.accept()
        elif (event.button() == C.Qt.MouseButton.LeftButton and self.plot_view is not None
              and self.pan_enabled and self.plot_view.pan_enabled
              and self.plot_view.plot_area(self.rect(), self.fontMetrics()).contains(event.position())):
            self.pan_origin = (self.plot_view.revision, event.position())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        editor = self.active_editor()
        if (event.button() == C.Qt.MouseButton.LeftButton and editor
                and editor.double_click(event.position())):
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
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
        if self.pan_origin is not None and event.button() == C.Qt.MouseButton.LeftButton:
            self.pan_origin = None
            event.accept()
            return
        editor = self.active_editor()
        if (event.button() == C.Qt.MouseButton.LeftButton and editor
                and editor.release(event.position())):
            event.accept()
        else:
            super().mouseReleaseEvent(event)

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
            self.plot_view.zoom(x, y, event.angleDelta().y() / 120)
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
            self.plot_view.paint(painter, self.rect())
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


class RailButton(W.QPushButton):
    def __init__(self, text):
        super().__init__(text)
        self.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self):
        # The rail owns the width. Resize the label within the button instead
        # of letting a platform font force a wider, horizontally scrolling page.
        hint = super().minimumSizeHint()
        hint.setWidth(0)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        font = self.font()
        base = W.QApplication.font("QPushButton")
        font.setPointSizeF(base.pointSizeF())
        label = self.text().replace("&&", "&")
        available = self.contentsRect().width() - 16
        while G.QFontMetrics(font).horizontalAdvance(label) > available and font.pointSizeF() > 8:
            font.setPointSizeF(font.pointSizeF() - 1)
        if font.pointSizeF() != self.font().pointSizeF():
            self.setFont(font)


class PageNavigation(W.QWidget):
    def __init__(self, pages, *, sidebar=False):
        super().__init__()
        self.pages = pages
        self.sidebar = sidebar
        self.setProperty("role", "control-navigation" if sidebar else "workspace-navigation")
        self.setSizePolicy(W.QSizePolicy.Policy.Preferred if sidebar else W.QSizePolicy.Policy.Expanding,
                           W.QSizePolicy.Policy.Fixed)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.bar = W.QWidget()
        grid = W.QGridLayout(self.bar)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        columns = min(2, pages.count()) if sidebar else pages.count()
        self.buttons = []
        for index in range(pages.count()):
            factory = RailButton if sidebar else W.QPushButton
            button = factory(pages.tabText(index).replace("&", "&&"))
            if sidebar:
                button.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
            page = pages.widget(index)
            content = page.widget() if isinstance(page, W.QScrollArea) else page
            button.setObjectName(content.objectName() + ".navigate")
            button.setCheckable(True)
            button.setMinimumHeight(30)
            button.clicked.connect(lambda _checked=False, index=index: self.select(index))
            grid.addWidget(button, index // columns, index % columns)
            self.buttons.append(button)
        if not sidebar:
            grid.setColumnStretch(columns, 1)
        layout.addWidget(self.bar)
        self.selector = W.QComboBox()
        self.selector.setObjectName(pages.objectName() + ".choosePage")
        self.selector.setToolTip("Choose a workspace view")
        self.selector.addItems([pages.tabText(index) for index in range(pages.count())])
        self.selector.activated.connect(self.select)
        layout.addWidget(self.selector)
        self.selector.hide()
        self.pages.currentChanged.connect(self.sync)
        self.sync(pages.currentIndex())
        if not sidebar:
            self._fit()

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        if not self.sidebar:
            hint.setWidth(0)
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.sidebar:
            self._fit()

    def _fit(self):
        compact = len(self.buttons) > 3 or self.width() < self.bar.sizeHint().width()
        self.bar.setVisible(not compact)
        self.selector.setVisible(compact)

    def select(self, index):
        self.pages.setCurrentIndex(index)
        self.sync(self.pages.currentIndex())

    def sync(self, index):
        for number, button in enumerate(self.buttons):
            button.setChecked(number == index)
        with C.QSignalBlocker(self.selector):
            self.selector.setCurrentIndex(index)


class Workbench(W.QWidget):
    committed = C.Signal(str, object)
    posted = C.Signal(str, object)

    def __init__(self, document, handlers, *, initial_state, source_picker=None, prepare_view=None,
                 manage_sources=False, file_panels=None, close_resources=None, interaction_entries=None,
                 session_log=None):
        super().__init__()
        if document["schema"] != 1:
            raise Unsupported("Unknown experiment declaration schema")
        self.nodes = {node["Id"]: node for node in document["nodes"]}
        self.interactions = {}
        self.state = deepcopy(checked_state(initial_state))
        self.handlers = handlers
        self.source_picker = source_picker
        self.file_panels = file_panels
        self.session_log = session_log if session_log is not None else []
        self.close_resources = close_resources
        self._closed = False
        self._transition_depth = 0
        self._posted_events = {}
        self._posted_timer = C.QTimer(self)
        self._posted_timer.setSingleShot(True)
        self._posted_timer.timeout.connect(self._drain_posted_events)
        self.posted.connect(self._retain_posted_event)
        self.interaction_entries = interaction_entries or {}
        self.manage_sources = manage_sources or file_panels is not None
        self.sliders = {}
        self.prepare_view = prepare_view
        self.controls = {}
        self.writers = {}
        definition = document["definition"]
        self.setWindowTitle(definition["Title"])
        appearance = document.get("appearance")
        self.layout_policy = document.get("layoutPolicy", {})
        policy = self.layout_policy
        inset = policy.get("OuterInset", 24)
        initial_rail = policy.get("ControlPaneWidth", 316)
        header_top = policy.get("HeaderTopInset", 16)
        header_height = policy.get("HeaderContentHeight", 30)
        header_gap = policy.get("HeaderBottomGap", 11)
        if appearance:
            self.use_appearance(appearance)

        root, = [node for node in self.nodes.values() if node["Kind"] == "workbench"]
        children = [self.nodes[child_id] for child_id in root["ChildIds"]]
        has_workspace = any(child["Kind"] == "workspace" for child in children)
        action = root["Configuration"]["HeaderAction"]
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        splitter = W.QSplitter()
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(policy.get("SplitterThickness", 24))
        layout.addWidget(splitter, 1)

        controls = W.QWidget()
        controls.setObjectName("workbenchSidebar")
        vertical = W.QVBoxLayout(controls)
        vertical.setSpacing(header_gap)
        vertical.setContentsMargins(inset, header_top, max(0, inset - splitter.handleWidth()) if has_workspace else inset, 8)
        if has_workspace and appearance:
            controls.setAutoFillBackground(True)
            sidebar_palette = controls.palette()
            sidebar_palette.setColor(G.QPalette.ColorRole.Window, G.QColor.fromRgbF(*appearance["Background"]))
            controls.setPalette(sidebar_palette)
        splitter.addWidget(controls)

        brand = W.QHBoxLayout()
        vertical.addLayout(brand)
        mark_path = Path(__file__).with_name("labkit-perspective.svg")
        if mark_path.is_file():
            mark = W.QLabel()
            mark.setPixmap(G.QIcon(str(mark_path)).pixmap(24, 24))
            brand.addWidget(mark)
        self.tools_button = W.QPushButton("LabKit")
        self.tools_button.setObjectName("labkitToolsButton")
        self.tools_button.setMinimumHeight(header_height)
        brand.addWidget(self.tools_button)
        family = W.QLabel(definition.get("Family", ""))
        family.setObjectName("labkitFamily")
        brand.addWidget(family)
        if not has_workspace:
            brand.addWidget(W.QLabel(definition.get("DisplayName", definition["Title"])))
        brand.addStretch()
        if not has_workspace and action:
            button = self.build(action)
            button.setProperty("role", "header-action")
            brand.addWidget(button)

        self.pages = W.QTabWidget()
        self.pages.setObjectName("workbenchControls")
        self.pages.tabBar().hide()
        self.pages.setDocumentMode(True)
        control_nodes = [child for child in children if child["Kind"] != "workspace" and child["Id"] != action]
        task_pages = (len(control_nodes) > 1 and all(child["Kind"] == "tab" for child in control_nodes))
        if not task_pages:
            control_area = W.QScrollArea()
            control_area.setWidgetResizable(True)
            control_area.setFrameShape(W.QFrame.Shape.NoFrame)
            group = W.QWidget()
            content_layout = W.QVBoxLayout(group)
            content_layout.setContentsMargins(0, 0, 8, 0)
            control_area.setWidget(group)
            title = W.QLabel("DATA WORKSPACE")
            title.setObjectName("workbenchDataTitle")
            font = title.font()
            font.setBold(True)
            font.setPixelSize(11)
            title.setFont(font)
            vertical.addWidget(title)
            vertical.addWidget(control_area, 1)
        for child in control_nodes:
            child_id = child["Id"]
            if task_pages:
                page = W.QScrollArea()
                page.setWidgetResizable(True)
                content = self.build(child_id)
                page.setFrameShape(W.QFrame.Shape.NoFrame)
                page.setWidget(content)
                if appearance:
                    viewport_palette = page.viewport().palette()
                    viewport_palette.setColor(G.QPalette.ColorRole.Base, G.QColor.fromRgbF(*appearance["Background"]))
                    page.viewport().setPalette(viewport_palette)
                self.pages.addTab(page, child["Configuration"]["Title"])
            else:
                content_layout.addWidget(self.build(child_id))
        if not task_pages:
            content_layout.addStretch()
        if self.pages.count() > 1:
            vertical.addWidget(PageNavigation(self.pages, sidebar=True))
        if self.pages.count():
            vertical.addWidget(self.pages, 1)
        if has_workspace:
            controls.setMinimumWidth(policy.get("MinimumControlPaneWidth", 260))
            workspace = W.QWidget()
            workspace.setObjectName("workbenchWorkspace")
            workspace.setMinimumWidth(policy.get("MinimumWorkspaceWidth", 360))
            body = W.QVBoxLayout(workspace)
            body.setSpacing(header_gap)
            body.setContentsMargins(0, header_top, 0, 12)
            title_bar = W.QHBoxLayout()
            title_bar.setContentsMargins(inset, 0, inset, 0)
            title = W.QLabel(definition.get("DisplayName", definition["Title"]))
            font = title.font()
            font.setBold(True)
            font.setPixelSize(15)
            title.setFont(font)
            title.setObjectName("labkitAppTitle")
            title.setMinimumHeight(header_height)
            title_bar.addWidget(title)
            body.addLayout(title_bar)
            workspace_node, = [child for child in children if child["Kind"] == "workspace"]
            views = self.build(workspace_node["Id"])
            body.addWidget(views, 1)
            if isinstance(views, W.QTabWidget) and views.count():
                title_bar.addWidget(PageNavigation(views), 1)
            else:
                title_bar.addStretch()
            if action:
                button = self.build(action)
                button.setProperty("role", "header-action")
                title_bar.addWidget(button)
            splitter.addWidget(workspace)
            splitter.setStretchFactor(0, 0)
            splitter.setStretchFactor(1, 1)
            window_width = policy.get("InitialFigurePosition", (0, 0, 1440, 900))[2]
            splitter.setSizes([initial_rail, window_width - initial_rail])
        version = definition.get("AppVersion", "")
        updated = definition.get("Updated", "")
        footer = W.QLabel(f"{definition['Title']} v{version} ({updated})" if version else definition["Title"])
        footer.setObjectName("labkitAppFooter")
        footer.setWordWrap(True)
        vertical.addWidget(footer)
        self.status = W.QLabel()
        self.status.setWordWrap(True)
        self.status.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
        layout.addWidget(self.status)
        self.install_tools()
        self.sync()
        if self.prepare_view:
            self.prepare_view(self, self.state)()
        _, _, width, height = policy.get("InitialFigurePosition", (0, 0, 1440, 900))
        self.resize(width, height)

    def use_appearance(self, appearance):
        palette = W.QStyleFactory.create("Fusion").standardPalette()
        roles = G.QPalette.ColorRole
        for role, key in ((roles.Window, "Surface"), (roles.Base, "Surface"),
                          (roles.AlternateBase, "Background"), (roles.Button, "Paper"),
                          (roles.Text, "Text"), (roles.WindowText, "Text"),
                          (roles.ButtonText, "Text"), (roles.Highlight, "Primary"),
                          (roles.HighlightedText, "OnPrimary"), (roles.ToolTipBase, "Paper"),
                          (roles.ToolTipText, "Text")):
            palette.setColor(role, G.QColor.fromRgbF(*appearance[key]))
        for role in (roles.Text, roles.WindowText, roles.ButtonText):
            palette.setColor(G.QPalette.ColorGroup.Disabled, role, G.QColor.fromRgbF(*appearance["Muted"]))
        # Menus and scroll viewports may be reparented by Qt and otherwise use the system palette.
        W.QApplication.instance().setPalette(palette)
        self.setAutoFillBackground(True)
        self.setPalette(palette)
        colors = {key: G.QColor.fromRgbF(*value).name() for key, value in appearance.items()}
        self.setStyleSheet(f"""
            QPushButton[role="header-action"]:enabled {{
                background: {colors['Primary']}; color: {colors['OnPrimary']}; font-weight: bold;
            }}
            QWidget[role="control-navigation"] QPushButton:checked {{
                background: {colors['Primary']}; color: {colors['OnPrimary']};
            }}
            QWidget[role="workspace-navigation"] QPushButton:checked {{
                background: {colors['Paper']}; color: {colors['Primary']};
            }}
            QTabWidget::pane {{ border: 0; }}
            QSplitter::handle:horizontal {{ background: {colors['Background']}; border-right: 1px solid {colors['Line']}; }}
            QSplitter::handle:vertical {{ border-top: 1px solid {colors['Line']}; }}
        """)

    def install_tools(self):
        menu = W.QMenu(self.tools_button)
        menu.addAction("Copy Main Plots", self.copy_plots)
        menu.addAction("Copy Current Interface", lambda: W.QApplication.clipboard().setPixmap(self.grab()))
        menu.addSeparator()
        menu.addMenu("Diagnostics").addAction("Open Session Log...", self.open_session_log)
        self.tools_button.setMenu(menu)

    def open_session_log(self):
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Session Log")
        dialog.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = W.QVBoxLayout(dialog)
        severity = W.QComboBox()
        severity.addItems(["All", "Info", "Warning", "Error", "Critical", "Debug", "Trace"])
        severity.setAccessibleName("Severity")
        layout.addWidget(severity)
        entries = W.QPlainTextEdit()
        entries.setReadOnly(True)
        layout.addWidget(entries)

        def refresh():
            selected = severity.currentText().lower()
            entries.setPlainText("\n".join(message for level, message in self.session_log
                                            if selected == "all" or level == selected))

        severity.currentTextChanged.connect(refresh)
        refresh()
        dialog.resize(700, 420)
        dialog.open()

    def copy_plots(self):
        plots = [axis for axis in self.findChildren(Axis) if axis.isVisibleTo(self)]
        if not plots:
            return
        area = plots[0].parentWidget()
        W.QApplication.clipboard().setPixmap(area.grab())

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
        spacing = self.layout_policy.get("ContentSpacing", 6)
        if actions:
            layout = W.QGridLayout(widget)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(spacing)
            columns = 1 if any(len(child["Configuration"]["Label"]) > 17 for child in declared) else min(2, len(children))
            for index, child in enumerate(children):
                layout.addWidget(self.build(child), index // columns, index % columns)
            return layout
        layout = W.QHBoxLayout(widget) if direction == "horizontal" else W.QVBoxLayout(widget)
        layout.setSpacing(spacing)
        if node["Kind"] == "group":
            layout.setContentsMargins(0, 0, 0, 0)
        widths = config.get("ColumnWidths") or [None] * len(children)
        for child, width in zip(children, widths, strict=True):
            component = self.build(child)
            if direction != "horizontal" and self.grows(child):
                layout.addWidget(component, 1)
            else:
                add_layout_column(layout, component, width)
        return layout

    def grows(self, node_id):
        node = self.nodes[node_id]
        return node["Kind"] in ("plotArea", "dataTable", "workspace") or any(
            self.grows(child) for child in node["ChildIds"])

    def build_control_page(self, node):
        page = W.QWidget()
        layout = W.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        children = [self.build(child) for child in node["ChildIds"]]
        if len(children) == 1:
            layout.addWidget(children[0])
            if not self.grows(node["ChildIds"][0]):
                layout.addStretch()
            return page
        if children:
            divider = W.QSplitter(C.Qt.Orientation.Vertical)
            divider.setObjectName(node["Id"] + ".sectionSplitter")
            divider.setChildrenCollapsible(False)
            divider.setHandleWidth(self.layout_policy.get("SplitterThickness", 24))
            for child in children:
                divider.addWidget(child)
            heights = [max(child.sizeHint().height(), child.minimumSizeHint().height()) for child in children]
            for child in children:
                child.setMinimumHeight(self.layout_policy.get("MinimumResizableRowHeight", 80))
            height = sum(heights) + divider.handleWidth() * (len(children) - 1)
            divider.setFixedHeight(height)
            divider.setSizes(heights)
            layout.addWidget(divider)
            layout.addStretch()
        return page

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
                self.container(node, widget)
            case "workspacePage":
                widget = W.QWidget()
                layout = self.container(node, widget)
                if config["Subtitle"]:
                    layout.insertWidget(0, W.QLabel(config["Subtitle"]))
                if config["Heading"]:
                    heading = W.QHBoxLayout()
                    heading.addWidget(W.QLabel(config["Heading"]))
                    heading.addStretch()
                    context = W.QLabel()
                    heading.addWidget(context)
                    self.controls[node_id] = context
                    layout.insertLayout(0, heading)
                if config["Note"]:
                    layout.addWidget(W.QLabel(config["Note"]))
            case "statusPanel":
                lines = config["Text"]
                widget = W.QLabel("\n".join(lines) if isinstance(lines, list) else lines)
                widget.setWordWrap(True)
            case "group":
                widget = W.QWidget()
                self.container(node, widget)
            case "section":
                widget = W.QWidget()
                layout = self.container(node, widget)
                left, bottom, right, top = self.layout_policy.get("ContentPadding", (8, 8, 8, 8))
                layout.setContentsMargins(left, top, right, bottom)
                if config["Title"]:
                    heading = W.QLabel(config["Title"])
                    font = heading.font()
                    font.setPixelSize(16)
                    font.setBold(True)
                    heading.setFont(font)
                    heading.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
                    layout.insertWidget(0, heading)
            case "plotArea":
                if config["Layout"] not in ("single", "stack", "pair"):
                    raise Unsupported(f"Plot layout: {config['Layout']}")
                widget = W.QWidget()
                view_modes = config.get("ViewModes", [])
                axes_layout_type = W.QHBoxLayout if config["Layout"] == "pair" else W.QVBoxLayout
                layout = W.QVBoxLayout(widget)
                layout.setContentsMargins(2, 2, 2, 2)
                layout.setSpacing(2)
                title = W.QLabel(config["Title"])
                title.setObjectName(node_id + "_title")
                title.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
                title.setTextFormat(C.Qt.TextFormat.PlainText)
                title.setVisible(bool(config["Title"]))
                layout.addWidget(title)
                if view_modes:
                    selector = W.QComboBox(widget)
                    selector.setObjectName(node_id + "_viewMode")
                    selector.addItems([view_modes] if isinstance(view_modes, str) else view_modes)
                    selector.setToolTip("Choose a plot view")
                    selector.setProperty("committedMode", selector.currentText())
                    selector.textActivated.connect(partial(self.activate_plot_mode, node))
                    self.controls[node_id] = selector
                    layout.addWidget(selector)
                axes_layout = axes_layout_type()
                axes_layout.setContentsMargins(0, 0, 0, 0)
                layout.addLayout(axes_layout, 1)
                titles = config["AxisTitles"]
                if isinstance(titles, str):
                    titles = [titles]
                if not titles:
                    titles = [""] * len(node["AxisIds"])
                axes = {}
                widths = (config.get("ColumnWidths") if config["Layout"] == "pair" else None) or [None] * len(titles)
                for name, title, width in zip(node["AxisIds"], titles, widths, strict=True):
                    axis = Axis(title)
                    axis.setObjectName(name)
                    add_layout_column(axes_layout, axis, width)
                    axes[name] = axis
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
                widget = W.QTableWidget()
                columns = config["Columns"]
                if isinstance(columns, str):
                    columns = [columns]
                widget.setColumnCount(len(columns))
                widget.setHorizontalHeaderLabels(columns)
                widget.horizontalHeader().setMinimumSectionSize(56)
                widget.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeMode.Stretch)
                row_names = config["RowNames"]
                widget.labkit_table_row_names = [row_names] if isinstance(row_names, str) else row_names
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
                if config["Title"]:
                    table = widget
                    self.controls[node_id] = table
                    table.setObjectName(node_id)
                    widget = W.QWidget()
                    layout = W.QVBoxLayout(widget)
                    layout.setContentsMargins(8, 0, 8, 8)
                    title = W.QLabel(config["Title"])
                    title.setSizePolicy(W.QSizePolicy.Policy.Preferred, W.QSizePolicy.Policy.Fixed)
                    layout.addWidget(title)
                    layout.addWidget(table, 1)
            case "fileList":
                widget = self.build_file_panel(node)
            case "button":
                widget = RailButton(config["Label"].replace("&", "&&"))
                widget.setMinimumHeight(self.layout_policy.get("ButtonHeight", 36))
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
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = W.QLabel(config["Label"])
        font = label.font()
        font.setBold(True)
        font.setPixelSize(14 if compact else 16)
        label.setFont(font)
        layout.addWidget(label)
        button_height = self.layout_policy.get("ButtonHeight", 36)

        def action(key):
            button = RailButton(config[key].replace("&", "&&"))
            button.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
            button.setObjectName(f"{node_id}_{key}")
            button.setMinimumHeight(button_height)
            button.clicked.connect(lambda: self.change_sources(node_id, key))
            return button

        if config["ChooseLabel"]:
            choose = action("ChooseLabel")
            choose.setToolTip(config["ChooseTooltip"])
            layout.addWidget(choose)
        listing = W.QListWidget()
        listing.setObjectName(node_id + "_list")
        modes = W.QAbstractItemView.SelectionMode
        multiple = config["SelectionMode"] == "multiple"
        listing.setSelectionMode(modes.ExtendedSelection if multiple else modes.SingleSelection)
        if self.manage_sources and (config["SelectionBind"] or node["Signals"]):
            listing.itemSelectionChanged.connect(
                lambda: self.commit(node, "listSelectionChanged", list_selection(
                    Indices=sorted(index.row() + 1 for index in listing.selectedIndexes()))))
        status = W.QLabel(config["EmptyText"] if compact else "")
        status.setObjectName(f"{node_id}_status")
        status.setTextFormat(C.Qt.TextFormat.PlainText)
        status.setWordWrap(True)
        if compact:
            panel.setMinimumHeight(self.layout_policy.get("CompactFileHeight", 118))
            status.setAlignment(C.Qt.AlignmentFlag.AlignTop | C.Qt.AlignmentFlag.AlignLeft)
            status.setFrameShape(W.QFrame.Shape.StyledPanel)
            status.setMinimumHeight(42)
            listing.setParent(panel)
            listing.hide()
        else:
            folders = W.QHBoxLayout()
            folders.setSpacing(8)
            for key in ("FolderLabel", "RecursiveFolderLabel"):
                if config[key]:
                    folders.addWidget(action(key))
            if folders.count():
                layout.addLayout(folders)
            empty = W.QLabel(config["EmptyText"])
            empty.setObjectName(node_id + "_empty")
            empty.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setMinimumHeight(36)
            layout.addWidget(empty)
            layout.addWidget(listing)
            listing.hide()
            selection = W.QWidget()
            selection.setObjectName(node_id + "_selectionActions")
            row = W.QHBoxLayout(selection)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(5)
            if multiple:
                select_all = W.QPushButton("Select all")
                select_all.setObjectName(node_id + "_SelectAll")
                select_all.setMinimumHeight(button_height)
                select_all.clicked.connect(listing.selectAll)
                row.addWidget(select_all)
            elif config["ShowStatus"]:
                count = W.QLabel()
                count.setObjectName(node_id + "_count")
                row.addWidget(count)
            for key in ("RemoveLabel", "ClearLabel"):
                if config[key]:
                    row.addWidget(action(key))
            layout.addWidget(selection)
            selection.hide()
            status.hide()
        layout.addWidget(status)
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
                    self.status.setText(str(exc))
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
                self.status.setText(f"Source action is not linked: {action}")
                return
            if paths != current or (self.file_panels and action in ("FolderLabel", "RecursiveFolderLabel")):
                self.commit(node, "sourcesChanged", (paths, action, removed) if self.file_panels else paths)
            return
        if self.source_picker is None or action != "ChooseLabel":
            reference = config["PathFilter"]
            self.status.setText(f"Source workflow requires {reference['symbol']} ({reference['file']})")
            return
        paths = self.source_picker()
        if paths:
            self.commit(node, "sourcesChanged", paths)

    def field(self, node):
        config = node["Configuration"]
        wrapper = W.QWidget()
        policy = self.layout_policy
        field_height = policy.get("FieldHeight", 34)
        slider_height = policy.get("SliderHeight", 30)
        slider_entry = node["Kind"] == "slider" and config["ShowValue"]
        label_on_top = config.get("LabelPosition") == "top"
        if slider_entry:
            tracks = W.QVBoxLayout(wrapper)
            tracks.setContentsMargins(0, 0, 0, 0)
            tracks.setSpacing(4)
            row = W.QHBoxLayout()
            tracks.addLayout(row)
        else:
            row = W.QVBoxLayout(wrapper) if label_on_top else W.QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        caption = W.QLabel(config["Label"])
        caption.setObjectName(node["Id"] + "_label")
        caption.setWordWrap(True)
        if config["Label"] and node["Kind"] != "rangeField":
            row.setSpacing(2 if label_on_top else 8)
            if not label_on_top and not slider_entry:
                # MATLAB uses the compact rail label width on styled form rows.
                caption.setFixedWidth(min(policy.get("FormLabelWidth", 145), 112))
            row.addWidget(caption, 1 if slider_entry else 0)
        commit = partial(self.commit, node, "valueChanged")
        kind = config.get("Kind", node["Kind"])
        match kind:
            case "choice":
                control = W.QComboBox()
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
                control = W.QCheckBox()
                control.clicked.connect(lambda checked: commit(checked))
                write = lambda value: control.setChecked(bool(value))
            case "text":
                control = W.QLineEdit()
                control.editingFinished.connect(lambda: commit(control.text()))
                write = control.setText
            case "readonly":
                value = config["Value"]
                if isinstance(value, list) and all(isinstance(line, str) for line in value):
                    value = "\n".join(value)
                if not isinstance(value, str):
                    raise Unsupported("Readonly field requires scalar text or a list of text lines")
                control = W.QLabel(value)
                control.setWordWrap(True)
                control.setTextFormat(C.Qt.TextFormat.PlainText)
                write = control.setText
            case "slider":
                bounds = list(config["Limits"])
                control = W.QSlider(C.Qt.Orientation.Horizontal)
                control.setMinimumHeight(slider_height)
                control.setTracking(config["LiveUpdate"])
                entry = PrecisionInput(config["ValueDisplayFormat"]) if slider_entry else None
                if entry is not None:
                    entry.setObjectName(node["Id"] + "_entry")
                    entry.setToolTip(config["Label"])
                    entry.setFixedWidth(92)
                    entry.setMinimumHeight(field_height)
                    entry.editingFinished.connect(lambda: commit(entry.value()))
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
                        entry.setSingleStep(float(step))

                def value_at(index):
                    grid_index = round(Decimal(index) * steps / positions) if positions else 0
                    value = origin + grid_index * step
                    return min(bounds[1], float(value))

                def write(value):
                    bounded = min(bounds[1], max(bounds[0], value))
                    offset = Decimal(str(bounded)) - origin
                    index = round(offset / step * positions / steps) if steps else 0
                    control.setValue(min(positions, index))
                    if entry is not None:
                        entry.setValue(bounded)

                update_limits(bounds)
                self.sliders[node["Id"]] = (update_limits, write)
                control.valueChanged.connect(lambda index: commit(value_at(index)))
                if entry is not None:
                    control.sliderMoved.connect(lambda index: entry.setValue(value_at(index)))
                    row.addWidget(entry)
                    tracks.addWidget(control)
            case _:
                raise Unsupported(f"Unsupported field kind: {kind}")
        if not slider_entry:
            if kind == "readonly":
                control.setMinimumHeight(policy.get("ReadonlyMinimumHeight", 38))
            elif kind != "slider":
                wrapper.setMinimumHeight(field_height + 26 if kind == "rangeField" else field_height)
            row.addWidget(control, 1)
        self.controls[node["Id"]] = control
        if config["Bind"]:
            binding(self.state, config["Bind"])
            self.writers[config["Bind"]] = (control, write)
        return wrapper

    def set_plot_mode(self, node_id, value):
        selector = self.controls[node_id]
        selector.setCurrentText(value)
        selector.setProperty("committedMode", value)

    def activate_plot_mode(self, node, value):
        node_id = node["Id"]
        selector = self.controls[node_id]
        previous = selector.property("committedMode")
        if self.commit(node, "valueChanged", value):
            self.set_plot_mode(node_id, selector.currentText())
        else:
            self.set_plot_mode(node_id, previous)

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
                self.status.setText("Enter a numeric table value.")
                return
        if previous == new:
            return
        if isinstance(edit_source, Table):
            try:
                previous, new, data = propose_table_edit(edit_source, row, col, new)
            except ValueError as error:
                self.status.setText(str(error))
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

    def closeEvent(self, event):
        self._closed = True
        self._posted_timer.stop()
        self._posted_events.clear()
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

    def publish_state(self, candidate, apply):
        self.state = candidate
        self.sync()
        if apply:
            apply()
        self.status.clear()

    def commit_interaction(self, node, event, value):
        if any(signal["Signal"] == event for signal in node["Signals"]):
            self.commit(node, event, value)

    def commit(self, node, event, value):
        candidate = deepcopy(self.state)
        self._transition_depth += 1
        try:
            config = node["Configuration"]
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
        except (ValueError, OSError, MatlabUnsupported) as exc:
            self.sync()
            if self.prepare_view:
                self.prepare_view(self, self.state)()
            self.status.setText(str(exc))
            return False
        else:
            self.publish_state(candidate, apply)
            self.committed.emit(node["Id"], value)
            return True
        finally:
            self._transition_depth -= 1
            self._arm_posted_events()
