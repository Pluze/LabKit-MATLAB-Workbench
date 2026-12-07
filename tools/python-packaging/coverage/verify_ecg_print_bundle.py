"""Drive ECG analysis and prepared ROI export in an extracted package."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from matio import load_from_mat
import numpy as np
from PySide6 import QtWidgets as W
from scipy.io import loadmat

import sys
sys.path.insert(0, "..")

from launcher import ROOT, decode_manifest, open_app

repo = Path(__file__).resolve().parents[3]
oracle = loadmat(repo / "tests/specs/apps/wearable/ecg_print/analysisRun/ecgNextOracle.mat")
raw = oracle["raw"].ravel()
fs = oracle["fs"].item()
application = W.QApplication([])
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())

def unexpected_notice(*args):
    raise AssertionError(f"Unexpected ECG Print dialog: {args[1:]}")


with (TemporaryDirectory(prefix="LabKit ECG Print ") as directory,
      patch.object(W.QMessageBox, "warning", side_effect=unexpected_notice),
      patch.object(W.QMessageBox, "critical", side_effect=unexpected_notice)):
    stage = Path(directory)
    source = stage / "synthetic ECG.csv"
    output = stage / "prepared ROI.mat"
    np.savetxt(source, np.column_stack((np.arange(raw.size) / fs, raw)), delimiter=",",
               header="Time,ECG", comments="")
    window = open_app(manifest["apps"]["ecg_print"])

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None, name
        button.click()
        assert not window.status.text(), (name, window.status.text())

    try:
        assert "exportRegionWorkspace" not in window.nodes
        window.commit(window.nodes["timeColumn"], "valueChanged", "Time")
        window.commit(window.nodes["timeUnit"], "valueChanged", "seconds")
        with patch.object(W.QFileDialog, "getOpenFileName", return_value=(str(source), "")):
            click("recording_ChooseLabel")
        click("refreshImport")
        click("analyze")
        cache = window.state["session"]["cache"]
        result = cache["ecgNext"]
        assert result["ok"] and np.size(result["rPeaks"]) == 41
        np.testing.assert_allclose(np.ravel(cache["signal"]["values"]), raw, atol=1e-12, rtol=0)
        with (patch.object(W.QFileDialog, "getSaveFileName", return_value=(str(output), "MAT files (*.mat)")),
              patch.object(W.QMessageBox, "information")):
            click("exportRegionFile")

        region = load_from_mat(output, add_table_attrs=True)["ecgAnalysisRegion"]
        assert region.index.name == "AnalysisTime"
        expected = cache["workingSignal"]
        assert len(region) == np.size(expected["values"])
        assert region.attrs["varUnits"][0] == "s"
        assert region.attrs["Description"] == "Samples from the most recent ECG Print analysis region"
        np.testing.assert_allclose(region.index.total_seconds(), np.ravel(expected["time"]),
                                   rtol=0, atol=np.spacing(np.max(expected["time"])))
        np.testing.assert_array_equal(region["RawSignal"], np.ravel(expected["values"]))
        np.testing.assert_array_equal(region["FilteredSignal"], np.ravel(cache["filteredSignal"]["values"]))
        np.testing.assert_array_equal(np.flatnonzero(region["DetectedPeak"]) + 1,
                                      np.ravel(cache["events"]["index"]))
    finally:
        window.close()
print("PASS packaged ECG Print import, 41 beats, and prepared ROI MAT export")
