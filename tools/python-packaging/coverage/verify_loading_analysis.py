"""Verify translated loading analysis and its numerical primitives against MATLAB R2025a."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link, runtime_requirements
from matlab_numeric import matrix_rank
from matlab_values import Cell, CellRows, NumericalError, Text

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

with TemporaryDirectory(prefix="LabKit sparse system ") as directory:
    root = Path(directory)
    (root / "solveProbe.m").write_text(r"""function x = solveProbe(A, b)
x = sparse(A) \ b;
end
""", encoding="utf-8")
    source, _ = link(["solveProbe"], [root])
    scope = {}
    exec(source, scope)
    solve = scope["ENTRIES"]["solveProbe"]
    matrix = np.array([[3., -1.], [-1., 2.]])
    expected = np.array([[2.], [1.]])
    np.testing.assert_allclose(solve(matrix, matrix @ expected), expected, rtol=1e-14)
    np.testing.assert_allclose(solve(matrix, matrix), np.eye(2), atol=1e-14)
    with np.testing.assert_raises(NumericalError):
        solve(matrix, np.ones((3, 1)))
print("PASS compiled sparse square left division and right-hand side dimensions")


spacing = np.finfo(float).eps
near_singular = np.diag([1, 2 * spacing])
assert matrix_rank(near_singular) == 1
assert matrix_rank(near_singular, spacing) == 2


prefix = "mark10_monitor.analysis."
entry = prefix + "estimateInitialLength"
travel_profile, prepare_curve, compute = (prefix + name for name in ("travelProfile", "prepareCurve", "compute"))
app = Path(__file__).resolve().parents[3] / "apps/force_gauges/mark10_monitor"
targets = set()
source, _ = link([entry, travel_profile, prepare_curve, compute], [app], target_references=targets)
assert runtime_requirements(targets) == ({"matlab_numeric.py", "matlab_reductions.py"}, ["mat"])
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

# Independent motion and engineering references from Mark10AnalysisSpec.
parameters = dict(gaugeLength_mm=2, width_mm=2, thickness_mm=1,
                  crossSectionMode=Text("Length x width"), radius_mm=1, area_mm2=2,
                  geometryConfirmed=True, forceZero_N=0, travelZero_mm=0,
                  timeStart_s=0, timeEnd_s=14, excludeGlitches=False)
profile = scope["ENTRIES"][travel_profile]
curve = scope["ENTRIES"][prepare_curve]
time = np.arange(701)[:, None] / 50
quantized = 3 - .02 * np.floor(np.minimum(time, 10) * .1 / .02 + .5)
force = -.3 * np.maximum(time - 2, 0)
travel_settings = dict(mode=Text("Estimate speed"), speed_mm_min=0, contact_s=-1)
modeled = profile(time, force, quantized, travel_settings)
stroke, = modeled["strokes"]
np.testing.assert_allclose(stroke["speed_mm_min"], -6, atol=.03, rtol=0)
assert np.isnan(modeled["contact_s"]) and stroke["interval_s"][1] < 10.2
assert abs(stroke["anchorGap_mm"] - stroke["speed_mm_min"] / 60 * stroke["anchor_s"] - 3) < .01

parameters["travel"] = dict(mode=Text("Entered speed"), speed_mm_min=6, contact_s=2)
compression = curve(time, force, quantized, parameters, Text("Compression"))
sample_time = compression["time_s"]
assert sample_time[0, 0] == 2
moving = sample_time < 10
np.testing.assert_allclose(compression["strain"][moving], (sample_time[moving] - 2) * .05,
                           atol=1e-12, rtol=0)
np.testing.assert_allclose(compression["strain"][sample_time > 11], .4, atol=1e-12, rtol=0)

time = np.arange(801)[:, None] / 50
travel = (3 - .1 * np.minimum(time, 5) + .2 * np.minimum(np.maximum(time - 5, 0), 5)
          - .1 * np.minimum(np.maximum(time - 10, 0), 4))
quantized = .02 * np.floor(travel / .02 + .5)
parameters.update(travel=travel_settings, timeEnd_s=16)
modeled = profile(time, travel - 3, quantized, travel_settings, False, Text("Cyclic"))
np.testing.assert_allclose([stroke["speed_mm_min"] for stroke in modeled["strokes"]],
                           [-6, 12, -6], atol=.15, rtol=0)
cyclic = curve(time, travel - 3, quantized, parameters, Text("Cyclic"))
moving = ((time > 1) & (time < 4)) | ((time > 6) & (time < 9)) | ((time > 11) & (time < 13))
np.testing.assert_allclose(cyclic["gap_mm"][moving], travel[moving], atol=.005, rtol=0)
np.testing.assert_array_equal(cyclic["gap_mm"][time > 15], quantized[time > 15])
assert np.unique(cyclic["segment"]).size == 3

parameters.pop("travel")
parameters.update(gaugeLength_mm=10, windows=CellRows([Cell([True, "Region 1", 0, 20])]))
time = np.arange(101)[:, None] / 10
strain = np.linspace(0, .2, 101)[:, None]
for kind, direction in ((Text("Compression"), -1), (Text("Tension"), 1), (Text("Cyclic"), 1)):
    result = scope["ENTRIES"][compute](time, direction * 30 * strain, 10 + direction * 10 * strain,
                                        parameters, kind)
    np.testing.assert_allclose(result["curve"]["strain"], strain, atol=1e-12, rtol=0)
    np.testing.assert_allclose(result["rows"][0][8], 15, atol=1e-10, rtol=0)

print("PASS compiled Mark-10 quantized travel, cyclic branch boundaries and engineering slope")
