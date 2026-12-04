"""Launch one supported App from the experiment bundle."""
import argparse
from collections import Counter
from importlib import import_module
import json
import os
from pathlib import Path

from bundle_manifest import decode_manifest, verify_payload

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
try:
    manifest = decode_manifest((root / "manifest.json").read_bytes())
except (OSError, ValueError) as error:
    parser.error(f"Cannot read bundle manifest: {error}")
apps = manifest["apps"]
parser.add_argument("app", choices=apps, nargs="?")
parser.add_argument("--list", action="store_true", help="list bundled Apps")
parser.add_argument("--version", action="store_true", help="print release version and source commit")
parser.add_argument("--check", action="store_true", help="verify extracted package payload fingerprints")
parser.add_argument("--verify-events", type=Path, help="compare hidden Qt transactions with a reference JSON")
args = parser.parse_args()
# The launch scripts enter the package directory before invoking Python.
# Absolute verification paths keep fixture and output outside the package.
if args.check:
    try:
        count = verify_payload(manifest, lambda name: (root / name).open("rb"))
    except ValueError as error:
        parser.error(str(error))
    print(f"PASS {count} bundle payload files")
    raise SystemExit(0)
if args.list:
    for app_id, app_info in apps.items():
        print(app_id, app_info["version"])
    raise SystemExit(0)
if args.version:
    print(*(manifest[key] for key in ("releaseVersion", "sourceCommit") if key in manifest))
    raise SystemExit(0)
if args.verify_events:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6 import QtWidgets as W

from workbench import Axis

app = W.QApplication([])
if args.app:
    selected = args.app
elif args.verify_events:
    if len(apps) != 1:
        parser.error("--verify-events requires the App selector in a multi-App bundle")
    selected = next(iter(apps))
else:
    labels = {app_id: f"{info.get('displayName') or app_id} · {info['version']}"
              for app_id, info in apps.items()}
    counts = Counter(labels.values())
    choices = {f"{label} ({app_id})" if counts[label] > 1 else label: app_id
               for app_id, label in labels.items()}
    release = manifest.get("releaseVersion")
    title = f"LabKit Python {release}" if release else "LabKit Python"
    choice, accepted = W.QInputDialog.getItem(
        None, title, "App", sorted(choices, key=str.casefold), editable=False)
    if not accepted:
        raise SystemExit(0)
    selected = choices[choice]

document = json.loads((root / apps[selected]["declaration"]).read_text())
window = None
from declared_runtime import declared_window

compiled = import_module(apps[selected]["module"])
notices = []
picked = []
expected_dialogs = []

def scripted_dialog(operation, *values):
    from matlab_subset import Choice
    if not expected_dialogs:
        raise RuntimeError(f"Unexpected dialog: {operation}")
    expected = expected_dialogs.pop(0)
    observed = json.loads(json.dumps(values, default=lambda value: value.tolist()))
    if operation != expected["operation"] or observed != expected["args"]:
        raise RuntimeError(f"Dialog arguments did not match reference: {operation} {observed}")
    return Choice(expected["value"], expected["cancelled"])

window = declared_window(document, compiled.ENTRIES,
                         notice=(lambda *value: notices.append(list(value))) if args.verify_events else None,
                         picker=(lambda target: picked[:]) if args.verify_events else None,
                         dialog=scripted_dialog if args.verify_events else None)
window.resize(1100, 720)
if args.verify_events:
    import numpy as np
    from PySide6 import QtCore as C, QtTest

    reference = json.loads(args.verify_events.read_text(encoding="utf-8"))
    commits = QtTest.QSignalSpy(window.committed)
    accepted = 0
    for index, example in enumerate(reference, 1):
        widget = window.controls.get(example["control"])
        value = example["input"]
        action = example.get("action")
        expected_dialogs[:] = example.get("dialogs", [])
        if action == "press":
            window.findChild(W.QPushButton, example["control"]).click()
        elif action == "selectRows":
            listing = window.findChild(W.QListWidget, example["control"] + "_list")
            selected_items = C.QItemSelection()
            for row in value:
                item = listing.model().index(row - 1, 0)
                selected_items.select(item, item)
            if value:
                listing.selectionModel().select(selected_items, C.QItemSelectionModel.SelectionFlag.ClearAndSelect)
            else:
                listing.clearSelection()
        elif action in ("ChooseLabel", "RemoveLabel", "ClearLabel", "FolderLabel", "RecursiveFolderLabel"):
            picked[:] = value if action == "ChooseLabel" else []
            window.findChild(W.QPushButton, example["control"] + "_" + action).click()
        elif isinstance(widget, W.QDoubleSpinBox):
            widget.setValue(value)
            widget.editingFinished.emit()
        elif isinstance(widget, W.QLineEdit):
            widget.setText(value)
            widget.editingFinished.emit()
        elif isinstance(widget, W.QCheckBox) and widget.isChecked() != value:
            widget.click()
        else:
            raise SystemExit(f"Unsupported test control or action: {example['control']}")
        def json_value(value):
            if isinstance(value, np.ndarray):
                return value.tolist()
            if isinstance(value, np.generic):
                return value.item()
            raise TypeError(type(value))

        actual = json.loads(json.dumps(window.state, default=json_value))
        assert actual == example["expected"], f"State mismatch at event {index}: {actual}"
        rejected = example.get("rejected", False)
        assert bool(window.status.text()) == rejected, f"Commit status mismatch at event {index}"
        accepted += not rejected
        for node_id, operations in example.get("view", {}).items():
            target = window.findChild(W.QWidget, node_id)
            for kind, expected in operations.items():
                if kind == "text":
                    current = target.text()
                elif kind == "items":
                    listing = window.findChild(W.QListWidget, node_id + "_list")
                    current = [listing.item(i).text() for i in range(listing.count())]
                elif kind == "enabled":
                    current = target.isEnabled()
                elif kind == "table":
                    current = {
                        "columns": [target.horizontalHeaderItem(col).text() for col in range(target.columnCount())],
                        "rowNames": [target.verticalHeaderItem(row).text() for row in range(target.rowCount())
                                     if target.verticalHeaderItem(row)],
                        "cells": [[target.item(row, col).text() for col in range(target.columnCount())]
                                  for row in range(target.rowCount())],
                    }
                else:
                    raise SystemExit(f"Unsupported view check: {kind}")
                assert current == expected, f"View mismatch at event {index}: {node_id}/{kind}"
        for node_id, axes in example.get("plots", {}).items():
            wrapper = window.findChild(W.QWidget, node_id)
            for name, expected in axes.items():
                axis = wrapper.findChild(Axis, name)
                view = axis.plot_view
                spec = view.spec
                line, = spec.lines
                actual = {"title": spec.title, "xLabel": spec.x_label, "yLabel": spec.y_label,
                          "grid": spec.grid, "lineWidth": spec.line_width, "revision": view.revision,
                          "x": list(line.x), "y": list(line.y)}
                assert actual == expected, f"Plot mismatch at event {index}: {node_id}/{name}"
        assert not expected_dialogs, f"Missing dialog at event {index}"
        assert notices == example.get("notices", []), f"Notification mismatch at event {index}"
        notices.clear()
    assert commits.count() == accepted
    window.close()
    print(f"PASS {selected}: {len(reference)} Qt transactions matched reference")
else:
    window.show()
    raise SystemExit(app.exec())
