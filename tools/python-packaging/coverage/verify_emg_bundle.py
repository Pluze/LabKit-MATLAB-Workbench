"""Exercise synthetic CSV import, pair editing, analysis and export from an EMG bundle."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtWidgets as W
from scipy.io import savemat

from acq_fixture import write_acq
from apps.emg_review.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis


app = W.QApplication([])
with TemporaryDirectory() as folder:
    source = Path(folder) / "synthetic recording.csv"
    output = Path(folder) / "synthetic results.csv"
    fs = 256
    t = np.arange(fs) / fs
    baseline = 7 + 2 * np.sin(2 * np.pi * 48 * t)
    activity = -5 + 4 * np.sin(2 * np.pi * 80 * t)
    values = np.r_[baseline, activity, activity, baseline]
    np.savetxt(source, np.column_stack((np.arange(values.size) / fs, values)),
               delimiter=",", header="time_s,EMG", comments="")
    notices = []
    window = declared_window(json.loads(Path("apps/emg_review/declaration.json").read_text()), ENTRIES,
                             picker=lambda *_: [str(source)], dialog=lambda *_: Choice(str(output)),
                             notice=lambda *args: notices.append(args))

    def click(name):
        window.findChild(W.QPushButton, name).click()
        assert not window.status.text(), window.status.text()

    def edit(name, value):
        control = window.controls[name]
        control.setValue(value)
        control.editingFinished.emit()
        assert not window.status.text(), window.status.text()

    try:
        click("recording_ChooseLabel")
        assert window.state["session"]["sourceStatus"] == "Format delimited_text"
        click("analyze")
        assert notices and "unmarked pair" in notices[-1][1]
        notices.clear()
        edit("activityStart", 1)
        click("addPair")
        edit("activityStart", 2)
        edit("baselineStart", 3)
        click("analyze")
        result = window.state["session"]["result"]
        peaks = np.argmax(result["density"], axis=0)
        np.testing.assert_array_equal(result["frequency"][peaks, 0], [48, 80])
        np.testing.assert_allclose(result["density"].sum(axis=0), [2, 8], rtol=0, atol=1e-12)
        assert any(axis.plot_view.spec.raster is not None for axis in window.findChildren(Axis))
        table = window.findChild(W.QTableWidget, "metrics")
        assert (table.rowCount(), table.columnCount()) == (2, 9)
        click("exportMetrics")
        with output.open(newline="", encoding="utf-8") as stream:
            reader = csv.reader(stream)
            assert next(reader) == [
                "Pair", "BaselineStart_s", "BaselineEnd_s", "ActivityStart_s", "ActivityEnd_s",
                "BaselineRMS", "ActivityRMS", "SNR_dB", "Contrast_dB", "Channel", "Unit", "SampleRate_Hz",
                "MeasurementBand",
            ]
            rows = list(reader)
        assert len(rows) == 2 and not notices
        assert all(row[9:] == ["EMG", "", "256", "As recorded"] for row in rows)
        np.testing.assert_allclose([list(map(float, row[:9])) for row in rows],
                                   [[1, 0, 1, 1, 2, np.sqrt(2), np.sqrt(8), 10*np.log10(3), 20*np.log10(2)],
                                    [2, 3, 4, 2, 3, np.sqrt(2), np.sqrt(8), 10*np.log10(3), 20*np.log10(2)]],
                                   rtol=0, atol=1e-12)
        click("removePair")
        assert not np.size(window.state["session"]["result"])
        source = Path(folder) / "synthetic bursts.ACQ"
        fs = 2000
        phase = np.tile([-1., 1.], fs // 2)
        bursts = (phase[:, None] * [2, 8, 2, 8]).ravel(order="F")
        write_acq(source, bursts)
        click("recording_ChooseLabel")
        assert window.state["session"]["sourceStatus"] == "Format biopac_acq"
        assert window.state["session"]["signal"]["fs"] == fs
        click("autoMark")
        np.testing.assert_allclose(window.state["session"]["pairs"], [[0, 1]], rtol=0, atol=1e-12)
        click("addPair")
        click("autoMark")
        np.testing.assert_allclose(window.state["session"]["pairs"], [[0, 1], [2, 3]], rtol=0, atol=1e-12)
        click("analyze")
        result = window.state["session"]["result"]
        np.testing.assert_allclose(result["metrics"]["SNR_dB"], [10 * np.log10(15)] * 2, rtol=0, atol=1e-12)
        click("exportMetrics")
        with output.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 2 and all(row["Channel"] == "Wave" and row["Unit"] == "mV"
                                      and row["SampleRate_Hz"] == "2000" for row in rows)
        click("addPair")
        click("autoMark")
        assert notices and "No unused sustained activity" in notices[-1][1]
        np.testing.assert_allclose(window.state["session"]["pairs"], [[0, 1], [2, 3], [0, 0]], rtol=0, atol=1e-12)
        notices.clear()
        source = Path(folder) / "synthetic bursts.mat"
        savemat(source, {"data": (.25 - .125 * bursts)[:, None], "isi": .5, "isi_units": "ms",
                         "labels": np.array(["MAT Wave"], dtype=object), "units": "mV"})
        click("recording_ChooseLabel")
        session = window.state["session"]
        assert session["sourceStatus"] == "Format biopac_mat", session["sourceStatus"]
        np.testing.assert_allclose(session["signal"]["fs"], fs, rtol=64 * np.finfo(float).eps, atol=0)
        click("autoMark")
        click("analyze")
        np.testing.assert_allclose(window.state["session"]["result"]["metrics"]["SNR_dB"],
                                   [10 * np.log10(15)], rtol=0, atol=1e-12)
        click("exportMetrics")
        with output.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 1 and rows[0]["Channel"] == "MAT Wave" and rows[0]["Unit"] == "mV"
        assert not notices
    finally:
        window.close()
print("PASS packaged EMG CSV, ACQ and BIOPAC MAT workflows")
