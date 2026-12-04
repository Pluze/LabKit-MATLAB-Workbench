"""Validate source-linked ECGNExT with the repository's independent noise oracle."""
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from link_matlab import link
from matlab_subset import accumulate_values, cross_correlation, discretize_values

root = Path(__file__).resolve().parents[3]
package = "ecg_print.analysisRun."
symbols = [package + name for name in ("ecgNextExtract", "ecgNextAnalysis")]
code, _ = link(symbols, [root / "apps/wearable/ecg_print"])
module = {}
exec(code, module)
extract, analyze = (module["ENTRIES"][symbol] for symbol in symbols)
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
