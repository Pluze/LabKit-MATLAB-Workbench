"""Compare linked pulse detection with a native MATLAB synthetic reference."""
import json
from math import isclose
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import StructVector, json_encode

with TemporaryDirectory(prefix="LabKit pulse link ") as folder:
    Path(folder, "detectPulseProbe.m").write_text(
        "function [pulse, message] = detectPulseProbe(t, Im, meta, mode)\n"
        "[pulse, message] = labkit.dta.detectPulses(t, Im, meta, mode);\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["detectPulseProbe"], [Path(folder)])
scope = {}
exec(code, scope)
detect = scope["ENTRIES"]["detectPulseProbe"]


def compare(actual, expected):
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys(), (actual, expected)
        for key, value in expected.items():
            compare(actual[key], value)
    elif isinstance(expected, float):
        assert isclose(actual, expected, abs_tol=1e-12, rel_tol=1e-12), (actual, expected)
    else:
        assert actual == expected, (actual, expected)


cases = json.loads(Path(sys.argv[1]).read_text())
for case in cases:
    metadata = case["metadata"]
    if "steps" in metadata:
        rows = metadata["steps"]
        metadata = {"steps": StructVector(
            {key: np.nan if value is None else value for key, value in row.items()} for row in rows)}
    pulse, message = detect(np.array(case["time"], dtype=float).reshape(-1, 1),
                            np.array(case["current"], dtype=float).reshape(-1, 1),
                            metadata, np.array([]) if case["mode"] == [] else case["mode"],
                            _m_nargout=2)
    assert message == case["message"], (message, case["message"])
    compare(json.loads(json_encode(pulse)), case["pulse"])
print(f"PASS {len(cases)} linked MATLAB pulse detection cases")
