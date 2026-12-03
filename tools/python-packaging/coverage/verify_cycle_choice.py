"""Check generated cycle selection predicates against native MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import json_encode

coverage = Path(__file__).resolve().parent
code, _ = link(["cycleChoiceProbe"], [coverage])
scope = {}
exec(code, scope)
result = json.loads(json_encode(scope["ENTRIES"]["cycleChoiceProbe"]()))
assert result == json.loads(Path(sys.argv[1]).read_text()), result
print("PASS text comparisons and logical versus numeric and scalar predicates")
