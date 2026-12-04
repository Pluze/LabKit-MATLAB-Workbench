"""Select the Apps eligible for the repository's Python release profiles."""

import argparse
from pathlib import Path

CATALOG = Path(__file__).resolve().parent / "coverage" / "workflow_apps.tsv"
RELEASE_SUITES = {"combined", "standalone"}
OPTIONAL_SUITES = {"mat-objects", "video-source", "candidate"}


def release_app_paths(*, mat_objects=False, with_runtime=False):
    release_suites = RELEASE_SUITES | ({"mat-objects"} if mat_objects else set())
    if mat_objects and not with_runtime:
        release_suites.add("video-source")
    known_suites = RELEASE_SUITES | OPTIONAL_SUITES
    paths = []
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        suite, path, _ = line.split("\t")
        if suite not in known_suites:
            raise ValueError(f"Invalid Python workflow suite: {suite}")
        if suite in release_suites:
            paths.append(path)
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mat-objects", action="store_true")
    parser.add_argument("--with-runtime", action="store_true")
    args = parser.parse_args()
    print("\n".join(sorted(path.rsplit("/", 1)[-1]
                           for path in release_app_paths(mat_objects=args.mat_objects, with_runtime=args.with_runtime))))
