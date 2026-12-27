"""Compare generated resizing, smoothing and indexed colors with MATLAB."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_dimensions import matlab_shape
from matlab_numeric import interpolate_grid
from matlab_values import NumericalError

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
resize = "dic_postprocess.analysisRun.resizeLinear"
smooth = "dic_postprocess.analysisRun.gaussianSmooth"
with TemporaryDirectory() as directory:
    probe = Path(directory)
    (probe / "gridProbe.m").write_text(
        """function [filtered, nanSamples, rgb, empty, unit, explicit, mesh] = gridProbe(z)
filtered = conv2(z, [1 2], "same");
nanSamples = interp2([1 2], [1 2], [1 NaN; 3 4], [1 1.5 2], [1 1.5 2], "linear", NaN);
rgb = ind2rgb([0 1 6; 2 3 -1], jet(4));
empty = ones([0 2]);
plane = mean(cat(3, z, z+2), 3);
unit = interp2(plane, [1 2.5], [1 1.5], "linear", 0);
explicit = interp2([1 2 3], [1 2], plane, [1 2.5], [1 1.5], "linear", 0);
mesh = interp2(single([1 3 9; 8 4 6]), [1 1.5 3], [1; 1.25], "linear", 0);
end
function [horizontal, vertical, palette, filtered] = differenceProbe(values)
[horizontal, vertical] = gradient(values);
palette = [bone(1); copper(2)];
filtered = transform(fft2(values));
end

function values = transform(spectrum)
values = real(ifft2(spectrum));
end
"""
    )
    code, _ = link([resize, smooth, "gridProbe"], [root, probe])
    differences, _ = link(["differenceProbe"], [probe],
                          declared_sources={"differenceProbe": (probe / "gridProbe.m", "differenceProbe")})
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]

reference = json.loads(Path(sys.argv[1]).read_text())
z = np.array([[1., 3., 7.], [2., 4., 8.]])
tolerance = 8 * np.spacing(8.)
np.testing.assert_allclose(entries[resize](z, [4, 5]), reference["resized"], atol=tolerance, rtol=0)
np.testing.assert_allclose(entries[smooth](z, 0.6), reference["smooth"], atol=tolerance, rtol=0)
filtered, samples, rgb, empty, unit, explicit, mesh = entries["gridProbe"](z)
np.testing.assert_array_equal(filtered, reference["conv"])
np.testing.assert_array_equal(samples, np.asarray(reference["nans"], dtype=float))
np.testing.assert_array_equal(rgb, reference["rgb"])
assert empty.shape == (0, 2)
assert matlab_shape(unit) == (1, 2)
np.testing.assert_array_equal(unit, [2., 6.5])
np.testing.assert_array_equal(explicit, unit)
# MATLAB treats row/column queries as a Cartesian grid in either order.
assert mesh.dtype == np.float32
np.testing.assert_array_equal(mesh, [[1, 2, 9], [2.75, 3, 8.25]])
test_grid = np.array([[1., 3., 9.], [8., 4., 6.]])
x, y = np.array([1., 1.5, 3.]), np.array([1., 1.25])
np.testing.assert_array_equal(interpolate_grid(test_grid, x[:, None], y, "linear"), mesh)
np.testing.assert_array_equal(interpolate_grid(test_grid, x, x, "linear", 0), [1, 4, 0])
np.testing.assert_array_equal(interpolate_grid(test_grid, 1., y, "linear"), [[1], [2.75]])
np.testing.assert_array_equal(interpolate_grid(test_grid, x[:, None], 2., "linear"), [[8, 6, 6]])
for xq, yq in ((x, y), (x[:, None], y[:, None]), (z, 2.), (x.astype(np.float32), x[:, None])):
    with np.testing.assert_raises(NumericalError):
        interpolate_grid(test_grid, xq, yq, "linear")
for shape in ((2, 3, 2), (2, 1, 3), (1, 2, 3)):
    with np.testing.assert_raises(NumericalError):
        interpolate_grid(np.ones(shape), 1., 1., "linear")
scope = {}
exec(differences, scope)
dx, dy, palette, restored = scope["ENTRIES"]["differenceProbe"](z)
np.testing.assert_allclose(dx, [[2, 3, 4], [2, 3, 4]], rtol=0, atol=0)
np.testing.assert_allclose(dy, [[1, 1, 1], [1, 1, 1]], rtol=0, atol=0)
np.testing.assert_array_equal(palette, [[.125, .125, .125], [0, 0, 0], [1, .7812, .4975]])
np.testing.assert_allclose(restored, z, atol=tolerance, rtol=0)
print("PASS compiled linear resizing, Gaussian smoothing, indexed RGB and empty shape")
