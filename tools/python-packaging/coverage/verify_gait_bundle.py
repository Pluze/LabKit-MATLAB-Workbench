"""Exercise a Gait archive from MATLAB through the selected-App bundle."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PySide6 import QtCore as C, QtWidgets as W
from apps.gait_analysis.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
app = W.QApplication([])
doc = json.loads(Path("apps/gait_analysis/declaration.json").read_text())
fixture = Path(__file__).resolve().parent / "references" / "gait"
archive = fixture / "video_marker_project.mat"
oracle = json.loads((fixture / "oracle.json").read_text(encoding="utf-8"))
notices = []
with TemporaryDirectory(prefix="LabKit gait outputs ") as output:
    window = declared_window(
        doc, ENTRIES, picker=lambda _: [str(archive)],
        notice=lambda *args: notices.append(args), dialog=lambda *_: Choice(output),
    )

    def click(key):
        widget = window.findChild(W.QPushButton, key)
        assert widget is not None, key
        widget.click()
        assert not window.status.text(), (key, window.status.text(), notices)

    def verify_rows(columns, rows):
        assert set(columns) == set(rows[0])
        for key in columns:
            expected = [row[key] for row in rows]
            actual = np.asarray(columns[key]).ravel()
            if all(value is None or isinstance(value, (bool, int, float)) for value in expected):
                np.testing.assert_allclose(actual.astype(float), np.asarray(expected, dtype=float),
                                           rtol=2e-13, atol=2e-12, equal_nan=True, err_msg=key)
            else:
                assert actual.tolist() == expected, key

    try:
        click("poseFile_ChooseLabel")
        pose = window.state["session"]["cache"]["pose"]
        assert pose["ok"]
        np.testing.assert_array_equal(pose["coords"], oracle["pose"]["coords"])
        np.testing.assert_array_equal(np.asarray(pose["pointNames"]).ravel(), oracle["pose"]["pointNames"])
        for key in ("smoothWindow", "detectionProminence", "detectionMinHeightSigma",
                    "minLiftOffIntervalSeconds", "minSwingFrames"):
            widget = window.controls[key]
            widget.setValue(oracle["opts"][key])
            widget.editingFinished.emit()
            assert not window.status.text(), (key, window.status.text(), notices)
        click("runAnalysis")
        result = window.state["project"]["results"]["analysis"]
        assert result["ok"], result["message"]
        verify_rows(result["frameTable"], oracle["frame"])
        verify_rows(result["stepTable"], oracle["step"])
        table = window.findChild(W.QTableWidget, "stepTable")
        assert table.rowCount() == len(oracle["step"])
        table.setCurrentCell(1, 0, C.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        assert not window.status.text(), window.status.text()
        assert window.state["session"]["selection"]["currentStepIndex"] == 2
        click("previousStep")
        click("nextStep")
        click("chooseOutputFolder")
        click("exportResults")
        for suffix, columns in (("coordinates", "coordinateTable"), ("frames", "frameTable"),
                                ("steps", "stepTable"), ("summary", "summaryTable")):
            with (Path(output) / f"{archive.stem}_{suffix}.csv").open(newline="", encoding="utf-8") as stream:
                header, *rows = csv.reader(stream)
            assert header == list(result[columns]), suffix
            assert len(rows) == len(next(iter(result[columns].values()))), suffix
        assert not notices, notices
    finally:
        window.close()
print("PASS packaged Gait native MAT import, native numerical parity, navigation and four exports")
