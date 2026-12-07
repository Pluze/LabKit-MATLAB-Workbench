"""Compare generated text behavior with the reference from MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import Text, json_encode

coverage = Path(__file__).resolve().parent
code, _ = link(["charCaseProbe"], [coverage])
namespace = {}
exec(code, namespace)
reference = json.loads(Path(sys.argv[1]).read_text())
probe = namespace["ENTRIES"]["charCaseProbe"]
for user_text, expected in zip(("alpha", "\u00e9cho"), reference, strict=True):
    assert json.loads(json_encode(probe(Text(user_text)))) == expected
print("PASS two compiled MATLAB character cases")
