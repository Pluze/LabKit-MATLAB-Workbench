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


def choose(control, value):
    control.setCurrentText(value)
    assert control.currentText() == value, value
    control.textActivated.emit(value)


def edit_parameters(window, name):
    controls = window.controls
    if name == "cic":
        area = controls["areaOverride"]
        area.setText("2")
        area.editingFinished.emit()
        controls["delayUs"].setValue(20)
        expected = {"areaOverride": "2", "delayUs": 20}
    else:
        choose(controls["steadyWindow"], "Center 60% median")
        choose(controls["pulseMode"], "Auto from Im only")
        expected = {"steadyWindow": "Center 60% median", "pulseMode": "Auto from Im only"}
    assert not window.status.text(), window.status.text()
    parameters = window.state["project"]["parameters"]
    assert {key: parameters[key] for key in expected} == expected


fixture, reference = (Path(path).resolve() for path in sys.argv[1:])
application = W.QApplication([])
for name in ("cic", "vt_resistance"):
    document = json.loads(Path(f"apps/{name}/declaration.json").read_text())
    entries = importlib.import_module(f"apps.{name}.compiled").ENTRIES
    with TemporaryDirectory(prefix="LabKit pulse workflow ") as folder:
        target = Path(folder) / "export.csv"
        notices = []
        window = declared_window(document, entries, picker=lambda *_: [str(fixture)],
                                 notice=lambda *args: notices.append(args),
                                 dialog=lambda *_: Choice(str(target)))
        try:
            if name == "cic":
                window.resize(1100, 720)
                window.layout().setGeometry(window.rect())
            window.findChild(W.QPushButton, "files_ChooseLabel").click()
            assert not window.status.text(), window.status.text()
            assert window.findChild(W.QListWidget, "files_list").count() == 1
            assert window.findChild(W.QTableWidget, "results").rowCount() == 1
            axes = window.findChildren(Axis)
            assert {axis.objectName() for axis in axes} == {"top", "bottom"}
            if name == "cic":
                # The native uniform rulers show five marks at the shorter pane
                # height and eleven when the same data have more vertical space.
                for height, count in ((720, 5), (770, 11)):
                    window.resize(1100, height)
                    window.layout().setGeometry(window.rect())
                    application.processEvents()
                    assert not window.isVisible()
                    window.render(G.QPixmap(window.size()))
                    for axis in axes:
                        view = axis.plot_view
                        ticks, _ = view.display_ticks("y", axis.rect())
                        assert len(ticks) == count and (ticks[0], ticks[-1]) == view.viewport[2:], (
                            height, axis.objectName(), axis.size(), ticks, view.viewport[2:]
                        )
            for axis in axes:
                assert axis.plot_view.spec.lines
                assert any(note.units == "data" for note in axis.plot_view.spec.annotations)
                axis.resize(640, 320)
                image = G.QPixmap(axis.size())
                image.fill(G.QColor("white"))
                axis.render(image)
            window.findChild(W.QPushButton, "exportResults").click()
            assert not notices and not window.status.text(), (notices, window.status.text())
            baseline = target.read_bytes()
            assert baseline == (reference / f"{name}-workflow-native.csv").read_bytes()
            edit_parameters(window, name)
            window.findChild(W.QPushButton, "exportResults").click()
            assert not notices and not window.status.text(), (notices, window.status.text())
            updated = target.read_bytes()
            assert updated != baseline
            assert updated == (reference / f"{name}-edited-native.csv").read_bytes()
        finally:
            window.close()
        print(f"PASS {name}: import, results, annotated plots, and default/edited native CSV bytes")
