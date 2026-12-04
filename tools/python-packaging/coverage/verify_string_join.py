"""Verify MATLAB R2025a string join cases through generated code."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Text

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "joinProbe.m").write_text(
        """function out = joinProbe(value, dimension)
if nargin == 1
    out = join(value, newline);
else
    out = join(value, newline(), dimension);
end
end
"""
    )
    (root / "stringsProbe.m").write_text(
        "function out = stringsProbe(value)\nout = strings(size(value));\nend\n",
        encoding="utf-8")
    code, _ = link(["joinProbe", "stringsProbe"], [root])
    scope = {}
    exec(code, scope)
    join = scope["ENTRIES"]["joinProbe"]

for value, expected in ((np.array(["a", "b"]), "a\nb"),
                        (np.array([["a"], ["b"]]), "a\nb"),
                        (np.array(["", "b", ""]), "\nb\n"),
                        (Text("a"), "a")):
    result = join(value)
    assert type(result) is Text and result == expected

create = scope["ENTRIES"]["stringsProbe"]
assert type(create(42)) is Text
assert create(np.ones((0, 2))).shape == (0, 2)
np.testing.assert_array_equal(create(np.ones((2, 3))), [["", "", ""], ["", "", ""]])

matrix = np.array([["a", "b"], ["c", "d"]])
np.testing.assert_array_equal(join(matrix), [["a\nb"], ["c\nd"]])
np.testing.assert_array_equal(join(matrix, 1), [["a\nc", "b\nd"]])
assert join(np.empty((0, 2), dtype=str)).shape == (0, 1)
assert join(np.empty((0, 0), dtype=str)).shape == (0, 1)
assert join(np.empty((0, 0), dtype=str), 1).shape == (1, 0)
assert join(np.empty((0, 1), dtype=str)) is None
assert join(np.empty((1, 0), dtype=str)) is None
np.testing.assert_array_equal(join(np.empty((2, 0), dtype=str)), [[None], [None]])
np.testing.assert_array_equal(join(np.empty((0, 2), dtype=str), 1), [[None, None]])
np.testing.assert_array_equal(join(matrix, 3), matrix)
assert join(np.array([["a", None]], dtype=object)) is None
print("PASS compiled string join, dimensions, empty and missing cases, and newline")
