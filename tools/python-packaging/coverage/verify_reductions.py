"""Exercise linked numeric reductions against Base MATLAB R2025a cases."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link

from matlab_subset import maximum, minimum

matrix = np.array([[np.nan, 4], [3, 2]])
np.testing.assert_equal(maximum(matrix), [[3, 4]])
np.testing.assert_equal(minimum(matrix, [], 2, "omitnan"), [[4], [2]])
np.testing.assert_equal(maximum(matrix, [], "includenan"), [[np.nan, 4]])
assert np.isnan(maximum([np.nan, np.nan], [], "omitnan"))
assert maximum(np.zeros((0, 2))).shape == (0, 2)
np.testing.assert_equal(maximum([np.nan, 1], [2, np.nan]), [2, 1])
print("PASS MATLAB extrema reductions, NaN handling and elementwise comparison")

with TemporaryDirectory(prefix="LabKit indexed extrema ") as folder:
    root = Path(folder)
    (root / "defaultExtrema.m").write_text(
        "function [lo,li,hi,hiIndex] = defaultExtrema(value)\n"
        "[lo,li] = min(value);\n[hi,hiIndex] = max(value);\nend\n",
        encoding="utf-8",
    )
    (root / "rowExtrema.m").write_text(
        "function [lo,li] = rowExtrema(value)\n[lo,li] = min(value, [], 2);\nend\n",
        encoding="utf-8",
    )
    (root / "shadowExtrema.m").write_text(
        "function [a,b] = shadowExtrema(value)\n[a,b] = max(value);\nend\n"
        "function [a,b] = max(value)\na=value+1;\nb=value+2;\nend\n",
        encoding="utf-8",
    )
    (root / "defaultReductions.m").write_text(
        "function [total, average, finiteTotal, finiteAverage] = defaultReductions(value)\n"
        "total = sum(value);\naverage = mean(value);\n"
        'finiteTotal = sum(value, "omitnan");\nfiniteAverage = mean(value, "omitnan");\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["defaultExtrema", "rowExtrema", "shadowExtrema", "defaultReductions"], [root])
namespace = {}
exec(code, namespace)
entries = namespace["ENTRIES"]
default = entries["defaultExtrema"]
three_columns = np.array([[2, np.nan, 4], [2, np.nan, 1], [np.nan, np.nan, 4]])
for actual, expected in zip(default(three_columns),
                            ([[2, np.nan, 1]], [[1, 1, 2]], [[2, np.nan, 4]], [[1, 1, 1]]), strict=True):
    np.testing.assert_equal(actual, expected)
for actual, expected in zip(default(np.array([[3], [1], [3], [np.nan]])), (1, 2, 3, 1), strict=True):
    np.testing.assert_equal(actual, expected)
for actual, expected in zip(default(np.array([[np.nan, np.nan]])), (np.nan, 1, np.nan, 1), strict=True):
    np.testing.assert_equal(actual, expected)
for shape, expected_shape in (((0, 3), (0, 3)), ((2, 0), (1, 0)), ((0, 0), (0, 0)), ((0, 1), (0, 1))):
    assert all(value.shape == expected_shape for value in default(np.empty(shape)))
cube = np.array([1, 3, np.nan, 2, 3, 2, 1, 0]).reshape(2, 2, 2, order="F")
for value, expected in zip(default(cube), ([[[1, 2], [2, 0]]], [[[1, 2], [2, 2]]],
                                           [[[3, 3], [2, 1]]], [[[2, 1], [2, 1]]]), strict=True):
    np.testing.assert_equal(value, expected)
lo, indices = entries["rowExtrema"](np.array([[np.nan, 5, np.nan], [np.nan, 6, np.nan]]))
np.testing.assert_equal(lo, [[5], [6]])
np.testing.assert_equal(indices, [[2], [2]])
lo, li, hi, hi_index = default(np.array([[-0.0, 0.0]]))
assert li == hi_index == 1 and np.signbit(lo) and np.signbit(hi)
for actual, expected in zip(default(np.array([[False, True], [True, False]])),
                            ([[False, False]], [[1, 2]], [[True, True]], [[2, 1]]), strict=True):
    np.testing.assert_equal(actual, expected)
assert entries["shadowExtrema"](5) == (6, 7)
print("PASS generated indexed extrema for matrices, rows, vectors, empty axes and local function shadowing")

reduce = entries["defaultReductions"]
matrix = np.array([[1., np.nan, 3.], [2., np.nan, 5.]])
for actual, expected in zip(reduce(matrix),
                            ([[3, np.nan, 8]], [[1.5, np.nan, 4]], [[3, 0, 8]], [[1.5, np.nan, 4]]), strict=True):
    np.testing.assert_equal(actual, expected)
for actual, expected in zip(reduce(np.array([[1.], [np.nan], [3.]])), (np.nan, np.nan, 4, 2), strict=True):
    np.testing.assert_equal(actual, expected)
for actual, expected in zip(reduce(np.empty((0, 3))), ([[0, 0, 0]], [[np.nan] * 3]) * 2, strict=True):
    np.testing.assert_equal(actual, expected)
for actual, expected in zip(reduce(np.empty((0, 0))), (0, np.nan, 0, np.nan), strict=True):
    np.testing.assert_equal(actual, expected)
assert all(value.shape == (1, 0) for value in reduce(np.empty((2, 0))))
totals, means, finite_totals, finite_means = reduce(np.arange(1, 9).reshape(2, 2, 2, order="F"))
np.testing.assert_equal(totals, [[[3, 11], [7, 15]]])
np.testing.assert_equal(totals, finite_totals)
np.testing.assert_equal(means, totals / 2)
np.testing.assert_equal(means, finite_means)
for input_type, output_type in ((np.uint8, np.float64), (np.float32, np.float32), (np.bool_, np.float64)):
    matrix = np.ones((2, 2), dtype=input_type)
    values = reduce(matrix)
    assert all(value.dtype == output_type for value in values)
    for actual, expected in zip(values, ([[2, 2]], [[1, 1]]) * 2, strict=True):
        np.testing.assert_equal(actual, expected)
print("PASS generated sum and mean default axes, empty shapes, NaN modes and result types")
