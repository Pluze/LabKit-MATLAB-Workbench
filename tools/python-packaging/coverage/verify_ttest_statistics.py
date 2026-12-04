"""Verify compiled T-Test Wizard statistics and extreme tail behavior."""
from math import atan, pi
from pathlib import Path

import numpy as np

from link_matlab import link, runtime_requirements
from matlab_subset import StructVector, Text

root = Path(__file__).resolve().parents[3] / "apps" / "statistics" / "ttest_wizard"
group_entry = "ttest_wizard.testRun.runGroupTTests"
test_entry = "ttest_wizard.testRun.runTTest"
targets = set()
code, _ = link([group_entry, test_entry], [root], target_references=targets)
modules, groups = runtime_requirements(targets)
assert "matlab_numeric.py" in modules and groups == ["mat"]
scope = {}
exec(code, scope)
group_test = scope["ENTRIES"][group_entry]
test = scope["ENTRIES"][test_entry]

first = np.array([1.2, 1.4, 1.3, 1.5])
second = np.array([1.8, 1.7, 2., 1.9, 1.6])
groups = StructVector([dict(label=Text("A"), values=first), dict(label=Text("B"), values=second)])
options = dict(method=Text("welch"), alternative=Text("two_sided"), alpha=.05)

# Numerical references and Cauchy tail oracle are from TTestRunSpec.
welch, = group_test(groups, options)
assert welch["ok"] and welch["labelA"] == "A" and welch["labelB"] == "B"
np.testing.assert_allclose([welch["tStatistic"], welch["degreesOfFreedom"], welch["pValue"]],
                           [-4.70009671080384, 6.98076923076923, .00222460334889963], rtol=1e-11)
for method, expected_p in (("welch", .00222460334889963), ("pooled", .0025359960802581)):
    result, = group_test(groups, {**options, "method": Text(method)})
    np.testing.assert_allclose(result["pValue"], expected_p, rtol=1e-11)
labels = dict(labelA=Text("A"), labelB=Text("B"))
paired = test(first, second[:4], {**options, **labels, "method": Text("paired")})
assert paired["ok"] and paired["nPairs"] == 4
invalid = test(first, second, {**options, **labels, "method": Text("paired")})
assert not invalid["ok"] and invalid["status"] == "unequal_pairs"
for sign, alternative in ((1, "greater"), (-1, "less")):
    tail = test(sign * np.array([1e15 - 1, 1e15 + 1]), np.zeros(2),
                {**options, **labels, "alternative": Text(alternative)})
    assert tail["ok"] and tail["degreesOfFreedom"] == 1
    np.testing.assert_allclose(tail["pValue"], atan(1 / abs(tail["tStatistic"])) / pi, rtol=1e-12)
print("PASS compiled grouped Welch, pooled, paired rejection and exact Cauchy tail oracle")
