"""Check MATLAB R2025a cell parenthesis indexing."""
from pathlib import Path

import numpy as np

from link_matlab import link
from matlab_subset import (Cell, CellRows, NumericalError, assign_cell, assign_index, assign_index2,
                           cell_index, cell_spread, cell_to_matrix, index, index2, make_cell, num_to_cell)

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

allocated = make_cell(1, 3)
updated = assign_cell(allocated, "middle", 1, 2)
assert updated.shape == (1, 3)
assert cell_index(updated, 1, 2) == "middle"
assert isinstance(cell_index(allocated, 1, 2), np.ndarray) and cell_index(allocated, 1, 2).size == 0


values = np.array([10, 20, 30])
np.testing.assert_array_equal(index(values, np.array([[True], [False], [True]])), [10, 30])
np.testing.assert_array_equal(index(values, np.array([True, False])), [10])
np.testing.assert_array_equal(assign_index(values, np.array([False, True, False, False]), 42), [10, 42, 30])
try:
    index(values, np.array([False, False, False, True]))
except NumericalError as error:
    assert error.identifier == "MATLAB:badsubscript"
else:
    raise AssertionError("Out-of-range true mask entry was accepted")
print("PASS numeric logical indexing uses column-major positions and rejects out-of-range true entries")

blocks = CellRows([[np.asarray([1, 2]), 3], [np.asarray([4, 5]), 6]])
np.testing.assert_array_equal(cell_to_matrix(blocks), [[1, 2, 3], [4, 5, 6]])
np.testing.assert_array_equal(cell_to_matrix(Cell([np.empty((0, 0)), 3])), [[3]])
assert cell_to_matrix(make_cell(0, 1)).shape == (0, 0)
try:
    cell_to_matrix(Cell([np.asarray([1, 2]), 3], shape=(2, 1)))
except NumericalError as error:
    assert error.identifier == "MATLAB:catenate:dimensionMismatch"
else:
    raise AssertionError("cell2mat accepted unmatched block widths")

root = Path(__file__).resolve().parents[3] / "apps" / "force_gauges" / "mark10_monitor"
entry = "mark10_monitor.analysis.resultTable"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
result_table = scope["ENTRIES"][entry]
rows, unit = result_table(make_cell(0, 9), "Auto", _m_nargout=2)
assert rows.shape == (0, 9) and unit == "kPa"
original = np.asarray([[-1500.], [np.nan], [12.]])
source = assign_index2(make_cell(3, 9), slice(None), 9, num_to_cell(original))
rows, unit = result_table(source, "Auto", _m_nargout=2)
assert unit == "GPa"
np.testing.assert_array_equal(cell_to_matrix(index2(rows, slice(None), 9)), original / 1000)
np.testing.assert_array_equal(cell_to_matrix(index2(source, slice(None), 9)), original)
print("PASS numeric cell block conversion and linked Mark-10 modulus table")
