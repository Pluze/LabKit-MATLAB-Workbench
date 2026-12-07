"""Check generated array guards and scalar short-circuit evaluation."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ast_probe import TranslationError
from declaration_source import DeclarationEvaluator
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
    (root / "availabilityProbe.m").write_text(
        """function value = availabilityProbe()
if exist("parula", "file") == 2
    value = parula(16);
else
    value = 17;
end
if exist("assignin", "builtin") == 5
    assignin("base", "probe", value);
end
end
""", encoding="utf-8")
    (root / "shadowProbe.m").write_text(
        """function value = shadowProbe()
if exist("parula", "file") == 2
    value = 23;
else
    value = 9;
end
end

function value = exist(~, ~)
value = 2;
end
""", encoding="utf-8")
    (root / "unguardedProbe.m").write_text(
        "function value = unguardedProbe()\nvalue = parula(16);\nend\n", encoding="utf-8")
    try:
        link(["unguardedProbe"], [root])
    except TranslationError as error:
        assert error.code == "unlinked-call" and error.symbol == "parula"
    else:
        raise AssertionError("Unguarded Parula unexpectedly linked")

    (root / "overflowProbe.m").write_text(
        "function value = overflowProbe()\nvalue = 1e309;\nend\n", encoding="utf-8")
    try:
        link(["overflowProbe"], [root])
    except TranslationError as error:
        assert error.phase == "code generation"
        assert "overflowProbe.m:2" in error.location
        assert "exceeds the finite range" in str(error)
    else:
        raise AssertionError("An overflowing numeric literal unexpectedly linked")

    (root / "optionProbe.m").write_text(
        'function value = optionProbe()\nvalue = table(1, VariableNames=["A"], VariableNames=["B"]);\nend\n',
        encoding="utf-8")
    try:
        link(["optionProbe"], [root])
    except TranslationError as error:
        assert error.phase == "semantic" and error.code == "duplicate-named-option", error
        assert error.symbol == "VariableNames" and "optionProbe.m:2" in error.location, error
    else:
        raise AssertionError("Repeated named options unexpectedly linked")

    nan_source = root / "nanProbe.m"
    nan_source.write_text(
        'function value = nanProbe()\n'
        'value = struct("empty", NaN(0, 2), "filled", nan(1, 2));\n'
        'end\n',
        encoding="utf-8",
    )
    declaration = DeclarationEvaluator(root).function(nan_source, "nanProbe")
    assert declaration["empty"].shape == (0, 2)
    assert declaration["filled"].shape == (1, 2)
    assert np.isnan(declaration["filled"]).all()

    code, _ = link(["truthProbe", "availabilityProbe", "shadowProbe"], [root])
    scope = {}
    exec(code, scope)
    assert scope["ENTRIES"]["availabilityProbe"]() == 17
    assert scope["ENTRIES"]["shadowProbe"]() == 23
    assert scope["ENTRIES"]["truthProbe"]() == {
        "loop": 2, "empty": False, "all": True, "some": False, "char": True,
        "skipsAnd": False, "skipsOr": True, "arrayAnd": False, "arrayOr": True,
        "eager": "Probe:Right", "nonScalar": "MATLAB:nonLogicalConditional",
        "nan": "MATLAB:nologicalnan",
    }
print("PASS declaration NaN array shapes, generated array guards, short circuits, and diagnostics")
