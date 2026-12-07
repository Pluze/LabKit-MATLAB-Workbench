"""Check source-only declaration value operations against native MATLAB."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from declaration_source import DeclarationEvaluator

root, reference = map(Path, sys.argv[1:])
with TemporaryDirectory(prefix="LabKit declaration values ") as folder:
    probe = Path(folder, "valueProbe.m")
    probe.write_text(
        'function value = valueProbe()\n'
        'omega = string(char(hex2dec("03A9")));\n'
        'label = @(prefix) prefix + omega;\n'
        'omega = "changed";\n'
        'value = struct("catalog",eis.impedanceDisplay.catalog(),'
        ' "groups",eis.workbench.groupChoices(struct("name",{})),'
        ' "captured",label("k"));\n'
        'end\n',
        encoding="utf-8",
    )
    actual = DeclarationEvaluator(root.resolve()).function(probe, "valueProbe")
assert actual == json.loads(reference.read_text(encoding="utf-8")), actual
print("PASS EIS Unicode unit catalog, empty group choice and captured scalar helper")
