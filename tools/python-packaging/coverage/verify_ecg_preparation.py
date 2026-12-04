"""Exercise source-linked FIR and multirate ECG preparation."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from link_matlab import link

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reference", type=Path, nargs="?")
args = parser.parse_args()
root = Path(__file__).resolve().parents[3]
package = "ecg_print.analysisRun."
entries = [package + name for name in ("firDesign", "applyFir", "prepareSignal", "ecgNextBandpass")]
code, _ = link(entries, [root / "apps/wearable/ecg_print"])
scope = {}
exec(code, scope)
design_fir, apply_fir, prepare, bandpass = (scope["ENTRIES"][entry] for entry in entries)

# The existing MATLAB scientific spec uses this independent Butterworth oracle.
oracle = root / "tests/specs/apps/wearable/ecg_print/analysisRun/ecgNextOracle.mat"
reference = loadmat(oracle, variable_names=("raw", "bandpassed"))
np.testing.assert_allclose(bandpass(reference["raw"]), reference["bandpassed"], rtol=0, atol=2e-10)
native = json.loads(args.reference.read_text(encoding="utf-8")) if args.reference else None
for index, fs in enumerate((200, 1000, 2000)):
    time = np.arange(3 * fs + 1) / fs
    values = np.sin(2 * np.pi * 10 * time) + .2 * np.sin(2 * np.pi * 60 * time) + .2 * np.sin(2 * np.pi * 800 * time)
    if native:
        time, values = map(np.asarray, (native[index]["signal"]["time"], native[index]["signal"]["values"]))
    source = {"time": time[:, None], "values": values[:, None], "metadata": {}, "fs": fs}
    raw, filtered, preparation, detector = prepare(source, np.array([.5, 2.]), _m_nargout=4)
    np.testing.assert_array_equal(raw["time"].ravel(), np.arange(1501) / 1000)
    assert raw["fs"] == 1000 and raw["metadata"]["sourceStartSeconds"] == .5
    np.testing.assert_array_equal(preparation["sourceTimeRangeSeconds"], [.5, 2.])
    assert np.isfinite(filtered["values"]).all() and np.isfinite(detector["values"]).all()
    design = design_fir(fs, np.array([5., 20.]))
    taps = design["coefficients"].ravel()
    np.testing.assert_allclose(taps, taps[::-1], rtol=0, atol=1e-14)
    delay = int(design["groupDelaySamples"])
    if fs == 200:
        # Direct convolution is independent of the padded FFT application.
        work = np.pad(values, delay, mode="reflect", reflect_type="odd")
        direct = np.convolve(work, taps, mode="valid")
        np.testing.assert_allclose(apply_fir(source, design)["values"].ravel(), direct, rtol=0, atol=1e-12)
        bypass = design_fir(fs, np.array([0., fs / 2]))
        np.testing.assert_array_equal(apply_fir(source, bypass)["values"], source["values"])
    if native:
        native_preparation = native[index]["preparation"]
        assert preparation["resampling"] == native_preparation["resampling"]
        assert preparation["reflectionSeconds"] == native_preparation["reflectionSeconds"]
        observed = {"raw": raw, "filtered": filtered, "detector": detector}
        for label, record in observed.items():
            expected = native[index][label]
            np.testing.assert_array_equal(record["time"].ravel(), expected["time"])
            # Reuse the scientific spec's absolute Butterworth reference tolerance.
            np.testing.assert_allclose(record["values"].ravel(), expected["values"], rtol=0, atol=2e-10)
        expected = native[index]["fir"]
        np.testing.assert_allclose(taps, expected["coefficients"], rtol=0, atol=1e-14)
        assert delay == expected["groupDelaySamples"]
print("PASS source-linked FIR, direct convolution, independent Butterworth oracle and three sample rates")
if native:
    print("PASS MATLAB FIR coefficients and raw, filtered and detector samples")
