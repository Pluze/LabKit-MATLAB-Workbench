"""Experimental Qt consumer of the extracted workbench subset."""
from html import escape
from copy import deepcopy
from decimal import Decimal
from functools import partial
import logging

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


class RangeInput(W.QWidget):
    def __init__(self, node_id, label, limits, value, commit):
        super().__init__()
        row = W.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.fields = []
        for name in ("Lower", "Upper"):
            column = W.QVBoxLayout()
            row.addLayout(column)
            caption = W.QLabel(name)
            field = W.QDoubleSpinBox()
            field.setObjectName(f"{node_id}_{name.lower()}")
            field.setAccessibleName(f"{label} · {name}")
            field.setDecimals(12)
            field.setKeyboardTracking(False)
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
        self.editors = []
        self.toolbar = None

        self.setMinimumSize(250, 150)

    def set_toolbar_visible(self, visible):
        if visible and self.toolbar is None:
            toolbar = W.QToolBar(self)
            toolbar.setAccessibleName("Plot tools")
            toolbar.addAction("+", lambda: self.toolbar_zoom(1)).setToolTip("Zoom in")
            toolbar.addAction("−", lambda: self.toolbar_zoom(-1)).setToolTip("Zoom out")
            toolbar.addAction("Reset", self.restore_plot_limits).setToolTip("Restore plot limits")
            self.toolbar = toolbar
        if self.toolbar is not None:
            self.toolbar.setVisible(visible)
            self.position_toolbar()

    def position_toolbar(self):
        if self.toolbar is not None and not self.toolbar.isHidden():
            self.toolbar.adjustSize()
            self.toolbar.move(max(0, self.width() - self.toolbar.width() - 4), 0)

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
              and self.plot_view.pan_enabled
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
        if event.type() == C.QEvent.Type.ToolTip and self.plot_view is not None:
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


