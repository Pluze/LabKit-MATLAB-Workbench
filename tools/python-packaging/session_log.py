"""Retained diagnostic events and their minimum-severity workbench view."""
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from threading import Lock

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W


SEVERITIES = ("trace", "debug", "info", "warning", "error", "critical")
SEVERITY_COLORS = {
    "warning": ("#fff5c7", "#594000"),
    "error": ("#ffdbdb", "#8c0000"),
    "critical": ("#8c0d0d", "#ffffff"),
}


@dataclass(eq=False, frozen=True)
class SessionEvent:
    timestamp: str
    severity: str
    area: str
    message: str
    name: str
    audience: str
    attributes: dict
    exception: dict | None = None
    duration_seconds: float | None = None

    def details(self):
        exception = self.exception or {}
        seconds = "" if self.duration_seconds is None else f"{self.duration_seconds:.6g}"
        return "\n".join((
            f"Event: {self.name}",
            f"Severity: {self.severity.upper()}   Audience: {self.audience}",
            f"Category: {self.area}",
            f"Message: {self.message}",
            f"Duration (s): {seconds}",
            f"Exception: {exception.get('identifier', '')}",
            f"Exception message: {exception.get('message', '')}",
            "Attributes:",
            json.dumps(self.attributes, ensure_ascii=False, indent=2),
        ))


class SessionLog(C.QObject):
    changed = C.Signal()

    def __init__(self):
        super().__init__()
        self._records = deque(maxlen=512)
        self._lock = Lock()
        self.trace_enabled = False
        self.truncated = False

    def record(self, severity, name, message, area="workflow", audience="user",
               exception=None, attributes=None, *, duration_seconds=None):
        with self._lock:
            if severity == "trace" and not self.trace_enabled:
                return False
            self.truncated |= len(self._records) == self._records.maxlen
            self._records.append(SessionEvent(
                datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                severity, area, message, name, audience, attributes or {}, exception, duration_seconds,
            ))
        self.changed.emit()
        return True

    def snapshot(self):
        with self._lock:
            return tuple(self._records)


