"""Compare a source-only declaration with MATLAB PlatformPlan."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from declaration_plan import source_plan
from declaration_source import evaluate_declaration

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("reference", type=Path)
parser.add_argument("--plan-only", action="store_true", help="Skip the Chrono-specific source checks")
args = parser.parse_args()
source = args.source
reference = json.loads(args.reference.read_text())
assert source_plan(source, reference["commit"]) == reference
if args.plan_only:
    print(f"PASS complete source-only plan for {reference['definition']['AppId']}")
    sys.exit(0)
actual = evaluate_declaration(source)
meta = reference["definition"]
for key in ("AppId", "AppVersion", "Entrypoint", "Title", "DisplayName", "Family", "Updated",
            "CreateState", "RefreshState", "PresentWorkbench"):
    assert actual[key] == meta[key], key
assert actual["Requirements"] == {item["facade"]: item["range"] for item in meta["Requirements"]["facades"]}


def layout_nodes(value):
    if isinstance(value, dict) and value.get("constructor", "").startswith("labkit.app.layout."):
        yield value
        for child in [*value["arguments"], *value["options"].values()]:
            yield from layout_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from layout_nodes(child)


declared = {}
for node in layout_nodes(actual["Workbench"]):
    args = node["arguments"]
    if args and isinstance(args[0], str):
        declared[args[0]] = node
plan = {node["Id"]: node for node in reference["nodes"]}
for key, node in declared.items():
    assert node["constructor"].endswith("." + plan[key]["Kind"]), key
for key, options in {
    "files": ("Bind", "SelectionBind", "Filters", "PathFilter", "SourceRole"),
    "xAxis": ("Bind", "Choices"),
    "lineWidth": ("Bind", "Limits", "Step"),
    "overlayPlots": ("AxisIds", "AxisTitles", "XLabels", "YLabels", "Layout"),
}.items():
    for option in options:
        assert declared[key]["options"][option] == plan[key]["Configuration"].get(
            option, plan[key].get(option)), (key, option)
assert declared["overlayPlots"]["arguments"][1] == plan["overlayPlots"]["Renderer"]
assert declared["exportCurves"]["arguments"][2] == plan["exportCurves"]["Signals"][0]["Callback"]
assert evaluate_declaration(source) == actual

with TemporaryDirectory(prefix="LabKit declaration source ") as folder:
    copied = Path(folder) / "app"
    shutil.copytree(source, copied)
    definition = next(copied.glob("+*/definition.m"))
    before = definition.read_text(encoding="utf-8")
    old = 'DisplayName="Chrono Overlay"'
    assert old in before
    definition.write_text(before.replace(old, 'DisplayName="Changed overlay"'), encoding="utf-8")
    assert evaluate_declaration(copied)["DisplayName"] == "Changed overlay"
print(f"PASS Python-only declaration metadata, {len(declared)} explicit nodes, callback references and source edit")
