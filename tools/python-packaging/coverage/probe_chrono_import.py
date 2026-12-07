"""Probe the hidden import transaction from the standalone compiled archive."""
import json
from pathlib import Path
import sys

from PySide6 import QtWidgets as W

from apps.chrono_overlay.compiled import ENTRIES
from declared_runtime import declared_window
from workbench import Axis

app = W.QApplication([])
window = declared_window(json.loads(Path("apps/chrono_overlay/declaration.json").read_text()), ENTRIES,
                         notice=lambda *args: print("notification:", args), picker=lambda node: [sys.argv[1]])
window.findChild(W.QPushButton, "files_ChooseLabel").click()
status = window.status.text()
if status:
    raise SystemExit(status)
assert len(window.state["project"]["inputs"]["sources"]) == 1
assert window.state["session"]["selection"]["files"]["Indices"] == [1]
axes = window.findChildren(Axis)
assert len(axes) == 2
assert all(axis.plot_view and len(axis.plot_view.spec.lines) == 1 for axis in axes)
source_id = window.state["project"]["inputs"]["sources"][0]["id"]
assert all(json.loads(axis.plot_view.revision)["sourceIds"] == source_id for axis in axes)
window.close()
print("PASS compiled Chrono Overlay: real import committed, one selected source and two populated axes")
