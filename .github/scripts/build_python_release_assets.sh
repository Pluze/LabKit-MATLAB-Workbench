#!/usr/bin/env bash
set -euo pipefail

tag=$1
destination=$2
if [[ ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Expected a vX.Y.Z asset version" >&2
    exit 2
fi
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
tool="$root/tools/python-packaging"
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit release assets.XXXXXX")
trap 'rm -rf "$stage"' EXIT
source="$root/apps/electrochem/chrono_overlay"
build=(uv run --project "$tool" --locked python "$tool/package_probe.py"
       --app-root "$source" --output-dir "$stage")

"${build[@]}"
"${build[@]}" --with-runtime
pure="$stage/LabKit-Python-CHRONO-OVERLAY-experiment.zip"
embedded="$stage/LabKit-Python-CHRONO-OVERLAY-experiment-macos-arm64.zip"
bash "$tool/coverage/smoke_source_bundle.sh" "$pure"
bash "$tool/coverage/smoke_runtime_bundle.sh" "$embedded"
mkdir -p "$destination"
mv "$pure" "$destination/LabKit-Python-$tag.zip"
mv "$embedded" "$destination/LabKit-Python-$tag-macOS-arm64.zip"
