"""Verify compiled public DTA curve extraction against MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import json_encode

coverage = Path(__file__).resolve().parent
code, _ = link(["curveXYProbe"], [coverage])
scope = {}
exec(code, scope)
actual = json.loads(json_encode(scope["ENTRIES"]["curveXYProbe"]()))
assert actual == json.loads(Path(sys.argv[1]).read_text()), actual
print("PASS paired NaN removal, exact headers, duplicate-first, infinity and output shape")
