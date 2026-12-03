"""Exercise the compiled public DTA column facade."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Cell, NumericalError

with TemporaryDirectory(prefix="LabKit DTA column ") as folder:
    Path(folder, "getColumnProbe.m").write_text(
        "function out = getColumnProbe(tbl, name)\n"
        "out = labkit.dta.getColumn(tbl, name);\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["getColumnProbe"], [Path(folder)])
scope = {}
exec(code, scope)
get_column = scope["ENTRIES"]["getColumnProbe"]

table = {"headers": Cell(["T", "IM", "im"]), "data": np.array([[0, np.nan, 8], [1, 2, 9]])}
selected = get_column(table, "im")
np.testing.assert_equal(selected, [[np.nan], [2]])
selected[1, 0] = 5
assert table["data"][1, 1] == 2
assert get_column(table, "missing").shape == (0, 0)
assert get_column({**table, "data": np.zeros((0, 3))}, "im").shape == (0, 1)
try:
    get_column({**table, "data": np.zeros((2, 1))}, "im")
except NumericalError as error:
    assert error.identifier == "MATLAB:badsubscript"
else:
    raise AssertionError("Malformed table unexpectedly returned a column")
print("PASS linked DTA getColumn matching, shape, NaN, value isolation and layout error")
