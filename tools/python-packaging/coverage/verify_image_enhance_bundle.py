"""Verify a packaged Image Enhance workflow against a MATLAB PNG fixture."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtTest, QtWidgets as W

from apps.image_enhance.compiled import ENTRIES
from declared_runtime import declared_window
from image_files import read_image, write_image
from matlab_subset import Choice
from workbench import Axis

app = W.QApplication([])
notices = []

with TemporaryDirectory(prefix="LabKit enhancement export ") as folder:
    folder = Path(folder)
    source = folder / "paper.png"
    x, y = np.meshgrid(np.arange(1, 73), np.arange(1, 55))
    pixels = (np.stack((3 * x + y, x + 4 * y, 2 * x + 2 * y), axis=-1) % 255).astype(np.uint8)
    write_image(pixels, str(source))
    window = declared_window(
        json.loads(Path("apps/image_enhance/declaration.json").read_text()), ENTRIES,
        picker=lambda _: [str(source)], dialog=lambda *_: Choice(str(folder)),
        notice=lambda *args: notices.append(args),
    )
    def click(control):
        widget = window.findChild(W.QPushButton, control)
        assert widget is not None, control
        widget.click()
        assert not window.status.text(), (control, window.status.text(), notices)

    def choose(control, text):
        widget = window.controls[control]
        widget.setCurrentText(text)
        widget.textActivated.emit(text)
        assert not window.status.text(), (control, window.status.text(), notices)

    def annotation():
        return window.state["project"]["annotations"]["items"][0]

    try:
        click("sourceImages_ChooseLabel")
        files = window.findChild(W.QWidget, "sourceImages")
        assert files.height() == window.layout_policy["FileListNoStatusHeight"], files.height()
        assert window.state["session"]["cache"]["item"]["image"].shape == (54, 72, 3)
        checkbox = window.controls["batchMode"]
        if checkbox.isChecked():
            checkbox.click()
        choose("toolKind", "Brightness/contrast")
        window.sliders["toolAmount"][1](18)
        window.sliders["toolSecondary"][1](24)
        click("applyTool")
        assert len(annotation()["steps"]) == 1
        choose("toolKind", "White ROI calibration")
        click("setWhiteRoi")
        editor = window.interactions["whiteRoi"]
        axis = window.findChild(Axis, "image")
        axis.resize(620, 450)
        area = editor.area()
        original = np.asarray(annotation()["whiteRoi"]).reshape(-1)
        x, y, width, height = original
        start = editor.map_point(area, (x + width / 2, y + height / 2), to_screen=True).toPoint()
        stop = editor.map_point(area, (x + width / 2 + 3, y + height / 2 + 4), to_screen=True).toPoint()
        QtTest.QTest.mousePress(axis, C.Qt.MouseButton.LeftButton, pos=start)
        QtTest.QTest.mouseRelease(axis, C.Qt.MouseButton.LeftButton, pos=stop)
        assert not window.status.text(), window.status.text()
        np.testing.assert_allclose(np.asarray(annotation()["whiteRoi"]).reshape(-1),
                                   original + [3, 4, 0, 0], atol=.25)
        click("applyTool")
        assert len(annotation()["steps"]) == 2
        click("undoHistory")
        assert len(annotation()["steps"]) == 1
        window.controls["preview"].buttons["Before | After"].click()
        choose("exportFormat", "PNG")
        click("chooseOutputFolder")
        click("exportImages")
        output = folder / "paper_enhanced.png"
        # R2025a oracle: applyStep(double(pixels)./255,
        # makeStep("Brightness/contrast", 18, 24, 0), struct()), then imwrite.
        exported = read_image(str(output))
        assert exported.shape == pixels.shape and exported.dtype == np.uint8
        assert sha256(exported.tobytes()).hexdigest() == (
            "a9a227844c6f0d4106c81cb6c254e1cbeb9f3eced5dd978ef226e4995f10bd74")
        with (folder / "image_enhance_manifest.csv").open(newline="", encoding="utf-8") as stream:
            row, = csv.DictReader(stream)
        assert row["Status"] == "saved" and row["StepCount"] == "1"
        black = np.zeros((54, 72, 3), dtype=np.uint8)
        write_image(black, str(source))
        click("exportImages")
        second = folder / "paper_enhanced_001.png"
        assert np.any(read_image(str(second)) != read_image(str(output)))
        second.unlink()
        click("exportImages")
        assert second.is_file()
        assert not notices, notices
    finally:
        window.close()
print("PASS packaged Image Enhance import, ROI gesture, undo and native PNG parity")
