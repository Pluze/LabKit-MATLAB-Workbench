"""Compare selective line deletion and ordering with native MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import GraphicsAxis, json_encode

coverage = Path(__file__).resolve().parent
code, _ = link(["taggedLinesProbe"], [coverage])
scope = {}
exec(code, scope)
axis = GraphicsAxis()
result = scope["ENTRIES"]["taggedLinesProbe"](axis)
reference = json.loads(Path(sys.argv[1]).read_text())
assert json.loads(json_encode(result)) == reference["out"], result
line, = axis.vectors
assert line.tag == reference["tag"] and line.width == reference["width"]
print("PASS line lookup order, mixed widths, selective deletion and handle validity")
