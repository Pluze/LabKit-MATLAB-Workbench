"""Verify the generated EIS automatic grouping and shared cell callbacks."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import StructVector, Text
from sdk_links import source_record

root = Path(__file__).resolve().parents[3]
entry = "eis.sourceFiles.identifyGroups"
code, _ = link([entry], [root / "apps/electrochem/eis"])
scope = {}
exec(code, scope)

names = ("match-1", "match-2", "mismatch-1", "mismatch-2", "standalone")
sources = StructVector(source_record(Text(name), Text("primary"), name + ".DTA") for name in names)
items = StructVector(dict(freq_Hz=np.array(frequencies)[:, None], Zreal_ohm=np.array([[1.], [2.]]),
                          negZimag_ohm=np.array([[2.], [3.]]))
                     for frequencies in ((10, 100), (100, 10), (10, 100), (10, 101), (10, 100)))
groups, rejected = scope["ENTRIES"][entry](items, sources, StructVector(fields=("name", "sourceIds")))
assert len(groups) == len(rejected) == 1
assert groups[0]["name"] == "match" and groups[0]["sourceIds"].ravel().tolist() == ["match-1", "match-2"]
assert rejected[0].identifier == "eis:GroupFrequencyMismatch"

with TemporaryDirectory(prefix="LabKit cell mapping ") as folder:
    source = Path(folder)
    (source / "mapProbe.m").write_text(
        "function [mask, values] = mapProbe()\n"
        "mask = cellfun(\"isempty\", {[], 0; \"\", {}});\n"
        "values = cellfun(@addOne, {1; 2}, UniformOutput=false);\n"
        "end\n"
        "function value = addOne(input)\n"
        "value = input + 1;\n"
        "end\n"
    )
    code, _ = link(["mapProbe"], [source])
exec(code, scope)
mask, values = scope["ENTRIES"]["mapProbe"]()
np.testing.assert_array_equal(mask, [[True, False], [False, True]])
assert values.shape == (2, 1) and list(values) == [2, 3]
print("PASS generated EIS grouping and shared cellfun callback modes")
