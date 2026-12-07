"""Compare compiled DIC masks and Cartesian image indexing with MATLAB."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
mask_entry = "dic_postprocess.analysisRun.imageMask"
resize_entry = "dic_postprocess.analysisRun.resizeNearest"
with TemporaryDirectory() as directory:
    probe = Path(directory)
    (probe / "dimensionProbe.m").write_text(
        """function [cartesian, dimensions, collapsed, rank, series, rounded] = dimensionProbe(image, mask)
cartesian = mask([2 1], [3 1], :);
[rows, cols, pages] = size(image);
dimensions = [rows, cols, pages];
[rows, cols] = size(image);
collapsed = [rows, cols];
rank = ndims(mask);
series = linspace(1, 6, 1);
rounded = round([-2.5, -0.5, 0.5, 2.5]);
end
"""
    )
    code, _ = link([mask_entry, resize_entry, "dimensionProbe"], [root, probe])
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]

reference = json.loads(Path(sys.argv[1]).read_text())
mask = np.array([[0, 128, 129], [255, 128, 1]], dtype=np.uint8)
rgb = np.arange(1, 19, dtype=np.uint8).reshape((2, 3, 3), order="F")
resized_mask = entries[mask_entry](mask, [3, 5])
assert resized_mask.dtype == np.bool_
np.testing.assert_array_equal(resized_mask, reference["mask"])
np.testing.assert_array_equal(entries[mask_entry](np.repeat(mask[:, :, None], 3, axis=2), [3, 5]),
                              reference["rgbMask"])
resized_rgb = entries[resize_entry](rgb, [3, 5])
assert resized_rgb.dtype == np.uint8
np.testing.assert_array_equal(resized_rgb, reference["rgb"])
assert entries[resize_entry](mask, [1, 1]).item() == reference["single"]
cartesian, dims, collapsed, rank, series, rounded = entries["dimensionProbe"](rgb, mask)
np.testing.assert_array_equal(cartesian, reference["cartesian"])
np.testing.assert_array_equal(dims, [2, 3, 3])
np.testing.assert_array_equal(collapsed, [2, 9])
assert rank == 2 and series.item() == 6
np.testing.assert_array_equal(rounded, [-3, -1, 1, 3])
print("PASS generated DIC masks, nearest resize, and MATLAB array dimensions")
