"""Check compiled regexp calls against native token shapes and the DIC tag."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Cell, Text, Unsupported

coverage = Path(__file__).resolve().parent
root = coverage.parents[2] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.resultFiles.tagFromPath"
with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "regexProbe.m").write_text(
        """function out = regexProbe(value, pattern, mode)
if mode == 1
    out = regexp(value, pattern, 'tokens');
elseif mode == 2
    out = regexp(value, pattern, 'once', 'tokens');
elseif mode == 3
    out = regexp(value, pattern);
elseif mode == 4
    out = regexp(value, pattern, 'once');
elseif mode == 5
    out = regexp(value, pattern, 'split');
else
    out = regexp(value, pattern, 'split', 'once');
end
end
"""
    )
    code, _ = link(["regexProbe", entry], [source, root])
    scope = {}
    exec(code, scope)

regex = scope["ENTRIES"]["regexProbe"]
pattern = r"(\d+(?:\.\d+)?mm)"
chars = regex("x2mm y3.5mm", pattern, 1)
strings = regex(Text("x2mm y3.5mm"), pattern, 1)
assert type(chars) is Cell and chars.shape == (1, 2)
assert all(type(item) is Cell for item in chars)
assert chars == [["2mm"], ["3.5mm"]]
assert type(strings) is Cell and strings.shape == (1, 2)
assert all(type(item) is Text for item in strings)
assert strings == ["2mm", "3.5mm"]
assert regex("x2mm y3.5mm", pattern, 2) == ["2mm"]
first = regex(Text("x2mm y3.5mm"), pattern, 2)
assert type(first) is Text and first == "2mm"
assert regex("x", pattern, 1).shape == (0, 0)
assert regex(Text("x"), pattern, 1).dtype.kind == "U"
np.testing.assert_array_equal(regex(Text("ababa"), "b", 3), [2, 4])
assert regex(Text("ababa"), "b", 4) == 2
assert regex(Text("ab"), "^|$", 3).shape == (0, 0)
assert regex(Text("a\nz"), "a.z", 4) == 1
split = regex(",a,b,", "(,)", 5)
assert type(split) is Cell and split.shape == (1, 4) and split == ["", "a", "b", ""]
np.testing.assert_array_equal(regex(Text("a,b,"), ",", 5), [["a", "b", ""]])
assert regex("a,b,", ",", 6) == ["a", "b,"]
assert regex("abc", "(?=b)", 5) == ["abc"]
try:
    regex(Text("a"), "(", 4)
except Unsupported:
    pass
else:
    raise AssertionError("invalid pattern was accepted")

tag = scope["ENTRIES"][entry]
assert tag(Text("test_2mm_3.5mm.mat")) == tag("test_2mm_3.5mm.mat") == "3.5mm"
assert tag(Text("test.mat")) == "unknown_mm"
print("PASS compiled regexp outputs and unchanged DIC source tags")
