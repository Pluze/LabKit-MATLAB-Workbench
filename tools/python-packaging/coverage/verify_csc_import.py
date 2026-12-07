"""Exercise CSC file selection and rendering from an extracted Python package."""
import csv
import json
from math import isclose, isnan
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6 import QtWidgets as W

from apps.csc.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis

def compare_csv(actual, reference):
    with actual.open(newline="", encoding="utf-8") as received:
        with reference.open(newline="", encoding="utf-8") as expected:
            reader, oracle = csv.reader(received), csv.reader(expected)
            assert next(reader) == next(oracle)
            for row, (observed, wanted) in enumerate(zip(reader, oracle, strict=True), 2):
                for col, (left, right) in enumerate(zip(observed, wanted, strict=True), 1):
                    if left == right:
                        continue
                    a, b = float(left), float(right)
                    assert (isnan(a) and isnan(b)) or isclose(a, b, rel_tol=1e-12), (
                        actual.name, row, col, left, right)


fixture = Path(sys.argv[1]).resolve()
references = Path(sys.argv[2]).resolve()
application = W.QApplication([])
with TemporaryDirectory(prefix="CSC export ") as folder:
    destination = Path(folder) / "results.csv"
    notices = []
    window = declared_window(json.loads(Path("apps/csc/declaration.json").read_text()), ENTRIES,
                             picker=lambda *_: [str(fixture)],
                             dialog=lambda *_: Choice(str(destination)),
                             notice=lambda *message: notices.append(message))
    try:
        window.findChild(W.QPushButton, "files_ChooseLabel").click()
        assert not window.status.text(), window.status.text()
        assert window.findChild(W.QListWidget, "files_list").count() == 1
        table = window.findChild(W.QTableWidget, "cycleResults")
        assert (table.rowCount(), table.columnCount()) == (4, 6)
        axes = {axis.objectName(): axis.plot_view.spec for axis in window.findChildren(Axis)}
        assert set(axes) == {"top", "bottom"}
        assert all(spec.grid and len(spec.lines) == 8 for spec in axes.values())
        for button, name in (("exportResults", "results"), ("exportVoltageCurrent", "cv")):
            destination = Path(folder) / f"{name}.csv"
            window.findChild(W.QPushButton, button).click()
            assert not notices and not window.status.text(), (notices, window.status.text())
            compare_csv(destination, references / f"csc-reference-{name}.csv")
    finally:
        window.close()
print("PASS CSC import, four result rows, two plot axes and both CSV exports match MATLAB")
