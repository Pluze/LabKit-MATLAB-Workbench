"""Compare compiled anonymous functions and arrayfun with MATLAB."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from link_matlab import link
from matlab_subset import json_encode

coverage = Path(__file__).resolve().parent
code, _ = link(["arrayFunProbe"], [coverage])
scope = {}
exec(code, scope)
result = scope["ENTRIES"]["arrayFunProbe"]()
expected = json.loads(Path(sys.argv[1]).read_text())
assert json.loads(json_encode(result)) == expected
with TemporaryDirectory(prefix="LabKit private functions ") as directory:
    source = Path(directory)
    private = source / "private"
    private.mkdir()
    (source / "wrapper.m").write_text("function value = wrapper(x)\nvalue = addOne(x);\nend\n")
    (private / "addOne.m").write_text("function value = addOne(x)\nvalue = addTwo(x)-1;\nend\n")
    (private / "addTwo.m").write_text("function value = addTwo(x)\nvalue = x+2;\nend\n")
    code, _ = link(["wrapper"], [source])
    scope = {}
    exec(code, scope)
    assert scope["ENTRIES"]["wrapper"](3) == 4
print("PASS MATLAB anonymous captures, arrayfun output modes, and scoped private calls")
