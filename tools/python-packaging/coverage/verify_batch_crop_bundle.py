"""Exercise packaged crop geometry, file export and manifest restore."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtTest, QtWidgets as W

from apps.batch_crop.compiled import ENTRIES
from declared_runtime import declared_window
from image_files import read_image, write_image
from matlab_subset import Choice
from workbench import Axis

app = W.QApplication([])
declaration = json.loads(Path("apps/batch_crop/declaration.json").read_text())
notices = []


def click(window, control):
    button = window.findChild(W.QPushButton, control)
    assert button is not None, control
    button.click()
    assert not window.status.text() and not notices, (control, window.status.text(), notices)


with TemporaryDirectory(prefix="LabKit crop export ") as directory:
    folder = Path(directory)
    source = folder / "grid.png"
    manifest = folder / "batch_crop_manifest.csv"
    x, y = np.meshgrid(np.arange(1, 25), np.arange(1, 19))
    pixels = np.stack((x, y, 3 * x + y), axis=-1).astype(np.uint8)
    write_image(pixels, str(source))

    window = declared_window(
        declaration, ENTRIES, picker=lambda _: [str(source)],
        dialog=lambda *_: Choice(str(folder)), notice=lambda *args: notices.append(args),
    )
    try:
        click(window, "images_ChooseLabel")
        window.sliders["cropWidth"][1](5)
        window.sliders["cropHeight"][1](3)
        editor = window.interactions["cropRoi"]
        axis = window.findChild(Axis, "main")
        axis.resize(640, 480)
        point = editor.map_point(editor.area(), (17, 13), to_screen=True).toPoint()
        QtTest.QTest.mouseClick(axis, C.Qt.MouseButton.LeftButton, pos=point)
        click(window, "chooseOutputFolder")
        click(window, "exportCrops")
        with manifest.open(newline="", encoding="utf-8") as stream:
            row, = csv.DictReader(stream)
        assert row["Status"] == "saved", row
        assert (int(row["OutputWidth_px"]), int(row["OutputHeight_px"])) == (5, 3)
        np.testing.assert_allclose([float(row["CenterX_px"]), float(row["CenterY_px"])],
                                   [17, 13], atol=.15, rtol=0)
        cropped = read_image(row["OutputImage"])
        # A 5-by-3 crop centred at MATLAB's one-based pixel (17, 13).
        np.testing.assert_array_equal(cropped, pixels[11:14, 14:19])
    finally:
        window.close()

    reopened = declared_window(
        declaration, ENTRIES, dialog=lambda *_: Choice(str(manifest)),
        notice=lambda *args: notices.append(args),
    )
    try:
        click(reopened, "restoreManifest")
        restored, = reopened.state["project"]["inputs"]["items"]
        np.testing.assert_allclose(np.asarray(restored["centerXY"]).ravel(), [17, 13], atol=.15, rtol=0)
        project = reopened.state["project"]
        assert project["parameters"]["cropWidth"] == 5
        assert project["parameters"]["cropHeight"] == 3
    finally:
        reopened.close()
print("PASS packaged Batch Crop import, click-to-center, PNG, CSV and restore")
