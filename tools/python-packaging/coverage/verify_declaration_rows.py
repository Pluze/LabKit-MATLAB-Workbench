"""Compare cross-domain MATLAB declaration row operations."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from declaration_source import DeclarationEvaluator
from translate_ast import TranslationError

reference = Path(sys.argv[1])
with TemporaryDirectory(prefix="LabKit declaration rows ") as folder:
    root = Path(folder)
    source = root / "rowProbe.m"
    source.write_text(
        'function out = rowProbe()\n'
        'names = struct("wanted","known");\n'
        'key = char("wanted");\n'
        'tags = string(["first","second"]);\n'
        'out = struct("field",names.(key),"row",\'x\'+tags,'
        ' "pair",tags+["1","2"],"limits",[eps realmax]);\n'
        'end\n',
        encoding="utf-8",
    )
    cell_source = root / "cellProbe.m"
    cell_source.write_text(
        "function out = cellProbe()\na = {'first','second'};\nout = [a(2),{'extra'}];\nend\n",
        encoding="utf-8",
    )
    arrays = root / "arrayProbe.m"
    arrays.write_text("""function value = arrayProbe()
labels = string(2 .^ (3:-1:1));
before = labels;
labels(1) = "changed";
value = struct("row",reshape(labels,1,[]),"original",before, ...
    "flattened",reshape([1 2;3 4],1,[]),"flags",true(1,3), ...
    "expanded",[2] .^ [1 2 3],"scalar",2 .^ 3);
end
""")
    multiple = root / "outputsProbe.m"
    multiple.write_text("""function value = outputsProbe()
first = pair("left");
[again,second] = pair("right");
[~,last] = pair("left");
value = {first,again,second,last};
end

function [first,second] = pair(side)
first = side;
if nargout == 2
    if side == "left"
        second = "L";
    else
        second = "R";
    end
end
end
""")
    evaluator = DeclarationEvaluator(root)
    result = evaluator.function(source, "rowProbe")
    assert evaluator.function(multiple, "outputsProbe") == ["left", "right", "R", "L"]
    try:
        evaluator.function(multiple, "pair", ("left",), requested=3)
    except TranslationError as error:
        assert "requested 3 outputs" in str(error)
    else:
        raise AssertionError("An unavailable output was accepted")
    result["indexed"] = evaluator.function(cell_source, "cellProbe")
    assert evaluator.function(arrays, "arrayProbe") == {
        "row": ["changed", "4", "2"], "original": ["8", "4", "2"],
        "flattened": [1, 3, 2, 4], "flags": [True, True, True],
        "expanded": [2, 4, 8], "scalar": 8,
    }
assert result == json.loads(reference.read_text(encoding="utf-8")), result
print("PASS MATLAB scalar field selection, cell indexing and concatenation, string rows, numeric constants and multiple outputs")
