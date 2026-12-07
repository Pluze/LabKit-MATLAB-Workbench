"""Compare compiled DIC strain fill and two-output indexing against MATLAB."""
import json
from pathlib import Path
import sys

import numpy as np

from link_matlab import link
from matlab_subset import NumericalError, find, scattered_nearest

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.analysisRun.extendStrainMapToRoi"
outputs_entry = "dic_postprocess.analysisRun.prepareOutputs"
code, _ = link([entry, outputs_entry], [root])
scope = {}
exec(code, scope)
fill = scope["ENTRIES"][entry]

reference = json.loads(Path(sys.argv[1]).read_text())
data = np.arange(1., 10.).reshape((3, 3), order="F")
for flags, (expected, error_id) in enumerate(zip(reference["values"], reference["errors"], strict=True)):
    mask = ((flags >> np.arange(9)) & 1).astype(bool).reshape((3, 3), order="F")
    try:
        output = fill(data, mask)
    except NumericalError as error:
        assert error_id and error.identifier == error_id, (flags, error)
    else:
        assert not error_id, flags
        np.testing.assert_array_equal(output.ravel(order="F"), np.asarray(expected, dtype=float),
                                      err_msg=f"mask {flags}")

rows, cols, values = find(np.array([[0, 2, 0], [3, 0, 4]]), outputs=3)
np.testing.assert_array_equal(rows, [[2], [1], [2]])
np.testing.assert_array_equal(cols, [[1], [2], [3]])
np.testing.assert_array_equal(values, [[3], [2], [4]])
x, y, values = [0, 0, 2, 2], [0, 2, 0, 2], [1, 2, 3, 4]
permutation = [3, 0, 2, 1]
regular = scattered_nearest(x, y, values, "nearest", "nearest")
reversed_order = scattered_nearest(*(np.asarray(v)[permutation] for v in (x, y, values)),
                                   "nearest", "nearest")
assert regular.evaluate(1, 1) == 4 and reversed_order.evaluate(1, 1) == 2
print("PASS compiled DIC fill for 512 native mask results and ordered nearest ties")


roi = np.ones((3, 3), dtype=bool)
roi[1, 1] = False
inputs = {"referenceImage": np.full((4, 5, 3), 60, dtype=np.uint8),
          "maskImage": np.ones((4, 5), dtype=bool),
          "strain": {"exx": data, "eyy": -data, "roiMask": roi}}
parameters = {"alpha": 0.7, "colorMin": -10, "colorMax": 10, "oversample": 2,
              "smoothSigma": 0.6, "edgeTrim": 0, "brightness": 0, "contrast": 1,
              "gamma": 1, "saturation": 1, "redGain": 1, "greenGain": 1, "blueGain": 1}
table, exx, eyy = scope["ENTRIES"][outputs_entry](inputs, parameters)
reference = json.loads(Path(sys.argv[2]).read_text())
np.testing.assert_array_equal(table["Metric"], reference["metric"])
for observed, key in ((table["EXX"], "exx"), (table["EYY"], "eyy"),
                      (exx, "overlayExx"), (eyy, "overlayEyy")):
    np.testing.assert_allclose(observed, reference[key], atol=8 * np.spacing(9.), rtol=0)
print("PASS compiled DIC summary and both complete overlay arrays")
