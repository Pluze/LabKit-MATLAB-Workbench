"""Compare compiled synthetic solves against the same MATLAB probe."""
from pathlib import Path
import sys

import numpy as np
from scipy.io import loadmat

from link_matlab import link
from matlab_values import Text


def compare(actual, expected, path):
    for key, value in expected.items():
        field = f"{path}.{key}"
        observed = actual[key]
        if isinstance(value, dict):
            compare(observed, value, field)
            continue
        reference = np.asarray(value)
        if not reference.size or reference.dtype.kind not in "iufb":
            continue
        # simplify_cells removes singleton dimensions. Preserve every spatial,
        # temporal and scenario dimension in non-vector data.
        observed = np.squeeze(observed)
        finite = np.isfinite(reference)
        scale = np.max(abs(reference[finite]), initial=0)
        # Allow ten times the transport stopping residual for double outputs
        # and about 17 single-precision epsilons for rounded frame storage.
        tolerance = 2e-6 if reference.dtype == np.float32 else 1e-8
        np.testing.assert_allclose(observed, reference, rtol=0, atol=tolerance*scale, err_msg=field)
        error = np.max(abs(observed[finite] - reference[finite]), initial=0)
        print(field, reference.shape, "max abs error", error)


coverage = Path(__file__).resolve().parent
root = coverage.parents[2] / "apps/wearable/iontophoresis_design"
code, _ = link(["designSolveProbe"], [coverage, root])
scope = {}
exec(code, scope)
modes = ("bulk", "parallel", "limited", "layer", "default")
for index, mode in enumerate(modes, 1):
    print(f"Solving {mode} [{index}/{len(modes)}]", flush=True)
    reference = loadmat(Path(sys.argv[1]) / f"solve-{mode}.mat", simplify_cells=True)["result"]
    result = scope["ENTRIES"]["designSolveProbe"](Text(mode))
    compare(result, reference, mode)
    print("PASS", mode, flush=True)
