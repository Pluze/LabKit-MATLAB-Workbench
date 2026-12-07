"""Verify source-compiled image measurement and exports in a standalone ROI bundle."""
import csv
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from apps.roi_analyzer.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice

application = W.QApplication([])
plan = json.loads(Path("apps/roi_analyzer/declaration.json").read_text())
with TemporaryDirectory(prefix="LabKit ROI ") as directory:
    folder = Path(directory)
    source = folder / "synthetic.png"
    image = G.QImage(40, 40, G.QImage.Format.Format_Grayscale8)
    image.fill(G.QColor(80, 80, 80))
    assert image.save(str(source))
    notices = []
    archive = folder / "roi-analyzer-project.mat"
    restore_path = archive
    save_path = archive

    def dialog(operation, *args):
        if operation == "chooseInputFile":
            return Choice(str(restore_path))
        assert operation == "chooseOutputFile"
        name = Path(args[-1]).name
        return Choice(str(save_path if name.endswith(".mat") else folder / name))

    window = declared_window(plan, ENTRIES, picker=lambda target: [str(source)],
                             dialog=dialog, notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), name
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    try:
        click("sourceImages_ChooseLabel")
        click("addRoi")
        editor = window.interactions["roiCenters"]
        axis = editor.axis
        axis.resize(700, 550)

        def pointer(event, point, buttons):
            left = C.Qt.MouseButton.LeftButton
            screen = editor.map_point(editor.area(), point, to_screen=True)
            mouse = G.QMouseEvent(event, screen, screen, left, buttons, C.Qt.KeyboardModifier.NoModifier)
            application.sendEvent(axis, mouse)

        center = editor.endpoints()[0]
        target = [23., 24.]
        pointer(C.QEvent.Type.MouseButtonPress, center, C.Qt.MouseButton.LeftButton)
        pointer(C.QEvent.Type.MouseButtonRelease, target, C.Qt.MouseButton.NoButton)
        assert not window.status.text(), window.status.text()
        np.testing.assert_allclose(editor.endpoints(), [target], atol=1e-10, rtol=0)

        click("measureRois")
        click("exportCsv")
        with (folder / "roi_measurements.csv").open(newline="") as stream:
            row, = csv.DictReader(stream)
        assert float(row["Mean"]) == 80 and int(row["PixelCount"]) == 20**2
        assert float(row["Integrated"]) == 80 * 20**2
        assert (float(row["CentroidX"]), float(row["CentroidY"])) == (23.5, 24.5)
        click("exportParameters")
        parameters = json.loads((folder / "roi-analysis-parameters.json").read_text())
        assert parameters["format"] == "roi_analyzer.parameters"
        assert parameters["formatVersion"] == 1
        if find_spec("mat_objects") is not None:
            click("saveProject")
            assert archive.is_file()
            saved_size = archive.stat().st_size
            save_path = folder / "separate project folder" / archive.name
            save_path.parent.mkdir()
            click("saveProject")
            assert save_path.is_file()
            restore_path = save_path
            click("openProject")
            assert window.state["project"]["inputs"]["sources"]["path"] == str(source)
            restore_path = archive
            if len(sys.argv) > 1:
                restore_path = folder / "native-project.mat"
                copyfile(sys.argv[1], restore_path)
            pointer(C.QEvent.Type.MouseButtonPress, target, C.Qt.MouseButton.LeftButton)
            pointer(C.QEvent.Type.MouseButtonRelease, [25., 26.], C.Qt.MouseButton.NoButton)
            np.testing.assert_allclose(editor.endpoints(), [[25., 26.]], atol=1e-10, rtol=0)
            click("openProject")
            np.testing.assert_allclose(editor.endpoints(), [target], atol=1e-10, rtol=0)
            click("exportCsv")
            with (folder / "roi_measurements.csv").open(newline="") as stream:
                restored, = csv.DictReader(stream)
            assert restored == row
            assert archive.stat().st_size == saved_size
            print("PASS packaged ROI MAT save and reopen with restored measurement table")
        assert not window.isVisible()
    finally:
        window.close()
print("PASS packaged ROI image import, center drag, measurement oracle, CSV and parameter JSON")
