"""Use the packager's actual link closure to select Python App evidence."""
import argparse
from pathlib import Path
import subprocess
import sys

TOOL = Path(__file__).resolve().parents[2] / "tools/python-packaging"
sys.path.insert(0, str(TOOL))

from ast_probe import ParsedSources
from package_labkit_app import app_sources, compile_selection, public_app_candidates, root


def affected_apps(paths):
    """Return public App roots with source, linked SDK code or adapter impact."""
    candidates = public_app_candidates()
    app_paths = {path for path in paths if path.startswith("apps/")}
    sdk_paths = {path for path in paths if path.startswith("+labkit/")}
    shared_contract = any(
        path.startswith(("+labkit/+contract/", "+labkit/+app/+internal/+contract/")) or
        path.startswith("+labkit/+app/") and not path.startswith("+labkit/+app/+internal/")
        for path in sdk_paths)
    parsed_sources = ParsedSources()
    for command in sorted(candidates):
        source, = app_sources([command], candidates)
        prefix = source.relative_to(root).as_posix() + "/"
        if not sdk_paths and not any(path.startswith(prefix) for path in app_paths):
            continue
        manifest, _, _, _ = compile_selection(
            [source], mat_objects=True, parsed_sources=parsed_sources)
        details, = manifest["apps"].values()
        linked = {prefix + path for path in details["sourceSha256"]}
        linked.update(details.get("sdkSourceSha256", ()))
        # Adapter implementations may replace a native facade entry without
        # linking that M-file. A declared facade's version is in the closure.
        facade_roots = tuple(path.removesuffix("version.m") for path in linked
                             if path.startswith("+labkit/") and not path.startswith("+labkit/+app/")
                             and path.endswith("/version.m"))
        # Assets and entrypoints can affect packaging outside the linked
        # function set. Other App M-files require a positive link match.
        app_inputs = any(path.startswith(prefix) and
                         (not path.endswith(".m") or path == f"{prefix}{command}.m")
                         for path in app_paths)
        if (shared_contract or linked.intersection(paths) or app_inputs or
                any(path.startswith(facade_roots) for path in sdk_paths)):
            selected = prefix.removesuffix("/")
            if any(character.isspace() for character in selected):
                raise ValueError("Public App source folder cannot be serialized in the CI selection")
            yield selected
        parsed_sources.retain_under(root / "+labkit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths_file", type=Path)
    args = parser.parse_args()
    paths = set(args.paths_file.read_text(encoding="utf-8").splitlines())
    try:
        apps = list(affected_apps(paths))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Python dependency discovery failed; require the full matrix: {error}", file=sys.stderr)
        return 2
    print(" ".join(apps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
