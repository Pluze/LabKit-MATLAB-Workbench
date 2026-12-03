"""Compare pixels from a compiled PNG export with MATLAB R2025a."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtGui import QImage

from link_matlab import link
from matlab_subset import is_float

coverage = Path(__file__).resolve().parent
root = coverage.parents[2] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.resultFiles.exportOverlayImage"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
export = scope["ENTRIES"][entry]

for value in (1, 1.0, 1j, np.float32(1), np.array([1, 2])):
    assert is_float(value)
for value in (True, "1", np.uint8(1), np.array([1], dtype=np.int16)):
    assert not is_float(value)

rgb = np.array([-1, 0.5, 0.5 / 255, 1.5 / 255, 1, 2, np.nan,
                np.inf, -np.inf, 0.25, 0.75, 0]).reshape((2, 2, 3), order="F")
gray = np.array([[0, 42], [128, 255]], dtype=np.uint8)
expected = (
    [[(0, 255, 0), (1, 0, 191)], [(128, 255, 64), (2, 255, 0)]],
    [[(0, 0, 0), (42, 42, 42)], [(128, 128, 128), (255, 255, 255)]],
)
with TemporaryDirectory() as directory:
    target = Path(directory) / "export with spaces.png"
    for data, pixels in zip((rgb, gray), expected, strict=True):
        export(data, str(target))
        image = QImage(str(target))
        assert (image.height(), image.width()) == data.shape[:2]
        actual = [[image.pixelColor(x, y).getRgb()[:3] for x in range(image.width())]
                  for y in range(image.height())]
        assert actual == pixels, actual
print("PASS compiled DIC PNG export matches native RGB and grayscale pixels")
