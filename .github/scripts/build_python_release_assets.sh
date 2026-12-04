#!/usr/bin/env bash
set -euo pipefail

tag=$1
destination=$2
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
export UV_PROJECT_ENVIRONMENT="$stage/build-env"
build=(uv run --project "$tool" --locked python "$tool/package_probe.py"
       --verified --release-version "$tag" --bundle-label "$release_slug" --output-dir "$stage")

platform=$(python3 -B - "$tool" <<'PYTHON'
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

pure="$stage/LabKit-Python-$release_slug.zip"
embedded="$stage/LabKit-Python-$release_slug-$target.zip"
if [ "$target" = macos-arm64 ]; then
    "${build[@]}"
    bash "$tool/coverage/smoke_source_bundle.sh" "$pure"
fi
"${build[@]}" --with-runtime
bash "$tool/coverage/smoke_runtime_bundle.sh" "$embedded"
verify_source
mkdir -p "$destination"
if [ "$target" = macos-arm64 ]; then
    mv "$pure" "$destination/LabKit-Python-$tag.zip"
fi
mv "$embedded" "$destination/LabKit-Python-$tag-$label.zip"
