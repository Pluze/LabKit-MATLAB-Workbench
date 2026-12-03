"""Exercise CSC file selection and rendering from an extracted Python package."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6 import QtWidgets as W

from compiled_csc import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis

fixture = Path(sys.argv[1]).resolve()
application = W.QApplication([])
with TemporaryDirectory(prefix="CSC export ") as folder:
    destination = Path(folder) / "results.csv"
    notices = []
    window = declared_window(json.loads(Path("csc.json").read_text()), ENTRIES,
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
        window.findChild(W.QPushButton, "exportResults").click()
        assert not notices and not window.status.text(), (notices, window.status.text())
        with destination.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 4 and "CSCctFull_mCcm2" in rows[0]
    finally:
        window.close()
print("PASS CSC import, four result rows, two plot axes and results CSV")
