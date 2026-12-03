"""Compare compiled color operations against synthetic MATLAB R2025a values."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "colorProbe.m").write_text(
        """function [map, gray, rgb, normalized, signed, indexed, colormap] = ...
            colorProbe(count, image, plane, signedPixels, indices)
map = jet(count);
gray = labkit.image.rgb2gray(image);
rgb = labkit.image.ensureRgb(plane);
normalized = labkit.image.im2double(image);
signed = labkit.image.im2double(signedPixels);
indexed = labkit.image.im2double(indices, "indexed");
colormap = labkit.image.rgb2gray(jet(8));
end
"""
    )
    code, _ = link(["colorProbe"], [root])
scope = {}
exec(code, scope)
probe = scope["ENTRIES"]["colorProbe"]

reference = json.loads(Path(sys.argv[1]).read_text())
plane = np.array([[0, 128, 255], [33, 1, 14]], dtype=np.uint8)
image = np.stack((plane, plane[:, ::-1], plane[::-1]), axis=2)
signed = np.array([-32768, -1, 0, 32767], dtype=np.int16)
indices = np.array([0, 32768, 65535], dtype=np.uint16)
tolerance = 4 * np.finfo(float).eps
for count, expected in zip((0, 1, 2, 3, 4, 5, 6, 7, 8, 17, 63, 255, 256, 257),
                           reference["maps"], strict=True):
    palette, *results = probe(count, image, plane, signed, indices)
    assert palette.shape == (count, 3)
    np.testing.assert_allclose(palette, np.asarray(expected).reshape(count, 3),
                               atol=tolerance, rtol=0)

for name, value in zip(("gray", "rgb", "normalized", "signed", "indexed", "colormap"),
                       results, strict=True):
    if name in {"gray", "rgb"}:
        assert value.dtype == np.uint8
        np.testing.assert_array_equal(value, reference[name])
    else:
        assert value.dtype == np.float64
        np.testing.assert_allclose(value, reference[name], atol=tolerance, rtol=0)
print("PASS generated jet palettes and image SDK normalization, RGB and luma")
