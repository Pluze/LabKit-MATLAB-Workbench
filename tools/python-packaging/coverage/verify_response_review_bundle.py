"""Verify extracted Response Review Stats controls, measurements and export."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtWidgets as W

from apps.response_review_stats.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis

application = W.QApplication([])
plan = json.loads(Path("apps/response_review_stats/declaration.json").read_text())
with TemporaryDirectory(prefix="LabKit Response Review ") as directory:
    folder = Path(directory)
    source = folder / "segments.csv"
    with source.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Time_s", "Signal1", "Signal2"])
        writer.writerows((i / 1000, {6: 2, 10: -1}.get(i, 0), {7: 3, 11: -2}.get(i, 0))
                         for i in range(21))
    notices = []
    window = declared_window(plan, ENTRIES, picker=lambda target: [str(source)],
                             dialog=lambda *args: Choice(str(folder)),
                             notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), name
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    try:
        click("inputFile_ChooseLabel")
        axis = window.findChild(Axis, "main")
        assert axis.plot_view.spec.x_tick_rotation == 20
        for name in ("baselineWindowSec", "noiseWindowSec"):
            control = window.controls[name]
            for field, expected in zip(control.fields, [0., .003], strict=True):
                field.setValue(expected)
                field.editingFinished.emit()
                assert not window.status.text(), window.status.text()
            np.testing.assert_array_equal(window.state["project"]["parameters"][name], [0., .003])
        click("loadMetrics")
        selector = window.controls["preview"]
        selector.setCurrentText("Aligned")
        selector.textActivated.emit("Aligned")
        assert selector.currentText() == "Aligned" and not window.status.text(), window.status.text()
        assert "x" in axis.plot_view.spec.automatic_rulers
        assert axis.plot_view.spec.x_tick_rotation == 0
        ticks, _ = axis.plot_view.display_ticks("x")
        assert len(ticks) > 1 and all(0 <= tick <= .02 for tick in ticks), ticks
        assert len(axis.plot_view.spec.lines) == 2
        assert axis.plot_view.spec.legend_location == "northeastoutside"
        click("chooseOutputFolder")
        click("exportMetrics")
        with (folder / "response_review_metrics.csv").open(newline="") as stream:
            first, second = csv.DictReader(stream)
        assert [first["SegmentName"], second["SegmentName"]] == ["Signal1", "Signal2"]
        np.testing.assert_array_equal([float(row["PeakToPeak"]) for row in (first, second)], [3., 5.])
        np.testing.assert_array_equal([float(row["NoiseRMS"]) for row in (first, second)], [0., 0.])
        click("resetWorkflow")
        assert not window.state["session"]["cache"]["metrics"]
        assert not window.isVisible()
    finally:
        window.close()
print("PASS packaged Response Review range edits, aligned preview, metrics and CSV")
