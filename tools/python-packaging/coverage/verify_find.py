"""Check base MATLAB R2025a find values and shapes through the linked runtime."""
import numpy as np

from matlab_subset import NumericalError, argument, find, for_columns, table, transpose_vector, vertcat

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
table_column = table(column, VariableNames=["flag"])["flag"]
np.testing.assert_array_equal(argument(table_column), column)
np.testing.assert_array_equal(find(table_column), [[2], [3]])
np.testing.assert_array_equal(transpose_vector(find(np.array([False, True, True]))), [[2], [3]])
np.testing.assert_array_equal(vertcat([1, 2], [3, 4]), [[1, 2], [3, 4]])
np.testing.assert_array_equal(vertcat([[1], [3]], 5), [[1], [3], [5]])
try:
    vertcat([1, 2], [3])
except NumericalError as error:
    assert error.identifier == "MATLAB:catenate:dimensionMismatch"
else:
    raise AssertionError("Concatenated rows with different widths")
for original_shape, expected_shape in (
    ((0, 0), (0, 0)), ((1, 0), (1, 0)), ((0, 1), (0, 1)),
    ((1, 1), (0, 0)), ((1, 3), (1, 0)), ((3, 1), (0, 1)), ((2, 2), (0, 1)),
):
    value = np.zeros(original_shape)
    assert find(value).shape == expected_shape
    assert find(value, 1).shape == expected_shape
print("PASS MATLAB find indices, column-major order, orientation, and empty shapes")
