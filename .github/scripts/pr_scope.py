"""Choose the PR jobs from the complete diff of the tested merge result."""
import re
import subprocess
from pathlib import Path

GOVERNANCE = re.compile(Path(__file__).with_name("agent_governance_text.pattern").read_text().strip())
APP = re.compile(r"(?:apps|tests/specs/apps)/[^/]+/[^/]+/.+\.m")
PYTHON_WORKFLOWS = Path(__file__).resolve().parents[2] / "tools/python-packaging/coverage/workflow_apps.tsv"


def validation_scope(paths):
    scope = "policy"
    if not paths:
        return "full"
    for path in paths:
        if path == "README.md" or (path.startswith("docs/") and path.endswith(".md")):
            if scope == "policy":
                scope = "docs"
        elif GOVERNANCE.fullmatch(path):
            continue
        elif APP.fullmatch(path) and Path(path).is_file() and "\n" not in path and "\r" not in path:
            scope = "apps"
        else:
            return "full"
    return scope


def needs_python_packaging(paths, scope):
    apps = tuple(line.split("\t")[1] for line in PYTHON_WORKFLOWS.read_text(encoding="utf-8").splitlines())
    prefixes = tuple(f"{root}/{app}/" for root in ("apps", "tests/specs/apps") for app in apps)
    return scope == "full" or any(path.startswith(prefixes) for path in paths)


def merge_paths():
    raw = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", "HEAD^1", "HEAD"])
    return [p.decode("utf-8") for p in raw.split(b"\0") if p]


if __name__ == "__main__":
    import sys

    paths = merge_paths()
    scope = validation_scope(paths)
    if len(sys.argv) == 1:
        print(scope)
    elif sys.argv[1:] == ["--python-packaging"]:
        print("true" if needs_python_packaging(paths, scope) else "false")
    elif sys.argv[1:] == ["--app-paths"] and scope == "apps":
        for path in paths:
            if APP.fullmatch(path):
                print(path)
    else:
        raise SystemExit("Expected a focused App diff for --app-paths")
