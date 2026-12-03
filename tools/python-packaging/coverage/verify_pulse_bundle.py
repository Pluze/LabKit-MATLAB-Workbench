"""Verify generated CIC and VT Resistance import, plots, and native CSV parity."""
import importlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6 import QtGui as G, QtWidgets as W

from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis


fixture, reference = (Path(path).resolve() for path in sys.argv[1:])
application = W.QApplication([])
for name in ("cic", "vt_resistance"):
    document = json.loads(Path(f"{name}.json").read_text())
    entries = importlib.import_module(f"compiled_{name}").ENTRIES
    with TemporaryDirectory(prefix="LabKit pulse workflow ") as folder:
        target = Path(folder) / "export.csv"
        notices = []
        window = declared_window(document, entries, picker=lambda *_: [str(fixture)],
                                 notice=lambda *args: notices.append(args),
                                 dialog=lambda *_: Choice(str(target)))
        try:
            window.findChild(W.QPushButton, "files_ChooseLabel").click()
            assert not window.status.text(), window.status.text()
            assert window.findChild(W.QListWidget, "files_list").count() == 1
            assert window.findChild(W.QTableWidget, "results").rowCount() == 1
            axes = window.findChildren(Axis)
            assert {axis.objectName() for axis in axes} == {"top", "bottom"}
            for axis in axes:
                assert axis.plot_view.spec.lines
                assert any(note.units == "data" for note in axis.plot_view.spec.annotations)
                axis.resize(640, 320)
                image = G.QPixmap(axis.size())
                image.fill(G.QColor("white"))
                axis.render(image)
            window.findChild(W.QPushButton, "exportResults").click()
            assert not notices and not window.status.text(), (notices, window.status.text())
            assert target.read_bytes() == (reference / f"{name}-workflow-native.csv").read_bytes()
        finally:
            window.close()
        print(f"PASS {name}: import, results, annotated plots, and native CSV bytes")