class Workbench(W.QWidget):
    committed = C.Signal(str, object)
    posted = C.Signal(str, object)

    def __init__(self, document, handlers, *, initial_state, source_picker=None, prepare_view=None,
                 manage_sources=False, file_panels=None, close_resources=None, interaction_entries=None):
        super().__init__()
        if document["schema"] != 1:
            raise Unsupported("Unknown experiment declaration schema")
        self.nodes = {node["Id"]: node for node in document["nodes"]}
        self.interactions = {}
        self.state = deepcopy(checked_state(initial_state))
        self.handlers = handlers
        self.source_picker = source_picker
        self.file_panels = file_panels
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
        self.setWindowTitle(document["definition"]["Title"])
        root, = [node for node in self.nodes.values() if node["Kind"] == "workbench"]
        layout = W.QVBoxLayout(self)
        header = root["Configuration"]["HeaderAction"]
        if header:
            layout.addWidget(self.build(header), alignment=C.Qt.AlignmentFlag.AlignRight)
        splitter = W.QSplitter()
        layout.addWidget(splitter)
        self.pages = W.QTabWidget()
        controls = W.QWidget()
        vertical = W.QVBoxLayout(controls)
        vertical.addWidget(self.pages)
        splitter.addWidget(controls)
        for child_id in root["ChildIds"]:
            child = self.nodes[child_id]
            if child["Kind"] == "tab":
                page = W.QScrollArea()
                page.setWidgetResizable(True)
                page.setWidget(self.build(child_id))
                self.pages.addTab(page, child["Configuration"]["Title"])
            elif child["Kind"] == "workspace":
                splitter.addWidget(self.build(child_id))
            elif child_id != header:
                vertical.addWidget(self.build(child_id))
        self.pages.setVisible(self.pages.count() > 0)
        self.status = W.QLabel()
        layout.addWidget(self.status)
        self.sync()
        if self.prepare_view:
            self.prepare_view(self, self.state)()

    @property
    def project(self):
        return self.state["project"]

    def container(self, node, widget):
        direction = node["Configuration"].get("Layout", "vertical")
        layout = W.QHBoxLayout(widget) if direction == "horizontal" else W.QVBoxLayout(widget)
        children = node["ChildIds"]
        widths = node["Configuration"].get("ColumnWidths") or [None] * len(children)
        for child, width in zip(children, widths, strict=True):
            add_layout_column(layout, self.build(child), width)
        return layout

    def build(self, node_id):
        node = self.nodes[node_id]
        config = node["Configuration"]
        kind = node["Kind"]
        match kind:
            case "workspace" if node["PageIds"]:
                widget = W.QTabWidget()
                for page in node["PageIds"]:
                    widget.addTab(self.build(page), self.nodes[page]["Configuration"]["Title"])
                widget.setCurrentIndex(node["PageIds"].index(node["InitialPage"]))
            case "tab" | "workspace":
                widget = W.QWidget()
                self.container(node, widget).addStretch()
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
                widget = W.QGroupBox(config["Title"])
                self.container(node, widget)
            case "plotArea":
                if config["Layout"] not in ("single", "stack", "pair"):
                    raise Unsupported(f"Plot layout: {config['Layout']}")
                widget = W.QWidget()
                view_modes = config.get("ViewModes", [])
                axes_layout_type = W.QHBoxLayout if config["Layout"] == "pair" else W.QVBoxLayout
                layout = W.QVBoxLayout(widget)
                title = W.QLabel(config["Title"])
                title.setObjectName(node_id + "_title")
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
                layout.addLayout(axes_layout)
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
                row_names = config["RowNames"]
                widget.labkit_table_row_names = [row_names] if isinstance(row_names, str) else row_names
                signals = {signal["Signal"] for signal in node["Signals"]}
                if "cellEdited" in signals:
                    widget.itemChanged.connect(lambda item: self.edit_table_cell(node, widget, item))
                else:
                    widget.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
                if "cellSelectionChanged" in signals:
                    widget.itemSelectionChanged.connect(
                        lambda: self.commit(node, "cellSelectionChanged", table_cell_selection(
                            np.array(sorted((i.row() + 1, i.column() + 1)
                                            for i in widget.selectedIndexes())).reshape(-1, 2))))
            case "fileList":
                widget = W.QWidget()
                layout = W.QVBoxLayout(widget)
                label = W.QLabel(config["EmptyText"])
                label.setObjectName(f"{node_id}_status")
                label.setTextFormat(C.Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                layout.addWidget(label)
                listing = W.QListWidget()
                listing.setObjectName(node_id + "_list")
                mode = W.QAbstractItemView.SelectionMode
                listing.setSelectionMode(mode.ExtendedSelection if config["SelectionMode"] == "multiple"
                                         else mode.SingleSelection)
                if self.manage_sources and (config["SelectionBind"] or node["Signals"]):
                    listing.itemSelectionChanged.connect(
                        lambda node=node, listing=listing: self.commit(node, "listSelectionChanged", list_selection(Indices=sorted(index.row() + 1 for index in listing.selectedIndexes()))))
                layout.addWidget(listing)
                for action in ("ChooseLabel", "FolderLabel", "RecursiveFolderLabel",
                               "RemoveLabel", "ClearLabel"):
                    if config[action]:
                        button = W.QPushButton(config[action])
                        button.setObjectName(f"{node_id}_{action}")
                        button.clicked.connect(lambda checked=False, key=action:
                                               self.change_sources(node_id, key))
                        layout.addWidget(button)
            case "button":
                widget = W.QPushButton(config["Label"])
                widget.setToolTip(config["Tooltip"])
                widget.clicked.connect(lambda: self.commit(node, "pressed", None))
            case "field" | "rangeField" | "slider":
                widget = self.field(node)
            case _:
                raise Unsupported(f"Unsupported layout kind: {kind} ({node_id})")
        widget.setObjectName(node_id)
        widget.setEnabled(config.get("Enabled", True))
        return widget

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
        row = W.QVBoxLayout(wrapper) if config.get("LabelPosition") == "top" else W.QHBoxLayout(wrapper)
        caption = W.QLabel(config["Label"])
        caption.setObjectName(node["Id"] + "_label")
        row.addWidget(caption)
        commit = partial(self.commit, node, "valueChanged")
        kind = config.get("Kind", node["Kind"])
        match kind:
            case "choice":
                control = W.QComboBox()
                choices = config["Choices"]
                control.addItems([choices] if isinstance(choices, str) else choices)
                control.textActivated.connect(lambda text: commit(text))
                def write(value):
                    index = control.findText(value)
                    control.setCurrentIndex(index if index >= 0 else 0)
            case "numeric":
                control = W.QDoubleSpinBox()
                limits = config["Limits"] or [-1e100, 1e100]
                control.setRange(*limits)
                control.setDecimals(12)
                control.setSingleStep(config["Step"] or 1)
                control.setKeyboardTracking(False)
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
                write = control.setText
            case "slider":
                bounds = list(config["Limits"])
                control = W.QSlider(C.Qt.Orientation.Horizontal)
                control.setTracking(config["LiveUpdate"])
                label = W.QLabel()
                label.setObjectName(node["Id"] + "_value")
                fmt = config["ValueDisplayFormat"] or "%g"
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

                def value_at(index):
                    grid_index = round(Decimal(index) * steps / positions) if positions else 0
                    value = origin + grid_index * step
                    return min(bounds[1], float(value))

                def write(value):
                    bounded = min(bounds[1], max(bounds[0], value))
                    offset = Decimal(str(bounded)) - origin
                    index = round(offset / step * positions / steps) if steps else 0
                    control.setValue(min(positions, index))
                    label.setText(fmt % value)

                update_limits(bounds)
                self.sliders[node["Id"]] = (update_limits, write)
                control.valueChanged.connect(lambda index: commit(value_at(index)))
                control.sliderMoved.connect(lambda index: label.setText(fmt % value_at(index)))

                if config["ShowValue"]:
                    row.addWidget(label)
            case _:
                raise Unsupported(f"Unsupported field kind: {kind}")
        row.addWidget(control)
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
