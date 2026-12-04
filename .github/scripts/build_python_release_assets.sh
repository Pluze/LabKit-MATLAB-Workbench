#!/usr/bin/env bash
set -euo pipefail

tag=$1
destination=$2
profile=${3:-standard}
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

builder=(uv run --project "$tool" --locked)
source_groups=()
profile_args=()
suffix=""
if [ "$profile" = mat-objects ]; then
    mat_python=$("$launcher" -B - "$tool" <<'PYTHON'
import sys

sys.path.insert(0, sys.argv[1])
from bundle_runtime import MAT_OBJECTS_PYTHON

print(MAT_OBJECTS_PYTHON)
PYTHON
)
    profile_args=(--mat-objects)
    suffix="-mat-objects"
    if [ "$target" = linux-arm64 ]; then
        uv venv --python "$mat_python" "$UV_PROJECT_ENVIRONMENT"
        uv export --locked --project "$tool" --no-emit-project --group mat-objects >"$stage/build-requirements.txt"
        builder=("$UV_PROJECT_ENVIRONMENT/bin/python")
        uv pip install --python "${builder[0]}" --require-hashes \
            --build-constraint "$tool/mat-io-build-constraints.txt" -r "$stage/build-requirements.txt"
    else
        builder+=(--python "$mat_python" --no-build --group mat-objects)
        if [ "$target" = macos-arm64 ]; then source_groups=(--group video); fi
    fi
fi

build=("$tool/package_labkit_app.py" --verified "${profile_args[@]}"
       --release-version "$tag" --bundle-label "$release_slug" --output-dir "$stage")
pure="$stage/LabKit-Python-$release_slug$suffix.zip"
embedded="$stage/LabKit-Python-$release_slug$suffix-$target.zip"
if [ "$target" = macos-arm64 ]; then
    "${builder[@]}" "${source_groups[@]}" python "${build[@]}"
    bash "$tool/coverage/smoke_source_bundle.sh" "$pure"
fi
if [ "${builder[0]}" = uv ]; then builder+=(python); fi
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
