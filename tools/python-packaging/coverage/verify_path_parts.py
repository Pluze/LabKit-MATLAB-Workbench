"""Compare generated path parts and grouped record keys with MATLAB."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import Text, json_encode

coverage = Path(__file__).resolve().parent
refs = set()
code, _ = link(["pathPartsProbe", "uniqueFieldsProbe"], [coverage], target_references=refs)
assert "_m_paths.file_parts" in refs
record_code, _ = link(["uniqueFieldsProbe"], [coverage])
assert "file_paths_runtime" not in record_code
namespace = {}
exec(code, namespace)
entries = namespace["ENTRIES"]
paths = ["/tmp/a b.tar.gz", "plain.csv", ".profile", "relative/trailing/", "/",
         "a//b.csv", "..", "a.", "a\\b.csv", Text("part.csv")]
reference = json.loads(Path(sys.argv[1]).read_text())
for value, expected in zip(paths, reference["paths"], strict=True):
    result = entries["pathPartsProbe"](value)
    assert all(type(item) is type(value) for item in result.values())
    assert result == expected, (value, result, expected)
actual = json.loads(json_encode(entries["uniqueFieldsProbe"]()))
assert actual == reference["unique"], actual
print("PASS 10 compiled path splits and MATLAB record-key deduplication")
