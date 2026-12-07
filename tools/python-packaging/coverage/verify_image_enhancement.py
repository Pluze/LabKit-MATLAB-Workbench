"""Compare unchanged DIC reference enhancement with MATLAB R2025a."""
import json
from pathlib import Path
import sys

import numpy as np

from link_matlab import link
from matlab_numeric import hsv_to_rgb, rgb_to_hsv

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.analysisRun.enhanceReferenceImage"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
enhance = scope["ENTRIES"][entry]

reference = json.loads(Path(sys.argv[1]).read_text())
gray = np.array([[0, 128, 255], [64, 192, 32]], dtype=np.uint8)
rgb = np.stack((gray, gray[:, ::-1], gray[::-1]), axis=-1)
options = {"rgbGain": [1.2, 0.8, 1.1], "saturation": 0.65, "contrast": 1.25,
           "brightness": -0.05, "gamma": 0.8}
tolerance = 8 * np.finfo(float).eps
for label, data in (("rgb", rgb), ("gray", gray),
                    ("uint16", np.array([[0, 32768, 65535], [512, 12345, 32767]], dtype=np.uint16)),
                    ("int16", np.array([[-32768, -16384, -1], [0, 1, 32767]], dtype=np.int16))):
    actual = enhance(data, options)
    assert actual.shape == (2, 3, 3) and actual.dtype == np.float64
    np.testing.assert_allclose(actual, reference[label], atol=tolerance, rtol=0)

hsv = rgb_to_hsv(rgb / 255)
np.testing.assert_allclose(hsv, reference["hsv"], atol=tolerance, rtol=0)
np.testing.assert_allclose(hsv_to_rgb(hsv), rgb / 255, atol=tolerance, rtol=0)
print("PASS compiled DIC reference enhancement, HSV and signed normalization")
