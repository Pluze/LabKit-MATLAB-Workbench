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

case "$(uname -s)/$(uname -m)" in
    Darwin/arm64) target=macos-arm64; label=macOS-arm64 ;;
    Linux/aarch64) target=linux-arm64; label=Linux-arm64 ;;
    *) echo "No verified Python release runtime for this platform" >&2; exit 2 ;;
esac

pure="$stage/LabKit-Python-$release_slug-experiment.zip"
embedded="$stage/LabKit-Python-$release_slug-experiment-$target.zip"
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
