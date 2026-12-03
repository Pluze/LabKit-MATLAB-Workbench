"""Compare the compiled DTA load facade with native CV/CT reference results."""
import json
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import json_encode

coverage = Path(__file__).resolve().parent
folder = Path(sys.argv[1]).resolve()
code, _ = link(["cvctLoadCall"], [coverage])
scope = {}
exec(code, scope)
callback = scope["ENTRIES"]["cvctLoadCall"]
rows = json.loads((folder / "cvct-load.json").read_text())
for row in rows:
    name = row["status"]["filepath"]
    item, status = callback(str(folder / name), row["expected"])
    status["filepath"] = name
    status["message"] = status["message"].replace(str(folder) + "/", "")
    if status["ok"]:
        item["filepath"] = name
    assert json.loads(json_encode(status)) == row["status"], (name, status)
    candidate = json.loads(json_encode(item))
    expected = row["item"]
    assert candidate == expected, (name, [key for key in candidate if candidate[key] != expected[key]])
print(f"PASS {len(rows)} compiled CV/CT load cases including full curves, metadata, logs, and status")
