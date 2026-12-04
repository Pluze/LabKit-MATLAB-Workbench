"""Verify translated loading analysis and its numerical primitives against MATLAB R2025a."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link, runtime_requirements
from matlab_numeric import matrix_rank
from matlab_values import NumericalError, Text

with TemporaryDirectory(prefix="LabKit loading analysis ") as directory:
    root = Path(directory)
    (root / "loadingProbe.m").write_text("""function [maximum, included, valid] = loadingProbe(x, k)
maximum = cummax(x);
included = cummax(x, 'includenan');
valid = conv(x, k, 'valid');
end
""", encoding="utf-8")
    targets = set()
    source, _ = link(["loadingProbe"], [root], target_references=targets)
    assert runtime_requirements(targets) == ({"matlab_numeric.py"}, [])
    scope = {}
    exec(source, scope)
    probe = scope["ENTRIES"]["loadingProbe"]

    values = np.array([[np.nan, -2., np.nan, 1., np.nan]], dtype=np.float32)
    maximum, included, valid = probe(values, [[1], [1]], _m_nargout=3)
    np.testing.assert_array_equal(maximum, [[np.nan, -2, -2, 1, 1]])
    assert maximum.dtype == np.float32 and included.dtype == np.float32
    np.testing.assert_array_equal(included, np.full((1, 5), np.nan))
    assert valid.dtype == np.float32

    for values, expected in ((np.array([[1, 2, 3]]), [3, 5]),
                             (np.array([[1], [2], [3]]), [[3], [5]])):
        maximum, _, valid = probe(values, [[1, 1]], _m_nargout=3)
        np.testing.assert_array_equal(maximum, values)
        assert maximum.dtype == values.dtype
        np.testing.assert_array_equal(valid, expected)

    _, _, short = probe(np.array([[1], [2]], dtype=np.float32), [[1, 1, 1]], _m_nargout=3)
    assert short.shape == (0, 1) and short.dtype == np.float32

print("PASS compiled cumulative maxima and shape-preserving valid convolution")


spacing = np.finfo(float).eps
near_singular = np.diag([1, 2 * spacing])
assert matrix_rank(near_singular) == 1
assert matrix_rank(near_singular, spacing) == 2


entry = "mark10_monitor.analysis.estimateInitialLength"
app = Path(__file__).resolve().parents[3] / "apps/force_gauges/mark10_monitor"
targets = set()
source, _ = link([entry], [app], target_references=targets)
assert runtime_requirements(targets) == ({"matlab_numeric.py"}, ["mat"])
scope = {}
exec(source, scope)
estimate = scope["ENTRIES"][entry]

options = dict(forceZero_N=0, travelZero_mm=0, referenceStart_s=0, referenceEnd_s=12,
               contactTime_s=2, excludeGlitches=False)
time = np.arange(601)[:, None] / 50
for kind, direction in ((Text("Compression"), -1), (Text("Tension"), 1)):
    travel = 10 + direction * (time - 2) * .1
    force = direction * np.maximum((time - 2) * .1, 0) * .2
    result = estimate(time, force, travel, options, kind)
    # Analytic reference and tolerances from Mark10AnalysisSpec.extrapolatesBothDirections.
    np.testing.assert_allclose(result["length_mm"], 10, atol=1e-6, rtol=0)
    np.testing.assert_allclose(result["time_s"], 2, atol=1e-5, rtol=0)
    np.testing.assert_allclose(result["rSquared"], 1, atol=1e-12, rtol=0)

options.update(referenceEnd_s=8, contactTime_s=3)
time = np.arange(401)[:, None] / 50
travel = 10 + .1 * (3.2 - time)
depth = np.maximum(10 - travel, 0)
force = .003 + .0002 * time - (.08 * depth + .4 * depth**2) + .0001 * np.sin(31 * time)
force[99] = .3
# R2025a reference lengths for the force-scale cases in Mark10AnalysisSpec.
native_lengths = (9.99988600468392, 9.99989137297175, 9.9998913729717)
for scale, native_length in zip((.001, 1, 1000), native_lengths, strict=True):
    result = estimate(time, scale * force, travel, options, Text("Compression"))
    # Nearby fit windows can swap order for this nearly tied input. This band
    # admits their ~5e-6 mm spread, far below the 0.02 mm travel tick fixture.
    np.testing.assert_allclose(result["length_mm"], native_length, atol=1e-5, rtol=0)
    assert result["modelName"] == "Curved initial loading" and result["baselineCount"] == 161

try:
    estimate(time, np.zeros_like(time), travel, options, Text("Compression"))
except NumericalError as error:
    assert error.identifier == "mark10_monitor:analysis:ContactNotResolved", error
else:
    raise AssertionError("An unloaded trace must not produce a contact estimate")

print("PASS compiled Mark-10 analytic ramps, MATLAB curved-fit reference and unresolved-contact diagnostic")
