"""Verify the generated multi-file overlay and real Qt selection transactions."""
import json
import csv
from math import isclose, isnan
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from apps.chrono_overlay.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis


def compare_csv(actual, expected):
    with actual.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    with expected.open(newline="", encoding="utf-8") as stream:
        reference = list(csv.reader(stream))
    assert rows[0] == reference[0]
    for actual_row, expected_row in zip(rows[1:], reference[1:], strict=True):
        for left, right in zip(actual_row, expected_row, strict=True):
            try:
                actual_number, expected_number = float(left), float(right)
            except ValueError:
                assert left == right, (left, right)
            else:
                assert (isnan(actual_number) and isnan(expected_number)) or isclose(
                    actual_number, expected_number, rel_tol=1e-12, abs_tol=1e-15)


folder = Path(sys.argv[1])
doc = json.loads(Path("apps/chrono_overlay/declaration.json").read_text())
cases = json.loads((folder / "overlay-oracle.json").read_text())
app = W.QApplication([])
with TemporaryDirectory(prefix="Chrono Overlay ") as temp:
    destination = Path(temp) / "overlay result.csv"
    files = []
    notices = []
    reply = Choice(str(destination))
    runtime = declared_window(doc, ENTRIES, picker=lambda *_: files,
                              dialog=lambda *_: reply, notice=lambda *message: notices.append(message))
    choose = runtime.findChild(W.QPushButton, "files_ChooseLabel")
    export = runtime.findChild(W.QPushButton, "exportCurves")
    listing = runtime.findChild(W.QListWidget, "files_list")
    files[:] = [str(folder / "pulse set.DTA")]
    choose.click()
    files[:] = [str(folder / "pulseSet.DTA"), str(folder / "quiet.DTA"), files[0]]
    choose.click()
    assert not runtime.status.text(), runtime.status.text()
    assert listing.count() == 3
    assert len(listing.selectedItems()) == 3

    def select(indices):
        model = listing.selectionModel()
        rows = C.QItemSelection()
        for index in indices:
            item = model.model().index(index - 1, 0)
            rows.select(item, item)
        model.select(rows, C.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        assert runtime.state["session"]["selection"]["files"]["Indices"] == indices

    for index, case in enumerate(cases, 1):
        select(case["indices"])
        controls = runtime.controls
        controls["xAxis"].setCurrentText(case["options"]["xAxis"])
        controls["xAxis"].textActivated.emit(controls["xAxis"].currentText())
        for key in ("showLegend", "showGrid"):
            if controls[key].isChecked() != case["options"][key]:
                controls[key].click()
        slider = controls["lineWidth"]
        slider.setValue(round((case["options"]["lineWidth"] - 0.1) / 0.1))
        for axis in runtime.findChildren(Axis):
            axis.resize(600, 280)
            want = case["plot"][axis.objectName()]
            current = axis.plot_view.spec
            assert (current.title, current.x_label, current.y_label, current.grid) == (
                want["title"], want["xLabel"], want["yLabel"], want["grid"])
            assert isclose(current.line_width, case["options"]["lineWidth"], abs_tol=1e-12)
            assert list(current.legend) == want["legend"]
            assert all(isclose(a, b, abs_tol=1e-12)
                       for a, b in zip(axis.plot_view.viewport, want["viewport"], strict=True))
            for line, expected in zip(current.lines, want["lines"], strict=True):
                assert isclose(line.width, expected["width"], abs_tol=1e-12)
                assert all(isclose(a, b, abs_tol=1e-12) for a, b in zip(line.color, expected["color"], strict=True))
                for left, right in ((line.x, expected["x"]), (line.y, expected["y"])):
                    assert all(isclose(a, b, abs_tol=1e-12) for a, b in zip(left, right, strict=True))
            pixmap = G.QPixmap(axis.size())
            pixmap.fill(G.QColor("white"))
            axis.render(pixmap)
        export.click()
        assert not runtime.status.text(), runtime.status.text()
        compare_csv(destination, folder / f"overlay_expected_{index}.csv")
        print(f"PASS Overlay case {index}: native plots and selected CSV")
    prior_csv = destination.read_bytes()
    reply = Choice(str(destination), cancelled=True)
    export.click()
    assert destination.read_bytes() == prior_csv and not runtime.status.text()
    stable = runtime.state
    reply = Choice(str(Path(temp) / "missing parent" / "result.csv"))
    export.click()
    assert runtime.state is stable and runtime.status.text()
    assert destination.read_bytes() == prior_csv
    reply = Choice(str(destination))
    export.click()
    assert not runtime.status.text()
    compare_csv(destination, folder / "overlay_expected_3.csv")

    invalid = Path(temp) / "unsupported.DTA"
    invalid.write_text("synthetic invalid input")
    files[:] = [str(invalid)]
    choose.click()
    assert listing.count() == 3 and not runtime.status.text()
    assert notices and notices[-1][2] == "Unsupported files filtered"
    select([2])
    runtime.findChild(W.QPushButton, "files_RemoveLabel").click()
    assert listing.count() == 2
    assert [listing.item(i).text() for i in range(2)] == ["01 pulse set.DTA", "02 quiet.DTA"]
    runtime.findChild(W.QPushButton, "files_ClearLabel").click()
    assert listing.count() == 0
    assert all(not axis.plot_view.spec.lines for axis in runtime.findChildren(Axis))
    runtime.close()
    reopened = declared_window(doc, ENTRIES)
    assert reopened.findChild(W.QListWidget, "files_list").count() == 0
    assert all(not axis.plot_view.spec.lines for axis in reopened.findChildren(Axis))
    reopened.close()
print("PASS canceled export, failing export rollback, recovery, invalid input, and fresh reopen")
print("PASS append, deduplicate, select, remove and clear with shared file-list state")
