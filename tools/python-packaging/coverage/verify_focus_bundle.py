"""Exercise the compiled Focus Stack workflow with an independent image oracle."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QListWidget, QMessageBox, QPushButton

import sys
sys.path.insert(0, "..")

from launcher import open_app


app = QApplication([])
manifest = json.loads(Path("../manifest.json").read_text(encoding="utf-8"))
window = open_app(manifest["apps"]["focus_stack"])


def press(action):
    button = window.findChild(QPushButton, action)
    assert button.isEnabled(), action
    button.click()
    assert not window.status.text(), (action, window.status.text())


def export(action, output):
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "")), \
            patch.object(QMessageBox, "information"):
        press(action)
    assert output.is_file(), output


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
    window.resize(1100, 720)
    window.layout().setGeometry(window.rect())
    app.processEvents()
    window.grab()
    panel = window.findChild(QListWidget, "sourceImages_list")
    select_all = window.findChild(QPushButton, "sourceImages_SelectAll")
    ancestor = select_all.parentWidget()
    while ancestor is not window.pages.currentWidget().widget():
        assert not ancestor.isHidden() and ancestor.rect().contains(
            select_all.mapTo(ancestor, select_all.rect().bottomRight())
        ), ancestor.objectName()
        ancestor = ancestor.parentWidget()
    panel.clearSelection()
    press("sourceImages_SelectAll")
    assert len(panel.selectedIndexes()) == 2
    first, second = (panel.visualItemRect(panel.item(index)) for index in range(2))
    assert first.height() == second.height() == 19, (first, second)
    assert first.bottom() + 1 == second.top(), (first, second)
    press("runFocusStack")
    result = window.state["session"]["cache"]["result"]
    assert result["ok"]
    assert result["fused"].shape == (height, width)
    np.testing.assert_allclose(result["fused"], intensity / 255, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(result["focusIndex"], np.ones((height, width)))
    np.testing.assert_array_equal(result["focusCoverage"], [1, 0])

    for action, name in (("exportFused", "fused.png"), ("exportFocusMap", "map.png"),
                         ("exportSummary", "summary.csv")):
        export(action, folder / name)

    fused = QImage(str(folder / "fused.png"))
    index = QImage(str(folder / "map.png"))
    for image in (fused, index):
        assert not image.isNull() and (image.width(), image.height()) == (width, height)
    assert fused.pixelColor(width // 2, height // 2).red() == intensity
    with (folder / "summary.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["SourceImage"] for row in rows] == ["first.png", "second.png"]
    assert [float(row["SelectedPixelFraction"]) for row in rows] == [1, 0]

    # Each plane has more local detail on a different side of the image.
    # Two-pixel checker blocks provide a reproducible synthetic texture.
    textured = folder / "textured"
    textured.mkdir()
    width, height = 128, 64
    y, x = np.indices((height, width))
    checker = np.where((x // 2 + y // 2) % 2 == 0, 1, -1)
    for name, contrast in (("first.png", 94 - x // 2), ("second.png", 29 + x // 2)):
        pixels = np.asarray(128 + contrast * checker, dtype=np.uint8)
        source = QImage(pixels.data, width, height, pixels.strides[0], QImage.Format.Format_Grayscale8)
        assert source.save(str(textured / name))
    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(textured)):
        press("sourceFolderChosen")
    assert not window.state["session"]["cache"]["result"]["ok"]
    press("runFocusStack")
    result = window.state["session"]["cache"]["result"]
    assert result["ok"]
    # Independent check well away from the transition. Exact transition and
    # coverage are the MATLAB R2025a reference using the Balanced defaults.
    np.testing.assert_array_equal(result["focusIndex"][10:-10, 10:35], 1)
    np.testing.assert_array_equal(result["focusIndex"][10:-10, 90:115], 2)
    first_plane_width = 66
    expected_index = np.broadcast_to(np.where(x[0] < first_plane_width, 1, 2), (height, width))
    np.testing.assert_array_equal(result["focusIndex"], expected_index)
    fractions = [first_plane_width / width, (width - first_plane_width) / width]
    np.testing.assert_array_equal(result["focusCoverage"], fractions)
    summary = folder / "textured-summary.csv"
    export("exportSummary", summary)
    with summary.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["SourceImage"] for row in rows] == ["first.png", "second.png"]
    assert [float(row["SelectedPixelFraction"]) for row in rows] == fractions

window.close()
print("PASS packaged Focus Stack exact ties, complementary details, folder replacement and verified exports")
