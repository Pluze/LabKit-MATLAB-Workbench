"""Drive the extracted Image Match app with synthetic RGB images."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtWidgets as W

from apps.image_match.compiled import ENTRIES
from declared_runtime import declared_window
from image_files import read_image, write_image
from matlab_subset import Choice
from workbench import Axis

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit Image Match workflow ") as directory:
    folder = Path(directory)
    paths = {"referenceImage": folder / "reference.png", "sourceImages": folder / "source.png"}
    x, y = np.meshgrid(np.linspace(0, 1, 48), np.linspace(0, 1, 32))

    def rgb(*channels):
        return np.floor(255 * np.stack(channels, axis=-1) + .5).astype(np.uint8)

    write_image(rgb(x, .4 + .6 * y, .2 + .8 * (1 - x)), str(paths["referenceImage"]))
    write_image(rgb(.3 + .7 * x, y, .7 * (1 - x)), str(paths["sourceImages"]))
    notices = []

    def dialog(operation, *_):
        assert operation == "chooseOutputFolder"
        return Choice(str(folder))

    plan = json.loads(Path("apps/image_match/declaration.json").read_text(encoding="utf-8"))
    window = declared_window(plan, ENTRIES, picker=lambda target: [str(paths[target])], dialog=dialog,
                             notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), (name, window.status.text(), notices)
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    def choice(name):
        return window.controls[name]

    def choose(name, value):
        combo = choice(name)
        assert combo.findText(value) >= 0
        combo.setCurrentText(value)
        combo.textActivated.emit(value)
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    try:
        click("referenceImage_ChooseLabel")
        click("sourceImages_ChooseLabel")
        selector = choice("matchMethod")
        methods = ("Balanced", "White balance", "Tone only", "Protected tone", "Lab style", "Histogram")
        assert tuple(selector.itemText(i) for i in range(selector.count())) == methods
        for method in methods:
            choose("matchMethod", method)
            click("applyMatch")
            assert window.project["annotations"]["steps"][-1]["matchMethod"] == method
            click("undoHistory")
            assert not window.project["annotations"]["steps"]

        choose("matchMethod", "Tone only")
        for name, value in (("matchStrength", 80), ("toneStrength", 70), ("colorStrength", 60)):
            control = window.controls[name]
            control.setValue(value)
            assert window.project["parameters"][name] == value
        click("applyMatch")
        preview = window.controls["preview"]
        preview.setCurrentText("Before | After")
        preview.textActivated.emit("Before | After")
        assert window.state["session"]["view"]["previewMode"] == "Before | After"
        axis = window.findChild(W.QWidget, "preview").findChild(Axis, "image")
        raster = axis.plot_view.spec.raster
        assert not raster.isNull() and raster.width() > 48 and raster.height() == 32

        click("applyMatch")
        assert len(window.project["annotations"]["steps"]) == 2
        click("undoHistory")
        assert len(window.project["annotations"]["steps"]) == 1
        click("chooseOutputFolder")
        click("exportImages")

        def export_path(name):
            with (folder / name).open(newline="", encoding="utf-8") as stream:
                row, = csv.DictReader(stream)
            assert row["Status"] == "saved" and row["StepCount"] == "1"
            return Path(row["OutputImage"])

        png = export_path("image_match_manifest.csv")
        output_pixels = read_image(str(png))
        assert png == folder / "source_matched.png" and output_pixels.shape == (32, 48, 3)
        if len(sys.argv) == 2:
            np.testing.assert_array_equal(output_pixels, read_image(sys.argv[1]))
            print("PASS packaged Image Match PNG pixels match MATLAB")
        choose("exportFormat", "JPEG")
        click("exportImages")
        first = export_path("image_match_manifest_001.csv")
        pixels = read_image(str(first))
        assert first.suffix.lower() in (".jpg", ".jpeg") and pixels.shape == (32, 48, 3)
        write_image(np.zeros((32, 48, 3), dtype=np.uint8), str(paths["referenceImage"]))
        click("exportImages")
        second = export_path("image_match_manifest_002.csv")
        assert not np.array_equal(pixels, read_image(str(second)))
        second.unlink()
        click("exportImages")
        assert second.is_file()
        paths["referenceImage"] = paths["sourceImages"]
        click("referenceImage_ChooseLabel")
        assert not window.project["results"]["resultManifestPath"]
        click("resetHistory")
        assert not window.project["annotations"]["steps"]
    finally:
        window.close()
print("PASS packaged Image Match six methods, undo, previews, PNG/JPEG, manifest, refresh and reset")
