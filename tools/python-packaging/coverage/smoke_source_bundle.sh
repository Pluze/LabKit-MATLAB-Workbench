#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/packaged_workflows.sh"
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit source smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
if [ "$#" -eq 0 ]; then
    echo "Building five verified Apps from source"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" uv run --project "$tool" --locked python "$tool/package_probe.py" \
        "${workflow_roots[@]}" --output-dir "$stage/build"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" uv run --project "$tool" --locked python "$coverage/verify_app_selection.py"
    QT_QPA_PLATFORM=offscreen PYTHONPATH="$tool" UV_PROJECT_ENVIRONMENT="$stage/build-env" \
        uv run --project "$tool" --locked python "$coverage/verify_drawnow.py"
    PYTHONPATH="$tool" UV_PROJECT_ENVIRONMENT="$stage/build-env" \
        uv run --project "$tool" --locked python "$coverage/verify_mat_save.py"
    archive="$stage/build/LabKit-Python-$workflow_slug-experiment.zip"
else
    archive=$1
fi
python3 -m zipfile -e "$archive" "$stage"
suite=all
bundle="$stage/LabKit Python $workflow_slug"
if [ "$#" -gt 0 ] && [ -d "$stage/LabKit Python CHRONO-OVERLAY" ]; then
    suite=chrono
    bundle="$stage/LabKit Python CHRONO-OVERLAY"
fi
listed=$(cd "$stage" && sh "$bundle/launch.sh" --list)
if [ "$suite" = all ]; then
    verify_packaged_list "$listed" "${workflow_apps[@]}"
else
    verify_packaged_list "$listed" chrono_overlay
fi
cd "$bundle"
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
if [ "$suite" = all ]; then
    verify_packaged_workflows "$suite" "$stage" uv run --locked --group mat python
else
    verify_packaged_workflows "$suite" "$stage" uv run --locked python
fi
