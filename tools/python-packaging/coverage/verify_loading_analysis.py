"""Verify compiled cumulative maxima and valid convolution against MATLAB R2025a."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link, runtime_requirements

with TemporaryDirectory(prefix="LabKit loading analysis ") as directory:
    root = Path(directory)
    (root / "loadingProbe.m").write_text("""function [maximum, included, valid] = loadingProbe(x, k)
maximum = cummax(x);
included = cummax(x, 'includenan');
valid = conv(x, k, 'valid');
end
""", encoding="utf-8")
    targets = set()
    source, _ = link(["loadingProbe"], [root], target_references=targets)
    assert runtime_requirements(targets) == ({"matlab_numeric.py"}, [])
    scope = {}
    exec(source, scope)
    probe = scope["ENTRIES"]["loadingProbe"]

    values = np.array([[np.nan, -2., np.nan, 1., np.nan]], dtype=np.float32)
    maximum, included, valid = probe(values, [[1], [1]], _m_nargout=3)
    np.testing.assert_array_equal(maximum, [[np.nan, -2, -2, 1, 1]])
    assert maximum.dtype == np.float32 and included.dtype == np.float32
    np.testing.assert_array_equal(included, np.full((1, 5), np.nan))
    assert valid.dtype == np.float32

    for values, expected in ((np.array([[1, 2, 3]]), [3, 5]),
                             (np.array([[1], [2], [3]]), [[3], [5]])):
        maximum, _, valid = probe(values, [[1, 1]], _m_nargout=3)
        np.testing.assert_array_equal(maximum, values)
        assert maximum.dtype == values.dtype
        np.testing.assert_array_equal(valid, expected)

    _, _, short = probe(np.array([[1], [2]], dtype=np.float32), [[1, 1, 1]], _m_nargout=3)
    assert short.shape == (0, 1) and short.dtype == np.float32

print("PASS compiled cumulative maxima and shape-preserving valid convolution")
