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
result.skipsAnd = false && error("Unexpected RHS");
result.skipsOr = true || error("Unexpected RHS");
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
"""

with TemporaryDirectory(prefix="LabKit condition truth ") as directory:
    root = Path(directory)
    (root / "truthProbe.m").write_text(SOURCE, encoding="utf-8")
    code, _ = link(["truthProbe"], [root])
    scope = {}
    exec(code, scope)
    assert scope["ENTRIES"]["truthProbe"]() == {
        "loop": 2, "empty": False, "all": True, "some": False, "char": True,
        "skipsAnd": False, "skipsOr": True, "nonScalar": "MATLAB:nonLogicalConditional",
        "nan": "MATLAB:nologicalnan",
    }
print("PASS generated array guards, skipped operands, and catchable MATLAB diagnostics")
