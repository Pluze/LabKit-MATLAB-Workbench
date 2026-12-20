#!/usr/bin/env python3
"""Enforce trusted task-branch integration and component version transitions."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Callable


VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
APP_VERSION = re.compile(r'\bAppVersion\s*=\s*"(\d+\.\d+\.\d+)"')
APP_ENTRYPOINT = re.compile(r'\bEntrypoint\s*=\s*"([^"]+)"')
FACADE_VERSION = re.compile(
    r'\bversionInfo\s*\(\s*(?:\.\.\.\s*)?"([^"]+)"\s*,\s*'
    r'"(\d+\.\d+\.\d+)"',
    re.DOTALL,
)
LAUNCHER_VERSION = re.compile(
    r'"name"\s*,\s*"labkit_launcher".*?'
    r'"version"\s*,\s*"(\d+\.\d+\.\d+)"',
    re.DOTALL,
)
LAUNCHER_METADATA = "+labkit/+app/+internal/+launcher/launcherVersion.m"
LEGACY_LAUNCHER_METADATA = "+labkit/+app/+internal/+launcher/dispatch.m"
LAUNCHER_METADATA_PATHS = (LAUNCHER_METADATA, LEGACY_LAUNCHER_METADATA)
CHANGE_COMPONENT = re.compile(
    r"^component:\s*([A-Za-z][A-Za-z0-9._-]*)"
    r"(?:\s*\|\s*((?:new|\d+\.\d+\.\d+))\s*->\s*(\d+\.\d+\.\d+))?\s*$",
    re.MULTILINE,
)
CHANGE_RECORD_PATH = re.compile(r"^docs/changes/\d{4}/CHG-[^/]+\.md$")


def command(*arguments: str, allow_missing: bool = False) -> str | None:
    result = subprocess.run(
        arguments,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if allow_missing else None,
        text=True,
    )
    if result.returncode == 0:
        return result.stdout
    if allow_missing:
        return None
    raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(arguments)}")


def git_text(revision: str, path: str) -> str | None:
    return command("git", "show", f"{revision}:{path}", allow_missing=True)


def changed_paths(base_sha: str, head_sha: str) -> list[str]:
    raw = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z",
                                   base_sha, head_sha, "--"])
    return [os.fsdecode(path) for path in raw.split(b"\0") if path]


def tree_paths(revision: str) -> set[str]:
    raw = subprocess.check_output(["git", "ls-tree", "-rz", "--name-only", revision])
    return {os.fsdecode(path) for path in raw.split(b"\0") if path}


def owning_manual(files: set[str], owner: str) -> str | None:
    if owner == LAUNCHER_METADATA:
        manual = "docs/use/apps/labkit-core/launcher/README.md"
    elif owner == "+labkit/+app/version.m":
        manual = "docs/develop/framework/README.md"
    elif owner.startswith("+labkit/"):
        area = PurePosixPath(owner).parts[1].removeprefix("+")
        manual = f"docs/develop/libraries/{area}/README.md"
    else:
        slug = PurePosixPath(owner).parts[2].replace("_", "-")
        matches = [path for path in files if path.startswith("docs/use/apps/")
                   and path.count("/") == 5 and path.endswith(f"/{slug}/README.md")]
        return matches[0] if len(matches) == 1 else None
    return manual if manual in files else None


def parse_version(path: str, source: str | None) -> tuple[str, str] | None:
    if source is None:
        return None
    source = matlab_contract_text(source)
    if path.startswith("apps/") and path.endswith("/definition.m"):
        version = APP_VERSION.search(source)
        component = APP_ENTRYPOINT.search(source)
        if version and component:
            return component.group(1), version.group(1)
    if path.startswith("+labkit/") and path.endswith("/version.m"):
        match = FACADE_VERSION.search(source)
        if match:
            return f"labkit.{match.group(1)}", match.group(2)
    if path in LAUNCHER_METADATA_PATHS:
        match = LAUNCHER_VERSION.search(source)
        if match:
            return "labkit_launcher", match.group(1)
    return None


def is_direct_step(before: str, after: str) -> bool:
    old = tuple(int(item) for item in VERSION.fullmatch(before).groups())
    new = tuple(int(item) for item in VERSION.fullmatch(after).groups())
    return new in {
        (old[0], old[1], old[2] + 1),
        (old[0], old[1] + 1, 0),
        (old[0] + 1, 0, 0),
    }


def metadata_path_for_source(path: str) -> str | None:
    item = PurePosixPath(path)
    if path == "labkit_launcher.m" or path.startswith(
        "+labkit/+app/+internal/+launcher/"
    ):
        return LAUNCHER_METADATA
    if path.startswith("apps/") and path.endswith(".m"):
        parts = item.parts
        if len(parts) >= 4:
            return (
                f"{parts[0]}/{parts[1]}/{parts[2]}/"
                f"+{parts[2]}/definition.m"
            )
    if path.startswith("+labkit/") and path.endswith(".m"):
        parts = item.parts
        if len(parts) >= 2:
            return f"+labkit/{parts[1]}/version.m"
    return None


def version_for_owner(
    path: str, read: Callable[[str], str | None]
) -> tuple[str, str] | None:
    if path != LAUNCHER_METADATA:
        return parse_version(path, read(path))
    for candidate in LAUNCHER_METADATA_PATHS:
        source = read(candidate)
        if source is not None:
            return parse_version(candidate, source)
    return None


def parse_change_components(
    source: str | None,
) -> list[tuple[str, str | None, str | None]]:
    if source is None:
        return []
    return [
        (
            component.strip(),
            before.strip() if before else None,
            after.strip() if after else None,
        )
        for component, before, after in CHANGE_COMPONENT.findall(source)
    ]


def is_change_record_path(path: str) -> bool:
    return CHANGE_RECORD_PATH.fullmatch(path) is not None


def matlab_contract_text(source: str | None) -> str:
    if source is None:
        return ""
    return "\n".join(
        line.rstrip()
        for line in source.splitlines()
        if line.strip() and not line.lstrip().startswith("%")
    )


def validate_branch(
    event_name: str,
    base_ref: str,
    head_ref: str,
    head_repository: str,
    repository: str,
) -> list[str]:
    if event_name != "pull_request" or base_ref != "main":
        return []
    errors = []
    if not head_ref or head_ref == base_ref:
        errors.append(
            "Pull requests to main must come from a distinct task branch."
        )
    if head_repository != repository:
        errors.append(
            "Pull requests to main must use a same-repository task branch."
        )
    return errors


def validate_versions(
    paths: list[str],
    read_base: Callable[[str], str | None],
    read_head: Callable[[str], str | None],
    head_files: set[str],
) -> list[str]:
    errors = []
    metadata = {owner for item in paths if (owner := metadata_path_for_source(item))}
    transitions: list[tuple[str, str, str]] = []
    for path in sorted(metadata):
        before = version_for_owner(path, read_base)
        after = version_for_owner(path, read_head)
        if after is None:
            # The contract package has no independent product version. A retired
            # component has no surviving MATLAB sources under its owner.
            if path in head_files:
                errors.append(f"{path}: invalid component version metadata.")
            elif path != "+labkit/+contract/version.m" and any(
                metadata_path_for_source(item) == path for item in head_files if item.endswith(".m")
            ):
                errors.append(f"{path}: missing version metadata for surviving source.")
            continue
        if before != after:
            manual = owning_manual(head_files, path)
            if not manual or manual not in paths:
                errors.append(f"{after[0]}: update the current owning manual "
                              f"({manual or 'missing or ambiguous'}).")
        if before is None:
            component_after, version_after = after
            transitions.append((component_after, "new", version_after))
            continue
        component_before, version_before = before
        component_after, version_after = after
        if component_before != component_after:
            errors.append(f"{path}: component identity changed unexpectedly.")
            continue
        if version_before == version_after:
            owned_sources = [
                item for item in paths if metadata_path_for_source(item) == path
            ]
            if any(
                matlab_contract_text(read_base(item))
                != matlab_contract_text(read_head(item))
                for item in owned_sources
            ):
                errors.append(
                    f"{component_after}: source changed without a version bump "
                    f"from {version_before}."
                )
            continue
        if not is_direct_step(version_before, version_after):
            errors.append(
                f"{component_after}: {version_before} -> {version_after} is not "
                "one direct patch, minor, or major step."
            )
        transitions.append((component_after, version_before, version_after))

    change_records = {}
    for path in paths:
        if not is_change_record_path(path):
            continue
        base_source = read_base(path)
        head_source = read_head(path)
        if base_source is not None and head_source is None:
            errors.append(f"{path}: accepted Change records cannot be deleted.")
            continue
        if head_source is None:
            continue
        base_components = parse_change_components(base_source)
        head_components = parse_change_components(head_source)
        if base_source is not None and base_components == head_components:
            continue
        change_records[path] = head_components
    for component, before, after in transitions:
        occurrences = [
            (path, recorded_before, recorded_after)
            for path, records in change_records.items()
            for recorded_component, recorded_before, recorded_after in records
            if recorded_component == component
        ]
        exact = [
            item for item in occurrences
            if item[1:] == (before, after)
        ]
        if not exact:
            errors.append(
                f"{component}: one change record must contain `{before} -> {after}` "
                "in this change."
            )
        elif len(exact) > 1:
            errors.append(
                f"{component}: change records contain `{before} -> {after}` more "
                "than once; keep one net transition."
            )
    return errors


def declaration_areas(paths: list[str]) -> set[str]:
    """Classify both sides of moves, independently of component bumps."""
    areas = set()
    for path in paths:
        if (PurePosixPath(path).name in {"AGENTS.md", "AGENTS.override.md"}
                or path.startswith((".agents/", ".github/ISSUE_TEMPLATE/"))
                or path in {".github/PULL_REQUEST_TEMPLATE.md", ".github/RELEASE_NOTES_TEMPLATE.md",
                            ".github/SUPPORT.md", "docs/develop/release.md",
                            "docs/develop/testing.md", "docs/develop/documentation.md"}):
            areas.add("governance")
        elif path.startswith(".github/"):
            areas.add("ci")
        elif (path.startswith(("tools/", "tests/+labkittest/", "tests/+testfixtures/",
                              "tests/specs/tools/", "+labkit/+contract/"))
              or path in {"buildfile.m", "launcher.py", "launch.sh", "launch.command",
                          "launch.cmd", "launch.ps1"}):
            areas.add("tools")
    return areas


def validate_declarations(paths: list[str], body: str,
                          read_head: Callable[[str], str | None]) -> list[str]:
    required = declaration_areas(paths)
    if not required:
        return []
    # Only changed, surviving records can justify new behavior. Verify the ID
    # against the head blob instead of trusting filenames or the checkout.
    records = set()
    for path in paths:
        if is_change_record_path(path):
            name = PurePosixPath(path).stem
            if (re.fullmatch(r"CHG-[0-9]{8}-[a-z0-9]+(?:-[a-z0-9]+)*", name)
                    and f"id: {name}" in (read_head(path) or "").splitlines()):
                records.add(name)

    errors = []
    covered = set()
    in_section = False
    fence = ""
    visible = re.sub(r"<!--.*?(?:-->|\Z)", "", body, flags=re.DOTALL)
    for line in visible.splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*\s*", line):
                fence = ""
            continue
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if marker:
            fence = marker[1]
        elif line.startswith("## "):
            in_section = line.strip() == "## Change coverage"
        elif in_section and line.startswith("- "):
            area, _, value = line[2:].partition(":")
            if area not in {"ci", "tools", "governance"}:
                errors.append("Use a tools, ci or governance bullet under ## Change coverage.")
                continue
            value = value.strip()
            if value.startswith("no-chg - "):
                reason = value.removeprefix("no-chg - ").strip()
                if len(re.findall(r"[^\W_]", reason)) < 8 or reason.lower().startswith(
                        ("todo", "tbd", "placeholder", "explain here", "give a specific reason")):
                    errors.append(f"{area}: explain why no Change is needed (at least 8 letters or digits).")
            elif value not in records:
                errors.append(f"{area}: cite one CHG ID added or updated in this PR, "
                              "or use no-chg - followed by a specific explanation.")
            covered.add(area)
    for area in sorted(required - covered):
        errors.append(f"Missing ## Change coverage bullet for {area}. "
                      f"Use '- {area}: CHG-ID' or '- {area}: no-chg - reason'.")
    return errors


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--base-ref", default="")
    parser.add_argument("--head-ref", default="")
    parser.add_argument("--head-repository", default="")
    parser.add_argument("--repository", default="")
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head-sha", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paths = changed_paths(args.base_sha, args.head_sha)
    errors = validate_branch(
        args.event_name,
        args.base_ref,
        args.head_ref,
        args.head_repository,
        args.repository,
    )
    errors.extend(
        validate_versions(
            paths,
            lambda path: git_text(args.base_sha, path),
            lambda path: git_text(args.head_sha, path),
            tree_paths(args.head_sha),
        )
    )
    if args.event_name == "pull_request":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        errors.extend(validate_declarations(
            paths, event["pull_request"].get("body") or "",
            lambda path: git_text(args.head_sha, path),
        ))
    if errors:
        for error in errors:
            print(f"::error::{error}")
        return 1
    print("Integration policy passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
