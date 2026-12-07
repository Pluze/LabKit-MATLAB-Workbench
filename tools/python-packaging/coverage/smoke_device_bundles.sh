#!/usr/bin/env bash
set -euo pipefail

coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=$(dirname "$coverage")
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit device smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT
unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
export PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen
mat_python=$(PYTHONPATH="$tool" python3 -B -c 'from bundle_runtime import MAT_OBJECTS_PYTHON; print(MAT_OBJECTS_PYTHON)')
builder=(uv run --project "$tool" --locked --python "$mat_python" --no-build
         --group mat-objects --group serial --group nidmm python "$tool/package_labkit_app.py"
         --app labkit_Mark10Monitor_app --app labkit_NIDMMRecorder_app
         --mat-objects --bundle-label DEVICES)

mkdir "$stage/empty home"
for profile in source embedded; do
    echo "Verifying $profile device bundle"
    command=("${builder[@]}")
    if [ "$profile" = embedded ]; then
        command+=(--with-runtime)
    fi
    output="$stage/$profile"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" "${command[@]}" --output-dir "$output"
    archive=("$output"/*.zip)
    test "${#archive[@]}" -eq 1
    unzip -q "${archive[0]}" -d "$output"
    bundle="$output/LabKit Python DEVICES"
    launch=(sh "$bundle/launch.sh")
    runtime=("$bundle/app/.venv/bin/python")
    if [ "$profile" = embedded ]; then
        entrypoint=$(python3 -B -c 'import json, sys; print(json.load(open(sys.argv[1]))["embeddedRuntime"]["entrypoint"])' \
            "$bundle/manifest.json")
        clean=(env -i PATH=/usr/bin:/bin HOME="$stage/empty home" QT_QPA_PLATFORM=offscreen UV_OFFLINE=1)
        "${clean[@]}" sh -c '
            for tool in uv matlab octave; do
                if command -v "$tool" >/dev/null 2>&1; then exit 1; fi
            done
        '
        launch=("${clean[@]}" "${launch[@]}")
        runtime=("${clean[@]}" "$bundle/$entrypoint")
    fi
    (
        cd "$stage"
        "${launch[@]}" --check
        if [ "$profile" = source ]; then "${launch[@]}" --prepare; fi
        listed=$("${launch[@]}" --list | awk '{print $1}')
        test "$listed" = "$(printf '%s\n' mark10_monitor ni_dmm_recorder)"
        for check in mark10_serial_bundle nidmm_bundle; do
            echo "Running $check ($profile)"
            "${runtime[@]}" -u -s -B -c '
import faulthandler, os, runpy, sys

script, bundle = sys.argv[1:]
sys.path[:0] = [os.path.join(bundle, "app"), os.path.join(bundle, "app", "labkit")]
sys.argv = [script, bundle]
faulthandler.dump_traceback_later(30, repeat=True)
try:
    runpy.run_path(script, run_name="__main__")
finally:
    faulthandler.cancel_dump_traceback_later()
' "$coverage/verify_$check.py" "$bundle"
        done
    )
    if [ "$profile" = embedded ]; then
        test ! -e "$bundle/app/.venv"
    fi
done
