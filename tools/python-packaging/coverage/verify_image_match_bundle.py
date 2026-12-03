"""Exercise Image Match through the extracted bundle's hidden Qt callbacks."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtWidgets as W

from compiled_image_match import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice, read_image, write_image

METHODS = ("Balanced", "White balance", "Tone only", "Protected tone", "Lab style", "Histogram")


def verify(folder):
    x, y = np.meshgrid(np.linspace(0, 1, 33), np.linspace(0, 1, 25))
    files = {"referenceImage": folder / "reference.png", "sourceImages": folder / "source.png"}
    reference = np.stack((.28 + .49 * y, .17 + .61 * x, .30 + .43 * x * y), axis=-1)
    source = np.stack((.12 + .65 * x, .21 + .52 * y, .13 + .45 * x * y), axis=-1)
    for key, image in zip(files, (reference, source), strict=True):
        write_image(np.rint(image * 255).astype(np.uint8), str(files[key]))
    notices = []
    window = declared_window(
        json.loads(Path("image_match.json").read_text()), ENTRIES,
        picker=lambda kind: [str(files[kind])],
        dialog=lambda *_: Choice(str(folder)),
        notice=lambda *args: notices.append(args),
    )

    def click(key):
        button = window.findChild(W.QPushButton, key)
        assert button is not None, key
        button.click()
        assert not window.status.text(), (key, window.status.text())

    def steps():
        return window.state["project"]["annotations"]["steps"]

    try:
        click("referenceImage_ChooseLabel")
        click("sourceImages_ChooseLabel")
        selector = window.controls["matchMethod"]
        assert tuple(selector.itemText(i) for i in range(selector.count())) == METHODS
        for method in METHODS:
            selector.setCurrentText(method)
            selector.textActivated.emit(method)
            click("applyMatch")
            assert [step["matchMethod"] for step in steps()] == [method]
            click("undoHistory")
            assert not steps()
        click("applyMatch")
        click("applyMatch")
        assert [step["matchMethod"] for step in steps()] == [METHODS[-1]] * 2
        click("undoHistory")
        assert len(steps()) == 1
        click("chooseOutputFolder")
        click("exportImages")
        with (folder / "image_match_manifest.csv").open(newline="", encoding="utf-8") as stream:
            row, = csv.DictReader(stream)
        assert Path(row["OutputImage"]) == folder / "source_matched.png"
        assert read_image(row["OutputImage"]).shape == source.shape
        assert row["Status"] == "saved" and row["StepCount"] == "1"
        click("exportImages")
        assert (folder / "source_matched_001.png").is_file()
        assert (folder / "image_match_manifest_001.csv").is_file()
        assert not notices, notices
    finally:
        window.close()


app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit Image Match ") as target:
    verify(Path(target))
print("PASS packaged Image Match import, six match/undo actions, PNG and CSV export")
