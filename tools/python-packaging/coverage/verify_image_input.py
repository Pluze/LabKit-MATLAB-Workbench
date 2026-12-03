"""Compare the compiled DIC input cache with synthetic MATLAB image fixtures."""
import json
from pathlib import Path
import sys

import numpy as np

from link_matlab import link
from matlab_subset import is_file

fixtures, mat_fixtures = map(Path, sys.argv[1:])
root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.sourceFiles.loadProjectInputs"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
read = scope["ENTRIES"][entry]

rgb = np.arange(1, 19, dtype=np.uint8).reshape((2, 3, 3), order="F")
gray = np.array([[0, 256, 1024], [32768, 65535, 40000]], dtype=np.uint16)
mask = np.array([[True, False, True], [False, True, False]])
jpeg = np.array(json.loads((fixtures / "jpeg-reference.json").read_text()), dtype=np.uint8)
paths = {"dicMat": str(mat_fixtures / "strain.mat"), "referenceImage": str(fixtures / "rgb.png"),
         "maskImage": str(fixtures / "mask.png")}

result = read(paths, True)
assert result["maskImage"].dtype == np.bool_
np.testing.assert_array_equal(result["maskImage"], mask)
np.testing.assert_array_equal(result["strain"]["exx"], [[1, 2, np.nan], [4, 5, 6]])
for name, expected in (("rgb.png", rgb), ("rgb.bmp", rgb), ("rgb.tif", rgb),
                       ("gray.png", gray), ("rgb.jpg", jpeg)):
    image = read({**paths, "referenceImage": str(fixtures / name)}, False)["referenceImage"]
    assert image.dtype == expected.dtype
    np.testing.assert_array_equal(image, expected)
missing = read({**paths, "referenceImage": str(fixtures), "maskImage": ""}, False)
assert not missing["referenceImage"].size and not missing["maskImage"].size
assert not missing["strain"]
assert not is_file("") and not is_file(str(fixtures)) and is_file(paths["referenceImage"])
print("PASS compiled DIC image and MAT cache, file roles, decoded pixels and types")
