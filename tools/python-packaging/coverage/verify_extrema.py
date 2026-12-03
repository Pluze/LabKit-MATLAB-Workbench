"""Compare linked extrema with Base MATLAB R2025a cases."""
import numpy as np

from matlab_subset import maximum, minimum

matrix = np.array([[np.nan, 4], [3, 2]])
np.testing.assert_equal(maximum(matrix), [[3, 4]])
np.testing.assert_equal(minimum(matrix, [], 2, "omitnan"), [[4], [2]])
np.testing.assert_equal(maximum(matrix, [], "includenan"), [[np.nan, 4]])
assert np.isnan(maximum([np.nan, np.nan], [], "omitnan"))
assert maximum(np.zeros((0, 2))).shape == (0, 2)
np.testing.assert_equal(maximum([np.nan, 1], [2, np.nan]), [2, 1])
print("PASS MATLAB extrema reductions, NaN handling and elementwise comparison")
