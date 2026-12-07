"""Exercise compiled named MAT export and optionally leave a native probe file."""
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import loadmat

from link_matlab import link
from matlab_subset import CellRows, NumericalError, Text

with TemporaryDirectory() as folder:
    root = Path(folder)
    source = root / "exportProbe.m"
    source.write_text("""function exportProbe(destination, payload)
label = 'Synthetic';
save(destination, 'label', "payload", "-mat");
end
function exportFields(destination, payload)
save(destination, "-struct", "payload");
end
""")
    code, _ = link(["exportProbe", "exportFields"], [root],
                   declared_sources={"exportProbe": (source, "exportProbe"),
                                     "exportFields": (source, "exportFields")})
    scope = {}
    exec(code, scope)
    export = scope["ENTRIES"]["exportProbe"]
    path = root / "sample export"
    payload = {"matrix": np.array([[1.5, 2.5], [3.5, 4.5]]),
               "row": np.array([1.5, 2.5]), "column": np.array([[1.5], [2.5]]),
               "enabled": True, "count": 2}
    payload["cells"] = CellRows([["upper left", True], [2.5, "lower right"]])
    export(str(path), payload)
    destination = path.with_suffix(".mat")
    data = loadmat(destination, matlab_compatible=True)
    assert set(data) - {"__header__", "__version__", "__globals__"} == {"label", "payload"}
    assert "".join(data["label"].flat) == "Synthetic"
    record = data["payload"][0, 0]
    for key, values in payload.items():
        if key != "cells":
            np.testing.assert_array_equal(record[key], np.atleast_2d(values))
    cells = record["cells"]
    assert cells.shape == (2, 2) and "".join(cells[0, 0].flat) == "upper left"
    assert bool(cells[0, 1].item()) and cells[1, 0].item() == 2.5
    assert "".join(cells[1, 1].flat) == "lower right"
    assert record["enabled"].dtype == np.bool_
    assert record["count"].dtype == np.float64
    before = destination.read_bytes()
    try:
        export(str(path), {"unsupported": Text("preserve MATLAB string class")})
    except NumericalError as error:
        assert error.identifier == "labkit:python:UnsupportedMatValue"
    else:
        raise AssertionError("Unsupported typed value was accepted")
    assert destination.read_bytes() == before
    fields = root / "fields.mat"
    scope["ENTRIES"]["exportFields"](str(fields), {"row": payload["row"], "label": "Synthetic"})
    flattened = loadmat(fields, matlab_compatible=True)
    assert set(flattened) - {"__header__", "__version__", "__globals__"} == {"row", "label"}
    np.testing.assert_array_equal(flattened["row"], [payload["row"]])
    assert "".join(flattened["label"].flat) == "Synthetic"
    fields.unlink()
    assert set(root.iterdir()) == {source, destination}
    if len(sys.argv) == 2:
        copyfile(destination, sys.argv[1])

print("PASS compiled MAT export, types, dimensions and safe failure")
