"""Exercise the compiled public DTA column facade."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Cell, NumericalError, StructVector

with TemporaryDirectory(prefix="LabKit DTA column ") as folder:
    Path(folder, "getColumnProbe.m").write_text(
        "function out = getColumnProbe(tbl, name)\n"
        "out = labkit.dta.getColumn(tbl, name);\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "mainCurveProbe.m").write_text(
        "function [curve, ok, message] = mainCurveProbe(tables)\n"
        "[curve, ok, message] = labkit.dta.getMainCurve(tables);\n"
        "end\n",
        encoding="utf-8",
    )
    Path(folder, "zCurveProbe.m").write_text(
        "function [curve, ok, message] = zCurveProbe(tables)\n"
        "[curve, ok, message] = labkit.dta.getZCurve(tables);\n"
        "end\n", encoding="utf-8",
    )
    sources = set()
    code, _ = link(["getColumnProbe", "mainCurveProbe", "zCurveProbe"], [Path(folder)], source_files=sources)
    assert {"getZCurve.m", "getColumn.m", "getMainCurve.m"} <= {path.name for path in sources
                                            if path.parts[-3:-1] == ("+labkit", "+dta")}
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

main_curve = scope["ENTRIES"]["mainCurveProbe"]
fallback = {"name": "fallback", "headers": Cell(["t", "vf", "IM"]), "data": np.array([[0, 1, 2]])}
preferred = {"name": " Curve1 ", "headers": Cell(["Pt"]), "data": np.array([[0]])}
for tables, expected in ((StructVector([fallback, preferred]), preferred), (fallback, fallback)):
    curve, ok, message = main_curve(tables, _m_nargout=3)
    assert ok and message == f"Using table: {expected['name']}"
    assert (curve["name"], curve["headers"]) == (expected["name"], expected["headers"])
    np.testing.assert_array_equal(curve["data"], expected["data"])
assert main_curve(np.empty(0), _m_nargout=3) == ({}, False, "Main transient table not found.")
print("PASS linked DTA getMainCurve named priority, scalar fallback and empty selection")


z_curve = scope["ENTRIES"]["zCurveProbe"]
fallback = {"name": "EIS", "headers": Cell(["Freq", "Zreal", "Zimag"])}
named = {"name": " zcurve ", "headers": Cell(["T"])}
for records, selected in (([fallback], fallback), ([fallback, named], named)):
    curve, ok, message = z_curve(StructVector(records), _m_nargout=3)
    assert ok and curve == selected and message == f"Using table: {selected['name']}"
curve, ok, message = z_curve(StructVector(), _m_nargout=3)
assert curve == {} and not ok and message == "ZCURVE table not found."
print("PASS compiler links public DTA source, ZCURVE precedence and header fallback")
