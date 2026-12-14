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
    (root / "guardProbe.m").write_text(
        """function value = guardProbe()
if exist("polyshape","class") == 8
    value = unlinkedCapability();
else
    value = 0;
end
end
""", encoding="utf-8")
    try:
        link(["guardProbe"], [root])
    except TranslationError as error:
        assert "guardProbe.m" in error.location
    else:
        raise AssertionError("A missing capability silently selected a reduced workflow")

    workspace_source = root / "workspaceProbe.m"
    workspace_source.write_text(
        """function value = workspaceProbe()
value = 1;
if exist("assignin", "builtin") == 5
    assignin("base", "probe", value);
else
    value = 0;
end
end
""", encoding="utf-8")
    for check in (lambda: link(["workspaceProbe"], [root]),
                  lambda: DeclarationEvaluator(root).function(workspace_source, "workspaceProbe")):
        try:
            check()
        except TranslationError as error:
            assert "workspaceProbe.m" in error.location
        else:
            raise AssertionError("Workspace export was silently removed")

    (root / "variableProbe.m").write_text(
        """function value = variableProbe(create)
if create
    sample = [];
end
value = exist("sample", "var");
end
""", encoding="utf-8")
    code, _ = link(["variableProbe"], [root])
    scope = {}
    exec(code, scope)
    assert [scope["ENTRIES"]["variableProbe"](flag) for flag in (False, True)] == [0, 1]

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
    palette = scope["ENTRIES"]["availabilityProbe"]()
    assert palette.shape == (16, 3)
    np.testing.assert_allclose(palette[0], [.2422, .1504, .6603])
    assert scope["ENTRIES"]["shadowProbe"]() == 23
    assert scope["ENTRIES"]["truthProbe"]() == {
        "loop": 2, "empty": False, "all": True, "some": False, "char": True,
        "skipsAnd": False, "skipsOr": True, "arrayAnd": False, "arrayOr": True,
        "eager": "Probe:Right", "nonScalar": "MATLAB:nonLogicalConditional",
        "nan": "MATLAB:nologicalnan",
    }
print("PASS declaration NaN array shapes, generated array guards, short circuits, and diagnostics")
