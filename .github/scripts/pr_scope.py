"""Choose the PR jobs from the complete diff of the tested merge result."""
import re
import subprocess
from pathlib import Path

GOVERNANCE = re.compile(Path(__file__).with_name("agent_governance_text.pattern").read_text().strip())
APP = re.compile(r"(?:apps|tests/specs/apps)/[^/]+/[^/]+/.+\.m")
PYTHON_TOOL = re.compile(
    r"tools/python-packaging/(?:[^/]+\.py|(?:target|coverage)/[^/]+\.py|pyproject\.toml|uv\.lock)"
)


def validation_scope(paths):
    """Return the MATLAB/documentation scope and whether Python validation is needed."""
    scope = "policy"
    python = False
    if not paths:
        return "full", True
    for path in paths:
        if "\n" in path or "\r" in path:
            return "full", True
        if path == "README.md" or (path.startswith("docs/") and path.endswith(".md")):
            if scope == "policy":
                scope = "docs"
        elif GOVERNANCE.fullmatch(path):
            continue
        elif PYTHON_TOOL.fullmatch(path):
            python = True
        elif APP.fullmatch(path) and Path(path).is_file():
            scope = "apps"
            python |= path.startswith("apps/")
        else:
            return "full", True
    return scope, python


def merge_paths():
    raw = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", "HEAD^1", "HEAD"])
    return [p.decode("utf-8") for p in raw.split(b"\0") if p]


if __name__ == "__main__":
    import sys

    paths = merge_paths()
    scope, python = validation_scope(paths)
    if len(sys.argv) == 1:
        print(scope)
    elif sys.argv[1:] == ["--python-packaging"]:
        print("true" if python else "false")
    elif sys.argv[1:] == ["--app-paths"] and scope == "apps":
        for path in paths:
            if APP.fullmatch(path):
                print(path)
    else:
        raise SystemExit("Expected a focused App diff for --app-paths")
