"""Verify shaped empty MATLAB string arrays in the locked MAT object writer."""
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

from matio import load_from_mat
import numpy as np

from matlab_subset import load_mat, save_mat
from matlab_values import Text

with TemporaryDirectory(prefix="LabKit empty strings ") as folder:
    path = Path(folder) / "strings.mat"
    shapes = {"column": (0, 1), "row": (1, 0), "matrix": (0, 3)}
    values = {name: np.empty(shape, dtype=str) for name, shape in shapes.items()}
    values["label"] = Text("Synthetic")
    save_mat(str(path), {"payload": values})
    raw = load_from_mat(path, raw_data=True)["payload"]
    decoded = load_mat(str(path), "payload")["payload"]
    for name, shape in shapes.items():
        value = raw[name].item()
        assert value.classname == "string" and value.type_system == "MCOS"
        np.testing.assert_array_equal(value.properties["any"], [[1, 2, *shape]])
        assert decoded[name].shape == shape and decoded[name].dtype.kind == "U"
    assert isinstance(decoded["label"], Text) and decoded["label"] == "Synthetic"
    if len(sys.argv) == 2:
        copyfile(path, sys.argv[1])

print("PASS MAT object export preserves empty string class and shape")
