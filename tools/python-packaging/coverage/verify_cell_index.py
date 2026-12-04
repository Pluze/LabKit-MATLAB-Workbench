"""Check MATLAB R2025a cell parenthesis indexing."""
import numpy as np

from matlab_subset import Cell, CellRows, cell_spread, index

matrix = CellRows([[1, 2], [3, 4]])
row = CellRows([[1, 2, 3]])
column = Cell([1, 2, 3], shape=(3, 1))
cases = (
    (matrix, slice(None), (4, 1), [1, 3, 2, 4]),
    (row, slice(None), (3, 1), [1, 2, 3]),
    (matrix, np.array([1, 2, 3]), (1, 3), [1, 3, 2]),
    (matrix, np.array([[1, 2], [3, 4]]), (2, 2), [1, 2, 3, 4]),
    (matrix, np.array([[True, False], [False, True]]), (2, 1), [1, 4]),
    (row, np.array([[3], [1]]), (1, 2), [3, 1]),
    (column, np.array([3, 1]), (2, 1), [3, 1]),
    (row, np.array([]), (1, 0), []),
    (Cell([1]), False, (0, 0), []),
)
for source, key, shape, expected in cases:
    result = index(source, key)
    assert result.shape == shape, (result.shape, shape)
    assert cell_spread(result) == expected
print(f"PASS {len(cases)} MATLAB cell indexing cases")
