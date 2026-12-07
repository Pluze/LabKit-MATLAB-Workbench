"""Compare compiled record removal with MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import json_encode

coverage = Path(__file__).resolve().parent
generated, _ = link(["removeFieldsProbe"], [coverage])
scope = {}
exec(generated, scope)
result = json.loads(json_encode(scope["ENTRIES"]["removeFieldsProbe"]()))
assert result == json.loads(Path(sys.argv[1]).read_text()), result
print("PASS MATLAB field removal, empty schema, missing-field diagnostic, and cell slice assignment")
