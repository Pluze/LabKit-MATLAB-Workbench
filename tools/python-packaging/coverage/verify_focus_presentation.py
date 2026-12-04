"""Exercise common text rules and the original Focus Stack empty presentation."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Cell, NumericalError, StructVector, Text

root = Path(__file__).resolve().parents[3] / "apps" / "image_measurement" / "focus_stack"
entry = "focus_stack.workbench.present"
details_entry = "focus_stack.focusPreview.details"
scientific_entry = "focus_stack.analysisRun.computeFocusStack"
with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "textProbe.m").write_text(
        """function [padded, chars, columns, mixed, name] = textProbe(path)
padded = compose("%03d", [7 12]);
chars = compose('%03d', 7);
columns = compose("%03d", reshape([7 12], 2, 1));
mixed = compose("%s=%0.2f", "gain", 1.5);
name = labkit.image.displayName(path);
end
"""
    )
    (source / "convolutionProbe.m").write_text(
        """function [edge, singleOutput, singleEmpty, dataMissing] = convolutionProbe()
edge = conv2([1 2; 3 4], [NaN 1; 1 1], "same");
singleOutput = conv2(single([1 2; 3 4]), [1 2], "same");
singleEmpty = conv2(zeros(0, 2, "single"), [1 2], "same");
dataMissing = conv2([1 NaN; 3 4], [0 2; 3 0], "same");
end
""", encoding="utf-8")
    code, _ = link([entry, scientific_entry, details_entry, "textProbe", "convolutionProbe"], [root, source])
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]
padded, chars, columns, mixed, name = entries["textProbe"]("folder/synthetic.frame.tif")
np.testing.assert_array_equal(padded, ["007", "012"])
np.testing.assert_array_equal(columns, [["007"], ["012"]])
assert isinstance(chars, Cell) and chars == ["007"] and chars.shape == (1, 1)
assert type(mixed) is Text and mixed == "gain=1.50"
assert type(name) is Text and name == "synthetic.frame.tif"
assert entries["textProbe"]("folder/")[-1] == "folder/"
assert entries["textProbe"](7)[-1] == "7"
try:
    entries["textProbe"](np.array(["a", "b"]))
except NumericalError as error:
    assert error.identifier == "labkit:image:InvalidPath"
else:
    raise AssertionError("Multiple paths accepted as one display name")

edge, single_output, single_empty, data_missing = entries["convolutionProbe"]()
np.testing.assert_array_equal(edge, [[np.nan, 6], [7, 4]])
np.testing.assert_array_equal(data_missing, [[np.nan, np.nan], [12, 0]])
np.testing.assert_array_equal(single_output, [[4, 4], [10, 8]])
assert single_output.dtype == single_empty.dtype == np.float32 and single_empty.shape == (0, 2)
print("PASS compiled conv2 overlap, nonfinite propagation and single-precision output")

state = {"project": {"inputs": {"sources": StructVector()}, "results": {}},
         "session": {"cache": {"images": Cell(), "result": {"ok": False},
                               "sourcePaths": np.empty((0, 1), dtype=str),
                               "plotViewRevision": 0}}}
snapshot = entries[entry](state)
operations = {(item["kind"], item["target"]): item["value"] for item in snapshot.operations}
for button in ("runFocusStack", "exportFused", "exportFocusMap", "exportSummary"):
    assert operations["enabled", button] is False
assert operations["value", "sourceLocation"] == "No images loaded"
assert operations["text", "details"] == "Load a focus image folder or select image files to begin."
table = operations["tableData", "resultTable"]
assert table["Columns"] == ["Metric", "Value"] and len(table["Data"]) == 7
assert all(row[1] == "-" for row in table["Data"])
assert operations["renderPlot", "preview"]["Model"]["result"] == {"ok": False}
print("PASS generated formatting, image display names and original Focus Stack empty presentation")

compute = entries[scientific_entry]
for shape in ((1, 1), (1, 5), (5, 1), (2, 2)):
    image = np.full(shape, .4)
    result = compute(Cell([image, image]))
    assert result["ok"]
    np.testing.assert_allclose(result["fused"], image, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(result["focusIndex"], np.ones(shape))
    np.testing.assert_array_equal(result["focusCoverage"], [1, 0])
print("PASS identical singleton and small images preserve intensity, shape and first focus slice")

details = entries[details_entry](result, np.array(["first.png", "second.png"]), Cell(["Aligned", "Checked"]))
assert details.shape == (1, 10)
assert details[5:] == ["  1. first.png: 100.00%", "  2. second.png: 0.00%",
                       "Registration:", "Aligned", "Checked"]
print("PASS generated Focus Stack result details preserve ordered cell assignments")

def report_kernel_roundoff(reference_path):
    """Compare each operation using the same native input to isolate roundoff."""
    from scipy.io import loadmat

    from matlab_numeric import convolve_same, interpolate_grid

    native = loadmat(reference_path)
    kernel = native["kernel"]

    def compare(name, actual):
        delta = np.abs(actual - native[name])
        print(f"{name}: {np.count_nonzero(delta)} of {delta.size} values differ, "
              f"largest absolute difference {delta.max():.3g}")

    def planes(operation, values):
        return np.stack([operation(plane) for plane in np.moveaxis(values, 2, 0)], axis=2)

    def resize(plane, shape):
        rows, columns = plane.shape
        x, y = np.meshgrid(np.linspace(1, columns, shape[1]), np.linspace(1, rows, shape[0]))
        return interpolate_grid(plane, x, y, "linear")

    compare("horizontal", planes(lambda plane: convolve_same(plane, kernel, "same"), native["images"]))
    compare("vertical", planes(lambda plane: convolve_same(plane, kernel.T, "same"), native["horizontal"]))
    compare("reduced", planes(lambda plane: resize(plane, native["reduced"].shape[:2]), native["vertical"]))
    compare("expanded", planes(lambda plane: resize(plane, native["expanded"].shape[:2]), native["reduced"]))
    compare("energy", np.float_power(native["images"] - native["expanded"], 2))
    box = np.ones((5, 5))
    denominator = convolve_same(np.ones(native["energy"].shape[:2]), box, "same")
    compare("scores", planes(lambda plane: convolve_same(plane, box, "same") / denominator, native["energy"]))


parser = argparse.ArgumentParser(description=__doc__)
reference = parser.add_mutually_exclusive_group()
reference.add_argument("reference", nargs="?", type=Path, help="complementary-image MATLAB reference")
reference.add_argument("--near-tie", type=Path, help="diagnose source-index sensitivity using a MATLAB reference")
parser.add_argument("--kernels", type=Path, help="diagnose roundoff using the optional native MAT reference")
args = parser.parse_args()
if args.kernels is not None:
    report_kernel_roundoff(args.kernels)
if reference_path := args.reference or args.near_tie:
    fixture = json.loads(reference_path.read_text(encoding="utf-8"))
    stack = np.stack((fixture["a"], fixture["b"]), axis=-1)
    result = compute(stack, {"focusWindow": 5, "smoothRadius": 0, "minConfidence": 0})
    expected = fixture["output"]
    for field in ("fused", "confidence"):
        np.testing.assert_allclose(result[field], expected[field], rtol=0, atol=1e-12)
    if args.near_tie:
        changed = result["focusIndex"] != np.asarray(expected["focusIndex"])
        confidence = np.asarray(expected["confidence"])[changed]
        coverage_delta = np.abs(result["focusCoverage"] - np.asarray(expected["focusCoverage"]))
        print(f"Near-tie diagnostic: {np.count_nonzero(changed)} of {changed.size} focus indices differ, "
              f"maximum MATLAB confidence at those pixels {confidence.max(initial=0):.3g}, "
              f"maximum absolute coverage difference {coverage_delta.max():.3g}")
    else:
        for field in ("focusIndex", "focusCoverage"):
            np.testing.assert_array_equal(result[field], expected[field])
        print("PASS complementary RGB focus indices, coverage, fusion and confidence match MATLAB")