class SessionLogViewer(W.QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.log = window.session_log
        self.events = ()
        self.setObjectName("labkitSessionLogViewer")
        self.setWindowTitle(f"{window.display_name} — Session Log")
        self.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet("""
            #labkitSessionLogViewer { background: #f2f2f2; }
            QLabel, QComboBox, QPushButton { color: #212121; }
            QPushButton, QComboBox {
                background: #f2f2f2; border: 1px solid #7d7d7d; border-radius: 4px;
            }
            QComboBox { padding-left: 4px; }
            QComboBox::drop-down { subcontrol-origin: padding; border: 0; width: 22px; }
            QPushButton:disabled { color: #a1a1a1; border-color: #c4c4c4; }
            QTableWidget {
                background: white; alternate-background-color: #f5f5f5;
                border: 1px solid #7d7d7d; gridline-color: #7d7d7d; color: #212121;
            }
            QHeaderView::section {
                background: #f5f5f5; color: #212121; padding-left: 4px;
                border: 0; border-right: 1px solid #7d7d7d; border-bottom: 1px solid #7d7d7d;
            }
            QPlainTextEdit { background: #fafafa; color: #212121; border: 1px solid #7d7d7d; }
        """)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        self.summary = W.QLabel()
        self.summary.setObjectName("labkitSessionLogSummary")
        self.summary.setFixedHeight(30)
        font = self.summary.font()
        font.setBold(True)
        self.summary.setFont(font)
        layout.addWidget(self.summary)

        filters = W.QHBoxLayout()
        filters.setSpacing(5)
        label = W.QLabel("Minimum severity")
        label.setFixedWidth(115)
        self.level = W.QComboBox()
        self.level.setObjectName("labkitSessionLogLevel")
        self.level.setFixedSize(170, 30)
        self.level.addItems([value.upper() for value in SEVERITIES])
        self.level.setToolTip("Show retained events at or above this severity.")
        label.setBuddy(self.level)
        filters.addWidget(label)
        filters.addWidget(self.level)
        filters.addStretch()
        layout.addLayout(filters)

        actions = W.QHBoxLayout()
        actions.setSpacing(6)
        self.notice = W.QLabel()
        self.notice.setObjectName("labkitSessionLogNotices")
        actions.addWidget(self.notice, 1)
        self.trace = W.QPushButton()
        self.trace.setObjectName("labkitSessionLogTraceCapture")
        self.trace.setFixedSize(100, 36)
        self.trace.clicked.connect(self.toggle_trace)
        actions.addWidget(self.trace)
        refresh = W.QPushButton("Refresh")
        refresh.setObjectName("labkitSessionLogRefresh")
        refresh.setFixedSize(80, 36)
        refresh.clicked.connect(self.refresh)
        actions.addWidget(refresh)
        self.copy = W.QPushButton("Copy selected")
        self.copy.setObjectName("labkitSessionLogCopy")
        self.copy.setFixedSize(110, 36)
        self.copy.clicked.connect(self.copy_selection)
        actions.addWidget(self.copy)
        layout.addLayout(actions)

        self.table = W.QTableWidget(0, 4)
        self.table.setObjectName("labkitSessionLogTable")
        self.table.setHorizontalHeaderLabels(("Time", "Level", "Area", "Message"))
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(24)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignVCenter)
        header.setFixedHeight(27)
        for index, width in enumerate((190, 80, 260, 220)):
            self.table.setColumnWidth(index, width)
        font = self.table.font()
        font.setPixelSize(13)
        self.table.setFont(font)
        font.setBold(True)
        header.setFont(font)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(W.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.show_selection)
        layout.addWidget(self.table, 1)
        self.detail = W.QPlainTextEdit()
        self.detail.setObjectName("labkitSessionLogDetail")
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(180)
        font = G.QFont()
        font.setFamily("Consolas" if "Consolas" in G.QFontDatabase.families() else "Helvetica")
        font.setPixelSize(12)
        self.detail.setFont(font)
        layout.addWidget(self.detail)

        self.refresh_timer = C.QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.setInterval(100)
        self.refresh_timer.timeout.connect(self.refresh)
        self.log.changed.connect(self.queue_refresh)
        self.level.currentIndexChanged.connect(self.refresh)
        screen = self.screen().availableGeometry()
        self.resize(min(screen.width(), max(820, min(1280, screen.width() - 100))),
                    min(screen.height(), max(560, min(760, screen.height() - 140))))
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.table.setColumnWidth(3, max(220, event.size().width() - 42 - 530))

    def queue_refresh(self):
        if not self.refresh_timer.isActive():
            self.refresh_timer.start()

    def toggle_trace(self):
        self.log.trace_enabled = not self.log.trace_enabled
        state = "enabled" if self.log.trace_enabled else "disabled"
        self.log.record("info", f"trace.{state}", f"Trace capture {state}.", "runtime.lifecycle")
        self.refresh()

    def selected_event(self):
        indices = self.table.selectionModel().selectedRows()
        return self.events[indices[0].row()] if indices else None

    def refresh(self):
        previous = self.selected_event()
        minimum = self.level.currentIndex()
        self.events = tuple(event for event in self.log.snapshot() if SEVERITIES.index(event.severity) >= minimum)
        counts = Counter(event.severity for event in self.events)
        summary = "   ".join(f"{level.upper()} {counts[level]}" for level in SEVERITIES[2:])
        self.summary.setText(f"{summary}   Visible {len(self.events)}")
        self.trace.setText("Disable TRACE" if self.log.trace_enabled else "Enable TRACE")
        notices = [] if self.log.trace_enabled else ["TRACE capture is disabled; DEBUG and higher detail is retained."]
        if self.log.truncated:
            notices.append("Older in-memory records expired from the live view.")
        self.notice.setText("  |  ".join(notices or ["Complete retained live view."]))
        self.notice.setStyleSheet("color: #8c4700" if notices else "color: #197326")
        with C.QSignalBlocker(self.table):
            self.table.clearContents()
            self.table.setRowCount(len(self.events))
            self.table.clearSelection()
            for row, event in enumerate(self.events):
                for column, value in enumerate((event.timestamp, event.severity.upper(), event.area, event.message)):
                    item = W.QTableWidgetItem(value)
                    if colors := SEVERITY_COLORS.get(event.severity):
                        item.setBackground(G.QColor(colors[0]))
                        item.setForeground(G.QColor(colors[1]))
                    self.table.setItem(row, column, item)
            if previous in self.events:
                self.table.selectRow(self.events.index(previous))
            elif self.events:
                self.table.scrollToBottom()
        self.show_selection()

    def show_selection(self):
        event = self.selected_event()
        self.copy.setEnabled(event is not None)
        self.detail.setPlainText(event.details() if event else "Select an event to inspect complete structured details.")

    def copy_selection(self):
        if self.selected_event() is not None:
            W.QApplication.clipboard().setText(self.detail.toPlainText())
