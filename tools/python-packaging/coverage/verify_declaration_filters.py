"""Compare shared declaration calls with their native MATLAB filter rows."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from declaration_source import DeclarationEvaluator
from translate_ast import TranslationError

reference = json.loads(Path(sys.argv[1]).read_text())
with TemporaryDirectory() as directory:
    root = Path(directory)
    probe = root / "filterProbe.m"
    probe.write_text(
        """function out = filterProbe()
out = {labkit.image.fileDialogFilter(), ...
       labkit.image.fileDialogFilter(IncludeAll=true), ...
       labkit.thermal.fileDialogFilter(), ...
       labkit.thermal.fileDialogFilter("includeall", 1)};
end
"""
    )
    evaluator = DeclarationEvaluator(root)
    actual = evaluator.function(probe, "filterProbe")
    actual = [list(value) if value and isinstance(value[0], list) else [list(value)] for value in actual]
    assert actual == reference, (actual, reference)
    assert {path.name for path in evaluator.sdk_files} == {"fileDialogFilter.m"}
    assert len(evaluator.sdk_files) == 2

    invalid = root / "invalidFilter.m"
    invalid.write_text(
        'function out = invalidFilter()\n'
        'out = labkit.image.fileDialogFilter(IncludeAll="yes");\nend\n'
    )
    try:
        evaluator.function(invalid, "invalidFilter")
    except TranslationError as error:
        assert "invalid value for IncludeAll" in str(error)
    else:
        raise AssertionError("Invalid IncludeAll value was accepted")
print("PASS image and thermal filter declaration parity")
