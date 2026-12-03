"""Verify MATLAB R2025a string join cases through generated code."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Text, Unsupported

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
    code, _ = link(["joinProbe"], [root])
    scope = {}
    exec(code, scope)
    join = scope["ENTRIES"]["joinProbe"]

for value, expected in ((np.array(["a", "b"]), "a\nb"),
                        (np.array([["a"], ["b"]]), "a\nb"),
                        (np.array(["", "b", ""]), "\nb\n"),
                        (Text("a"), "a")):
    result = join(value)
    assert type(result) is Text and result == expected

matrix = np.array([["a", "b"], ["c", "d"]])
np.testing.assert_array_equal(join(matrix), [["a\nb"], ["c\nd"]])
np.testing.assert_array_equal(join(matrix, 1), [["a\nc", "b\nd"]])
assert join(np.empty((0, 2), dtype=str)).shape == (0, 1)
try:
    join(np.empty((2, 0), dtype=str))
except Unsupported as error:
    assert "missing strings" in str(error)
else:
    raise AssertionError("join silently replaced missing strings")
print("PASS compiled string join, dimensions, empty cases, and newline")
