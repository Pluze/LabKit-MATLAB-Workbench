"""Verify generated MAT reads, using an optional fixture directory for native comparison."""
from pathlib import Path
import sys

import numpy as np
from scipy.io import savemat

from link_matlab import link
from mat_archive import load_mat
from matlab_values import NumericalError

fixtures = Path(sys.argv[1])
fixtures.mkdir(parents=True, exist_ok=True)
pattern = {"plot_exx_ref_formatted": np.array([[1.0, 2.0, np.nan], [4.0, 5.0, 6.0]]),
           "plot_eyy_ref_formatted": np.array([[6.0, 5.0, 4.0], [3.0, 2.0, 1.0]]),
           "roi_ref_formatted": {"mask": np.array([[True, False, True], [False, True, False]])}}
savemat(fixtures / "strain.mat", {"data_dic_save": {"strains": pattern}, "unselected": 123},
        do_compression=True)
savemat(fixtures / "missing.mat", {"unselected": 123})
savemat(fixtures / "incomplete.mat", {"data_dic_save": {
    "strains": {"plot_exx_ref_formatted": pattern["plot_exx_ref_formatted"]}}})

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.sourceFiles.loadNcorrStrain"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
read = scope["ENTRIES"][entry]
result = read(str(fixtures / "strain.mat"))
assert result["roiMask"].dtype == np.bool_
np.testing.assert_array_equal(result["exx"], pattern["plot_exx_ref_formatted"])
np.testing.assert_array_equal(result["eyy"], pattern["plot_eyy_ref_formatted"])
np.testing.assert_array_equal(result["roiMask"], pattern["roi_ref_formatted"]["mask"])
assert set(load_mat(str(fixtures / "strain"), "data_dic_save")) == {"data_dic_save"}
for name, phrase in (("missing.mat", "must contain data_dic_save.strains"),
                     ("incomplete.mat", "Missing data_dic_save.strains.plot_eyy_ref_formatted"),
                     ("absent.mat", "Unable to read")):
    try:
        read(str(fixtures / name))
    except NumericalError as error:
        assert phrase in error.message, error
    else:
        raise AssertionError(f"Invalid input succeeded: {name}")
source = fixtures / "inventoryProbe.m"
source.write_text("""function [names, details] = inventoryProbe(path)
names = string(who('-file', path));
details = whos('-file', path, 'unselected');
end
""", encoding="utf-8")
code, _ = link(["inventoryProbe"], [fixtures],
               declared_sources={"inventoryProbe": (source, "inventoryProbe")})
scope = {}
exec(code, scope)
inventory = scope["ENTRIES"]["inventoryProbe"]
names, details = inventory(str(fixtures / "strain"), _m_nargout=2)
np.testing.assert_array_equal(names, [["data_dic_save"], ["unselected"]])
assert details["name"] == "unselected" and details["class"] == "int64"
for file in ("absent.mat", "broken.mat"):
    if file == "broken.mat":
        (fixtures / file).write_bytes(b"not a MAT file")
    try:
        inventory(str(fixtures / file))
    except NumericalError as error:
        assert "Unable to read" in error.message, error
    else:
        raise AssertionError(f"Invalid MAT inventory succeeded: {file}")
print("PASS compiled MAT strain reader, inventory, shape, logical mask and missing fields")
