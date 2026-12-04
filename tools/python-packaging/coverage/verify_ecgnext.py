"""Validate source-linked ECGNExT with the repository's independent noise oracle."""
from pathlib import Path

import numpy as np
from scipy.io import loadmat
from PySide6 import QtWidgets as W

from link_matlab import link
from matlab_subset import accumulate_values, cross_correlation, discretize_values, struct
from plot_runtime import renderer_for_callback
from workbench import Axis

root = Path(__file__).resolve().parents[3]
package = "ecg_print.analysisRun."
symbols = [package + name for name in ("ecgNextExtract", "ecgNextAnalysis", "debugModel", "drawDebug")]
code, _ = link(symbols, [root / "apps/wearable/ecg_print"])
module = {}
exec(code, module)
extract, analyze, debug_model, draw_debug = (module["ENTRIES"][symbol] for symbol in symbols)
fixture = root / "tests/specs/apps/wearable/ecg_print/analysisRun/ecgNextOracle.mat"
oracle = loadmat(fixture, variable_names=("raw", "bandpassed", "fs", "rPeaks", "noise", "plotTime"))
raw, bandpassed, peaks = (oracle[name] for name in ("raw", "bandpassed", "rPeaks"))
fs = oracle["fs"].item()
time = np.arange(raw.size, dtype=float).reshape(-1, 1) / fs

np.testing.assert_array_equal(discretize_values([-1, 0, 1, 2, 3, np.nan], [0, 1, 2]),
                              [np.nan, 1, 2, 2, np.nan, np.nan])
np.testing.assert_array_equal(discretize_values([-np.inf, 0, np.inf], [-np.inf, 0, np.inf]), [1, 2, 2])
np.testing.assert_array_equal(accumulate_values([1, 1, 3], 2, [4, 1]), [[4], [0], [2], [0]])
correlation, lags = cross_correlation([[0], [1], [0]], [[1], [0], [0]], 2)
np.testing.assert_array_equal(correlation, [[0], [0], [0], [1], [0]])
np.testing.assert_array_equal(lags, [-2, -1, 0, 1, 2])

result = extract(raw, bandpassed, peaks, fs)
for field, expected in (("noise", "noise"), ("time", "plotTime")):
    np.testing.assert_allclose(result[field].ravel(), oracle[expected].ravel(), rtol=0, atol=1e-12)
peak_indices = peaks.astype(float).ravel()
midpoints = (peak_indices[:-1] + peak_indices[1:]) / 2
nearest = 1 + np.count_nonzero(np.rint(result["time"].ravel()[:, None] * fs + 1) >= midpoints, axis=1)
np.testing.assert_array_equal(result["beatIndex"].ravel(), nearest)
signal = {"values": raw, "time": time, "fs": fs, "metadata": {}}
source = analyze(signal, {**signal, "values": bandpassed}, {"index": peaks})
assert source["ok"]
assert source["noise"].shape == source["time"].shape == source["beatIndex"].shape == (oracle["noise"].size, 1)
np.testing.assert_allclose(source["noise"].ravel(), oracle["noise"].ravel(), rtol=0, atol=1e-12)
np.testing.assert_allclose(source["time"].ravel(), oracle["plotTime"].ravel(), rtol=0, atol=1e-12)
per_beat = source["perBeat"]
assert per_beat["NoiseSamples"].sum() == oracle["noise"].size
for index in np.flatnonzero(per_beat["Status"] == "complete"):
    samples = source["statisticsNoise"]["detrended"].ravel()[nearest == index + 1]
    rms = np.sqrt(np.mean(samples ** 2))
    peak = int(peaks.ravel()[index]) - 1
    amplitude = np.ptp(bandpassed[peak - 50:peak + 51])
    np.testing.assert_allclose(per_beat["NoiseRMS"][index], rms, rtol=0, atol=1e-12)
    np.testing.assert_allclose(per_beat["QRSPeakToPeak"][index], amplitude, rtol=0, atol=1e-12)
    np.testing.assert_allclose(per_beat["QRSNoiseDb"][index], 20 * np.log10(amplitude / (np.sqrt(8) * rms)),
                               rtol=0, atol=1e-12)
print("PASS compiled ECGNExT independent noise oracle, sample assignment and per-beat measurements")

application = W.QApplication([])
wrapper = W.QWidget()
layout = W.QVBoxLayout(wrapper)
names = ["raw", "template", "residual", "noise", "metricNoise", "beatNoise", "beatPeak", "beatSnr"]
for name in names:
    axis = Axis("")
    axis.setObjectName(name)
    layout.addWidget(axis)
render = renderer_for_callback(draw_debug, {"AxisIds": names, "Configuration": {"Layout": "stack"}})
axes = wrapper.findChildren(Axis)
for index, overlay in enumerate((False, True, False), start=1):
    model = debug_model(struct(ecgNext=[]), overlay)
    render(wrapper, model, index)()
    assert [axis.isHidden() for axis in axes] == [False] + [overlay] * 4 + [False] * 3
    assert all(axis.plot_view is not None for axis in axes)
    assert not axes[0].toolbar.isHidden()
populated = debug_model(struct(ecgNext=struct(**source, unit="mV"),
                               signal=struct(displayName="Synthetic ECG")), False)
for name in ("noise", "beatNoise", "beatPeak", "beatSnr"):
    trace = populated[name]
    assert trace["time"].shape == trace["values"].shape
    assert trace["values"].ndim == 2 and trace["values"].shape[1] == 1
render(wrapper, populated, 4)()
noise_line, = axes[names.index("noise")].plot_view.spec.lines
np.testing.assert_allclose(noise_line.x, oracle["plotTime"].ravel(), rtol=0, atol=1e-12)
np.testing.assert_allclose(noise_line.y, oracle["noise"].ravel(), rtol=0, atol=1e-12)
assert all(axis.plot_view.spec.lines for axis in axes)
wrapper.close()
print("PASS compiled ECGNExT populated separate traces match the independent noise oracle")
print("PASS compiled ECGNExT empty debug renderer, overlay layout and restoration")
