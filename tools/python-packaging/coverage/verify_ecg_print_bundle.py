"""Drive ECG analysis and prepared ROI export in an extracted package."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from matio import load_from_mat
import numpy as np
from PySide6 import QtGui, QtWidgets as W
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
        window.resize(1440, 900)
        window.layout().setGeometry(window.rect())
        image = QtGui.QPixmap(window.size())
        window.render(image)
        choose = window.findChild(W.QPushButton, "recording_ChooseLabel")
        assert choose is not None and not choose.isHidden()
        assert not window.findChild(W.QPushButton, "recording_FolderLabel")
        assert window.findChild(W.QListWidget, "recording_list").isHidden()
        assert window.findChild(W.QDoubleSpinBox, "roiStart_entry") is not None
        for index in range(window.pages.count()):
            window.pages.setCurrentIndex(index)
            window.render(image)
            assert window.pages.currentWidget().horizontalScrollBar().maximum() == 0, window.pages.tabText(index)
        window.pages.setCurrentIndex(0)
        assert "exportRegionWorkspace" in window.nodes
        window.commit(window.nodes["timeColumn"], "valueChanged", "Time")
        window.commit(window.nodes["timeUnit"], "valueChanged", "seconds")
        with patch.object(W.QFileDialog, "getOpenFileName", return_value=(str(source), "")):
            click("recording_ChooseLabel")
        click("refreshImport")
        start = window.findChild(W.QDoubleSpinBox, "roiStart_entry")
        original = start.value()
        selected = min(start.maximum(), original + 0.1)
        assert selected > original and start.isEnabled()
        start.setValue(selected)
        start.editingFinished.emit()
        np.testing.assert_allclose(window.state["project"]["parameters"]["roiStart"], selected, atol=1e-12)
        start.setValue(original)
        start.editingFinished.emit()
        np.testing.assert_allclose(window.state["project"]["parameters"]["roiStart"], original, atol=1e-12)
        click("analyze")
        window.resize(880, 680)
        window.layout().setGeometry(window.rect())
        window.render(QtGui.QPixmap(window.size()))
        assert (window.width(), window.height()) == (880, 680), window.minimumSizeHint()
        cache = window.state["session"]["cache"]
        result = cache["ecgNext"]
        assert result["ok"] and np.size(result["rPeaks"]) == 41
        np.testing.assert_allclose(np.ravel(cache["signal"]["values"]), raw, atol=1e-12, rtol=0)
        with (patch.object(W.QFileDialog, "getSaveFileName", return_value=(str(output), "MAT files (*.mat)")),
              patch.object(W.QMessageBox, "information")):
            click("exportRegionFile")

        region = load_from_mat(output, add_table_attrs=True)["ecgAnalysisRegion"]
        variable = stage / "variable.mat"
        with (patch.object(W.QFileDialog, "getSaveFileName", return_value=("", "")) as picker,
              patch.object(W.QMessageBox, "information") as notice):
            before = window.state
            click("exportRegionWorkspace")
            assert picker.call_args.args[2] == "ecgAnalysisRegion.mat"
            assert window.state is before and not notice.called and not variable.exists()
            picker.return_value = (str(variable), "MAT variable (*.mat)")
            click("exportRegionWorkspace")
            assert notice.called
        exported = load_from_mat(variable, add_table_attrs=True)["ecgAnalysisRegion"]
        assert region.equals(exported) and exported.index.name == region.index.name
        for field in ("Description", "varUnits"):
            np.testing.assert_equal(exported.attrs[field], region.attrs[field])
        details = exported.attrs["UserData"][0, 0]
        original = region.attrs["UserData"][0, 0]
        assert details.dtype.names == original.dtype.names
        for field in original.dtype.names:
            np.testing.assert_array_equal(details[field], original[field])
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
