"""Exercise common text rules and the original Focus Stack empty presentation."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Cell, NumericalError, StructVector, Text

root = Path(__file__).resolve().parents[3] / "apps" / "image_measurement" / "focus_stack"
entry = "focus_stack.workbench.present"
with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "textProbe.m").write_text(
        """function [padded, chars, columns, mixed, name] = textProbe(path)
padded = compose("%03d", [7 12]);
chars = compose('%03d', 7);
columns = compose("%03d", reshape([7 12], 2, 1));
mixed = compose("%s=%0.2f", "gain", 1.5);
name = labkit.image.displayName(path);
end
"""
    )
    code, _ = link([entry, "textProbe"], [root, source])
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]
padded, chars, columns, mixed, name = entries["textProbe"]("folder/synthetic.frame.tif")
np.testing.assert_array_equal(padded, ["007", "012"])
np.testing.assert_array_equal(columns, [["007"], ["012"]])
assert isinstance(chars, Cell) and chars == ["007"] and chars.shape == (1, 1)
assert type(mixed) is Text and mixed == "gain=1.50"
assert type(name) is Text and name == "synthetic.frame.tif"
assert entries["textProbe"]("folder/")[-1] == "folder/"
assert entries["textProbe"](7)[-1] == "7"
try:
    entries["textProbe"](np.array(["a", "b"]))
except NumericalError as error:
    assert error.identifier == "labkit:image:InvalidPath"
else:
    raise AssertionError("Multiple paths accepted as one display name")

state = {"project": {"inputs": {"sources": StructVector()}, "results": {}},
         "session": {"cache": {"images": Cell(), "result": {"ok": False},
                               "sourcePaths": np.empty((0, 1), dtype=str),
                               "plotViewRevision": 0}}}
snapshot = entries[entry](state)
operations = {(item["kind"], item["target"]): item["value"] for item in snapshot.operations}
for button in ("runFocusStack", "exportFused", "exportFocusMap", "exportSummary"):
    assert operations["enabled", button] is False
assert operations["value", "sourceLocation"] == "No images loaded"
assert operations["text", "details"] == "Load a focus image folder or select image files to begin."
table = operations["tableData", "resultTable"]
assert table["Columns"] == ["Metric", "Value"] and len(table["Data"]) == 7
assert all(row[1] == "-" for row in table["Data"])
assert operations["renderPlot", "preview"]["Model"]["result"] == {"ok": False}
print("PASS generated formatting, image display names and original Focus Stack empty presentation")
