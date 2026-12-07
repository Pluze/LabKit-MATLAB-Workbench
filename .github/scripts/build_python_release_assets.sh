#!/usr/bin/env bash
set -euo pipefail

tag=$1
destination=$2
profile=${3:-standard}
portable_only=${4:-false}
case "$profile" in
    standard|mat-objects) ;;
    *) echo "Expected standard or mat-objects as the Python release profile" >&2; exit 2 ;;
esac
if [[ ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Expected a vX.Y.Z asset version" >&2
    exit 2
fi
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
verify_source() {
    local status
    status=$(git -C "$root" status --porcelain --untracked-files=all)
    if [ -n "$status" ]; then
        echo "Python release builds require a clean source checkout." >&2
        exit 2
    fi
    if [ "$(git -C "$root" rev-parse HEAD)" != "$source_commit" ]; then
        echo "The Python release source commit changed during the build." >&2
        exit 2
    fi
}

source_commit=$(git -C "$root" rev-parse HEAD)
verify_source
tool="$root/tools/python-packaging"
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit release assets.XXXXXX")
trap 'rm -rf "$stage"' EXIT
source "$tool/coverage/packaged_workflows.sh"
case "$(uname -s)" in
    MINGW*|MSYS*)
        launcher=python
        export UV_PROJECT_ENVIRONMENT="$(cygpath -w "$stage/build-env")"
        ;;
    *)
        launcher=python3
        export UV_PROJECT_ENVIRONMENT="$stage/build-env"
        ;;
esac
platform=$("$launcher" -B - "$tool" <<'PYTHON'
import sys

sys.path.insert(0, sys.argv[1])
from bundle_runtime import RELEASE_ARCHIVE_LABELS, runtime_target

try:
    target, _ = runtime_target()
    label = RELEASE_ARCHIVE_LABELS[target]
except (ValueError, KeyError):
    sys.exit("No verified Python release runtime for this platform")
print(target, label)
PYTHON
)
read -r target label <<< "$platform"

builder=(uv run --project "$tool" --locked python)
build=("$tool/package_labkit_app.py" --verified
       --release-version "$tag" --bundle-label "$release_slug" --output-dir "$stage")
suffix=""
if [ "$profile" = mat-objects ]; then
    build+=(--mat-objects)
    suffix="-mat-objects"
fi

pure="$stage/LabKit-Python-$release_slug$suffix.zip"
embedded="$stage/LabKit-Python-$release_slug$suffix-$target.zip"
if [ "$target" = macos-arm64 ]; then
    "${builder[@]}" "${build[@]}"
    bash "$tool/coverage/smoke_source_bundle.sh" "$pure"
fi
if [ "$portable_only" = true ]; then
    verify_source
    mkdir -p "$destination"
    mv "$pure" "$destination/LabKit-Python-$tag.zip"
    exit
fi
"${builder[@]}" "${build[@]}" --with-runtime
if [ "$target" = windows-x64 ]; then
    pwsh -NoProfile -File "$(cygpath -w "$tool/coverage/smoke_runtime_bundle.ps1")" "$(cygpath -w "$embedded")"
else
    bash "$tool/coverage/smoke_runtime_bundle.sh" "$embedded"
fi
verify_source
mkdir -p "$destination"
if [ "$target" = macos-arm64 ]; then
    mv "$pure" "$destination/LabKit-Python-$tag.zip"
fi
mv "$embedded" "$destination/LabKit-Python-$tag-$label.zip"
