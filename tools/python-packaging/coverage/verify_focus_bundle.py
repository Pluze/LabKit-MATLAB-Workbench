"""Exercise the compiled Focus Stack workflow with an independent image oracle."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from launcher import open_app


app = QApplication([])
manifest = json.loads(Path("manifest.json").read_text(encoding="utf-8"))
window = open_app(manifest["apps"]["focus_stack"])


def press(action):
    button = window.findChild(QPushButton, action)
    assert button.isEnabled(), action
    button.click()
    assert not window.status.text(), (action, window.status.text())


with TemporaryDirectory(prefix="Focus Stack workflow ") as temporary:
    folder = Path(temporary)
    inputs = folder / "inputs"
    inputs.mkdir()
    # Identical constant planes preserve intensity at every pixel. All focus
    # scores are exactly equal, so the first plane owns the entire index map.
    width, height, intensity = 40, 32, 96
    plane = QImage(width, height, QImage.Format.Format_Grayscale8)
    plane.fill(intensity)
    for name in ("first.png", "second.png"):
        assert plane.save(str(inputs / name))

    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(inputs)):
        press("sourceFolderChosen")
    press("runFocusStack")
    result = window.state["session"]["cache"]["result"]
    assert result["ok"]
    assert result["fused"].shape == (height, width)
    np.testing.assert_allclose(result["fused"], intensity / 255, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(result["focusIndex"], np.ones((height, width)))
    np.testing.assert_array_equal(result["focusCoverage"], [1, 0])

    for action, name in (("exportFused", "fused.png"), ("exportFocusMap", "map.png"),
                         ("exportSummary", "summary.csv")):
        output = folder / name
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")), \
                patch.object(QMessageBox, "information"):
            press(action)
        assert output.is_file(), output

    fused = QImage(str(folder / "fused.png"))
    index = QImage(str(folder / "map.png"))
    for image in (fused, index):
        assert not image.isNull() and (image.width(), image.height()) == (width, height)
    assert fused.pixelColor(width // 2, height // 2).red() == intensity
    with (folder / "summary.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["SourceImage"] for row in rows] == ["first.png", "second.png"]
    assert [float(row["SelectedPixelFraction"]) for row in rows] == [1, 0]

window.close()
print("PASS packaged Focus Stack folder import, exact-tie fusion and three verified exports")
