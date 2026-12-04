"""Run translated DIC registration against controlled geometry."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_values import NumericalError

ROOT = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_preprocess"
PREFIX = "dic_preprocess.analysisRun."
entries = [PREFIX + name for name in
           ("alignMovingToReference", "applyRigidTransform", "autoAlignMovingToReference")]
code, _ = link(entries, [ROOT])
scope = {}
exec(code, scope)
manual, warp, automatic = (scope["ENTRIES"][entry] for entry in entries)

points = np.array([[3., 4.], [5., 4.], [3., 6.], [5., 6.]])
moving = np.zeros((12, 12), dtype=np.uint8)
moving[3:6, 2:5] = np.arange(9).reshape(3, 3) + 10
target = np.zeros_like(moving)
target[4:7, 4:7] = moving[3:6, 2:5]
aligned, transform = manual(target, moving, points + [2., 1.], points)
expected = np.array([[1., 0., 0.], [0., 1., 0.], [2., 1., 1.]])
np.testing.assert_allclose(transform, expected, atol=1e-10, rtol=0)
assert aligned.dtype == moving.dtype
np.testing.assert_array_equal(aligned, target)

reference = np.zeros((16, 18))
moving = np.zeros_like(reference)
reference[4:8, 6:11] = 1
moving[6:10, 3:8] = 1
aligned, transform, method, quality = automatic(reference, moving)
np.testing.assert_allclose(aligned, reference, atol=.002, rtol=0)
np.testing.assert_allclose(transform, [[1, 0, 0], [0, 1, 0], [3, -2, 1]], atol=.002, rtol=0)
assert "toolbox-free" in method and np.isfinite(quality["score"])

x, y = np.meshgrid(np.arange(1, 97), np.arange(1, 81))
reference = (np.sin(x / 4) + np.cos(y / 7) + 2 * np.exp(-((x - 29)**2 + (y - 23)**2) / 90)
             + 3 * np.exp(-((x - 68)**2 + (y - 57)**2) / 55))
angle = np.deg2rad(7)
rotation = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
center = (np.array(reference.shape[::-1]) + 1) / 2
expected = np.eye(3)
expected[:2, :2] = rotation
expected[2, :2] = center - center @ rotation + [4, -3]
moving = warp(reference, reference, np.linalg.inv(expected))
aligned, transform, method, quality = automatic(reference, moving)
assert np.linalg.norm(reference - aligned) < .45 * np.linalg.norm(reference - moving)
assert np.linalg.norm(transform[:2, :2] - rotation) < .05
np.testing.assert_allclose(quality["angleDegrees"],
                           np.rad2deg(np.arctan2(transform[0, 1], transform[0, 0])), atol=1e-12, rtol=0)
assert "rigid" in method and np.isfinite(quality["score"])
print("PASS compiled DIC point registration and source-owned automatic translation and rotation cases")


with TemporaryDirectory(prefix="LabKit RGB source ") as directory:
    root = Path(directory)
    (root / "rgbProbe.m").write_text(
        "function out = rgbProbe(varargin)\nout = labkit.image.rgb2gray(varargin{:});\nend\n",
        encoding="utf-8",
    )
    sources = set()
    code, _ = link(["rgbProbe"], [root], source_files=sources)
    assert any(path.parts[-3:] == ("+labkit", "+image", "rgb2gray.m") for path in sources)
scope = {}
exec(code, scope)
gray = scope["ENTRIES"]["rgbProbe"]
signed = np.array([[-96, 0, 0], [0, 100, 0], [0, 0, 100]], dtype=np.int16)
np.testing.assert_array_equal(gray(signed), np.repeat([[-29], [59], [11]], 3, axis=1))
assert gray(signed).dtype == np.int16
pixels = np.array([[[1., 0., 0.], [0., 1., 0.]]], dtype=np.float32)
np.testing.assert_array_equal(gray(pixels), np.array([[.2989, .5870]], dtype=np.float32))
assert gray(pixels).dtype == np.float32
for inputs, identifier in (
    ((), "MATLAB:narginchk:notEnoughInputs"),
    ((signed, 1), "MATLAB:TooManyInputs"),
    ((np.ones((2, 3), dtype=bool),), "MATLAB:rgb2gray:invalidType"),
    ((np.ones((2, 2)),), "labkit:image:rgb2gray:InvalidShape"),
):
    try:
        gray(*inputs)
    except NumericalError as error:
        assert error.identifier == identifier
    else:
        raise AssertionError(f"Expected {identifier}")
print("PASS source-linked RGB conversion for image and colormap classes and failure identifiers")
