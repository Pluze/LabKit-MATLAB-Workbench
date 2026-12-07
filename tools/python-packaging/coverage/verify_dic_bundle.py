"""Exercise DIC controls and exports from an extracted standalone package."""
import csv
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6 import QtGui as G, QtWidgets as W

from apps.dic_postprocess.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis


def compare_table(actual, expected):
    assert len(actual) == len(expected)
    for observed, wanted in zip(actual, expected, strict=True):
        assert observed[0] == wanted[0]
        for a, b in zip(observed[1:], wanted[1:], strict=True):
            assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-14), (a, b)


fixtures = Path(sys.argv[1]).resolve()
paths = {"matFile": "synthetic_2mm.mat", "referenceFile": "reference.png", "maskFile": "mask.png"}
application = W.QApplication([])
with TemporaryDirectory(prefix="LabKit DIC exports ") as folder:
    output = Path(folder)
    notices = []
    dialogs = []

    def dialog(operation, *args):
        dialogs.append(operation)
        target = output if operation == "chooseOutputFolder" else output / "summary.csv"
        return Choice(str(target))

    window = declared_window(json.loads(Path("apps/dic_postprocess/declaration.json").read_text()), ENTRIES,
                             picker=lambda target: [str(fixtures / paths[target])],
                             dialog=dialog, notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), name
        button.click()
        assert not window.status.text(), (name, window.status.text())
        assert not notices, (name, notices)

    try:
        for node in paths:
            click(node + "_ChooseLabel")
            assert window.findChild(W.QListWidget, node + "_list").count() == 1
        click("generate")
        table = window.findChild(W.QTableWidget, "resultTable")
        axes = {axis.objectName(): axis for axis in window.findChildren(Axis)}
        assert set(axes) == {"exx", "eyy"}
        for stage in (1, 2):
            if stage == 2:
                brightness = window.controls["brightness"]
                brightness.setValue(brightness.value() + 3)
                assert window.state["project"]["parameters"]["brightness"] == .15
            assert (table.rowCount(), table.columnCount()) == (5, 3)
            expected = list(csv.reader((fixtures / f"{stage}_summary.csv").read_text().splitlines()))
            shown = [[table.item(row, col).text() for col in range(3)] for row in range(5)]
            compare_table(shown, expected[1:])
            click("saveOverlays")
            click("exportSummary")
            assert dialogs == ["chooseOutputFolder", "chooseOutputFile"] * stage
            actual = list(csv.reader((output / "summary.csv").read_text().splitlines()))
            assert actual[0] == expected[0]
            compare_table(actual[1:], expected[1:])
            for role, axis in axes.items():
                reference = G.QImage(str(fixtures / f"{stage}_{role}.png"))
                image = G.QImage(str(output / f"overlay_{role}_2mm.png"))
                assert not image.isNull() and image.size() == reference.size()
                assert axis.plot_view.spec.raster.size() == image.size()
                for y in range(image.height()):
                    for x in range(image.width()):
                        assert image.pixel(x, y) == reference.pixel(x, y), (
                            stage, role, x, y, image.pixelColor(x, y).getRgb(),
                            reference.pixelColor(x, y).getRgb(),
                            window.state["project"]["parameters"]["brightness"],
                        )
                        assert axis.plot_view.spec.raster.pixel(x, y) == reference.pixel(x, y)
        color_min = window.controls["colorMin"]
        color_min.setValue(color_min.maximum())
        assert not window.status.text()
        assert table.rowCount() == 0
        assert all(axis.plot_view.spec.raster is None for axis in axes.values())
    finally:
        window.close()
print("PASS packaged DIC input controls, default/edited overlays, summary and exports")
