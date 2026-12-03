"""Check base MATLAB R2025a find values and shapes through the linked runtime."""
import numpy as np

from matlab_subset import find, for_columns, transpose_vector

matrix = np.array([[0, 1], [2, 3]])
row = np.array([[False, True, True]])
column = row.T

assert find(matrix, 1) == 2
np.testing.assert_array_equal(find(matrix), [[2], [3], [4]])
np.testing.assert_array_equal(find(matrix, 2), [[2], [3]])
np.testing.assert_array_equal(find(matrix, 2, "last"), [[3], [4]])
np.testing.assert_array_equal(find(row), [[2, 3]])
np.testing.assert_array_equal(find(column), [[2], [3]])
assert list(for_columns(transpose_vector(find(column)))) == [2, 3]
for original_shape, expected_shape in (
    ((0, 0), (0, 0)), ((1, 0), (1, 0)), ((0, 1), (0, 1)),
    ((1, 1), (0, 0)), ((1, 3), (1, 0)), ((3, 1), (0, 1)), ((2, 2), (0, 1)),
):
    value = np.zeros(original_shape)
    assert find(value).shape == expected_shape
    assert find(value, 1).shape == expected_shape
print("PASS MATLAB find indices, column-major order, orientation, and empty shapes")
