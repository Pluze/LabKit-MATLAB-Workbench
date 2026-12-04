"""Verify the source-linked peak detectors on synthetic ECG pulses."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link, runtime_requirements

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reference", type=Path, nargs="?")
args = parser.parse_args()

with TemporaryDirectory(prefix="LabKit ECG peaks ") as folder:
    path = Path(folder, "ecgPeakProbe.m")
    path.write_text("""function events = ecgPeakProbe(signal, opts)
events = labkit.biosignal.detectEcgPeaks(signal, opts);
end
""", encoding="utf-8")
    targets = set()
    code, _ = link(["ecgPeakProbe"], [path.parent], target_references=targets)
assert "mat" in runtime_requirements(targets)[1]
namespace = {}
exec(code, namespace)
detect = namespace["ENTRIES"]["ecgPeakProbe"]
fs = 100
time = np.arange(1001, dtype=float) / fs
pulse_times = np.arange(1, 10)
waveform = .03 * np.sin(2 * np.pi * 1.5 * time) + .01 * np.sin(2 * np.pi * 17 * time)
for pulse in pulse_times:
    waveform += np.exp(-((time - pulse) / .025) ** 2)
signal = {"fs": fs, "name": "ECG", "displayName": "ECG", "metadata": {}}
reference = json.loads(args.reference.read_text(encoding="utf-8")) if args.reference else None
if reference:
    time, waveform = map(np.asarray, (reference["signal"]["time"], reference["signal"]["values"]))
signal.update(time=time[:, None], values=waveform[:, None])
for index, method in enumerate(("local", "pan-tompkins", "qrs-streaming", "auto")):
    options = {"method": method, "polarity": "positive", "minDistanceSec": .5, "thresholdStd": 2}
    events = detect(signal, options)
    np.testing.assert_array_equal(np.ravel(events["index"]), pulse_times * fs + 1)
    np.testing.assert_array_equal(np.ravel(events["time"]), pulse_times)
    if reference:
        expected = reference["cases"][index]
        for name in ("index", "time", "amplitude"):
            np.testing.assert_array_equal(np.ravel(events[name]), np.ravel(expected[name]))
        # FFT and recursive filtering can accumulate different rounding error.
        for name in ("score", "threshold"):
            np.testing.assert_allclose(np.ravel(events[name]), np.ravel(expected[name]), rtol=1e-12, atol=1e-12)
        assert events["metadata"]["method"] == expected["metadata"]["method"]
    inverted = detect({**signal, "values": -signal["values"]}, {**options, "polarity": "negative"})
    np.testing.assert_array_equal(inverted["index"], events["index"])
    np.testing.assert_array_equal(inverted["amplitude"], -events["amplitude"])
print("PASS four source-linked ECG methods, prescribed peak times and inverted signals")
if reference:
    print("PASS MATLAB ECG peak positions, amplitudes, scores, thresholds and method selection")
