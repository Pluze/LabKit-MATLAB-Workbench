"""Check generated array guards and scalar short-circuit evaluation."""
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link

SOURCE = """function result = truthProbe()
count = 0;
while [true count < 2]
    count = count + 1;
end
result = struct("loop",count,"empty",asCondition([]), ...
    "all",asCondition([1 2]),"some",asCondition([1 0]),"char",asCondition('a'));
result.skipsAnd = false && failOperand();
result.skipsOr = true || failOperand();
result.arrayAnd = false;
if [true false] & failOperand()
    result.arrayAnd = true;
end
result.arrayOr = false;
if [true true] | failOperand()
    result.arrayOr = true;
end
try
    if ([false false] & failOperand()) == false
        result.eager = "unexpected";
    end
catch caught
    result.eager = caught.identifier;
end
try
    result.nonScalar = [1 2] && true;
catch caught
    result.nonScalar = caught.identifier;
end
try
    asCondition([0 NaN]);
catch caught
    result.nan = caught.identifier;
end
end

function result = asCondition(value)
result = false;
if value
    result = true;
end
end

function value = failOperand()
value = false;
error("Probe:Right", "RHS evaluated");
end
"""

with TemporaryDirectory(prefix="LabKit condition truth ") as directory:
    root = Path(directory)
    (root / "truthProbe.m").write_text(SOURCE, encoding="utf-8")
    code, _ = link(["truthProbe"], [root])
    scope = {}
    exec(code, scope)
    assert scope["ENTRIES"]["truthProbe"]() == {
        "loop": 2, "empty": False, "all": True, "some": False, "char": True,
        "skipsAnd": False, "skipsOr": True, "arrayAnd": False, "arrayOr": True,
        "eager": "Probe:Right", "nonScalar": "MATLAB:nonLogicalConditional",
        "nan": "MATLAB:nologicalnan",
    }
print("PASS generated array guards, skipped operands, and catchable MATLAB diagnostics")
