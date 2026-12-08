"""Route the complete tested Git diff to the owners of its validation."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess

GOVERNANCE = re.compile(Path(__file__).with_name("agent_governance_text.pattern").read_text().strip())
PYTHON_TOOL = "tools/python-packaging/"
NATIVE_LAUNCHER = "+labkit/+app/+internal/+launcher/"
COMPILER = frozenset({
    "ast_probe.py", "build_diagnostics.py", "declaration_plan.py", "declaration_source.py",
    "declared_package.py", "extract_plan.m", "facade_requirements.py",
    "link_matlab.py", "translate_ast.py",
})


@dataclass
class Scope:
    matlab: str = "none"
    python: str = "none"
    docs: bool = False


def validation_scope(paths, exists=Path.is_file):
    """Route known boundaries; MATLAB resolves focused evidence with its catalog."""
    scope = Scope()
    matlab_lanes = ("none", "focused", "full")
    python_lanes = ("none", "linked", "source", "full")
    if not paths:
        return Scope("full", "full", True)
    for path in paths:
        if (any(c in path for c in "\n\r\\:") or path != path.strip() or ".." in path or
                any(0xD800 <= ord(c) <= 0xDFFF for c in path)):
            return Scope("full", "full", True)
        matlab, python, docs = path_scope(path)
        if matlab is None or ((matlab == "focused" or python == "linked") and not exists(Path(path))):
            return Scope("full", "full", True)
        scope.matlab = max(matlab, scope.matlab, key=matlab_lanes.index)
        scope.python = max(python, scope.python, key=python_lanes.index)
        scope.docs |= docs
    return scope


def path_scope(path):
    if GOVERNANCE.fullmatch(path):
        return "none", "none", False
    if path.startswith(PYTHON_TOOL):
        relative = path.removeprefix(PYTHON_TOOL)
        if relative == "README.md":
            return "none", "none", True
        if relative in COMPILER or relative.startswith("coverage/") and not relative.endswith((".sh", ".ps1")):
            return "none", "source", False
        # Runtime modules, distribution, lockfiles, bundle targets and launch scripts.
        return "none", "full", False
    if path in ("launcher.py", "launch.sh", "launch.command", "launch.cmd", "launch.ps1"):
        return "none", "full", False
    if path == "README.md" or path.startswith("docs/"):
        return "none", "none", True
    if path in (".github/workflows/ci.yml", ".github/scripts/pr_scope.py", ".gitattributes",
                ".github/scripts/runDevelopmentFeedback.m", ".github/scripts/python_impact.py"):
        return "full", "full", True
    if path in ("+labkit/+app/+internal/+native/lightAppearance.m",
                "+labkit/+app/+internal/+native/private/nativeLayoutPolicy.m"):
        return "full", "full", True
    if path == "tools/docs/assets/labkit-perspective.svg":
        return "focused", "full", True
    if path.startswith((".github/actions/", ".github/workflows/python")) or path in (
            ".github/workflows/release.yml", ".github/scripts/build_python_release_assets.sh"):
        return "none", "full", False
    if path == ".github/workflows/docs-pages.yml":
        return "none", "none", True
    if path.startswith(".agents/"):
        return "focused", "none", False
    if path.startswith((".github/scripts/", ".github/ISSUE_TEMPLATE/")) or path in (
            ".github/requirements.txt", ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/RELEASE_NOTES_TEMPLATE.md", ".github/SUPPORT.md", ".gitignore", ".mailmap"):
        return ("focused" if path.endswith(".m") else "none"), "none", False
    if path.startswith(("tests/+labkittest/", "tests/+testfixtures/")) or path in (
            "buildfile.m", ".github/app-test-costs.json", ".github/workflows/development-feedback.yml"):
        return "full", "none", False
    if path.startswith("tests/specs/"):
        return "focused", "none", False
    if path.startswith("tools/"):
        if path.split("/")[1] in ("codecheck", "deployment", "docs", "maintenance", "profiling"):
            return "focused", "none", path.startswith("tools/docs/")
        return None, None, False
    if path in {NATIVE_LAUNCHER + name for name in ("writePythonPackageRequest.m", "runPythonPackageBuild.m")}:
        return "focused", "source", True
    if path == "labkit_launcher.m" or path.startswith(NATIVE_LAUNCHER):
        return "focused", "none", True
    if path.startswith(("+labkit/+app/", "+labkit/+contract/")):
        return "full", "linked", True
    if re.fullmatch(r"\+labkit/\+[^/]+/.+\.m", path) or re.fullmatch(r"apps/[^/]+/[^/]+/.+", path):
        return "focused", "linked", True
    return None, None, False


def changed_paths(base, head):
    raw = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"])
    return [os.fsdecode(path) for path in raw.split(b"\0") if path]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", nargs=2, metavar=("BASE", "HEAD"), default=("HEAD^1", "HEAD"))
    parser.add_argument("--feedback", action="store_true")
    parser.add_argument("--paths-file", type=Path)
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    paths = changed_paths(*args.range)
    scope = validation_scope(paths)
    if args.paths_file and (scope.matlab == "focused" or scope.python == "linked"):
        args.paths_file.write_text("".join(path + "\n" for path in paths), encoding="utf-8")
    if args.feedback:
        print("matlab=" + ("true" if scope.matlab != "none" or scope.docs else "false"))
        print("python=" + ("true" if scope.python in ("source", "full") else "false"))
    elif args.github_output:
        with args.github_output.open("a") as output:
            for name, value in vars(scope).items():
                print(f"{name}={json.dumps(value) if isinstance(value, bool) else value}", file=output)
        print(f"MATLAB: {scope.matlab} · Python: {scope.python} · Documentation: {scope.docs}")
    else:
        print(json.dumps(vars(scope), sort_keys=True))


if __name__ == "__main__":
    main()
