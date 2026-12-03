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
    for check in app_selection drawnow mat_save renderer_factory rectangle startup value_equality plot_markers biosignal_link eis_groups table_json table_selection table_edit rhs_index image_records; do
        QT_QPA_PLATFORM=offscreen PYTHONPATH="$tool" UV_PROJECT_ENVIRONMENT="$stage/build-env" \
            uv run --project "$tool" --locked python "$coverage/verify_$check.py"
    done
    PYTHONPATH="$tool" UV_PROJECT_ENVIRONMENT="$stage/build-env" \
        uv run --project "$tool" --locked python "$coverage/verify_mat_read.py" "$stage/mat-read"
    echo "Verifying EMG numeric CSV, MAT and synthetic ACQ workflows"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" uv run --project "$tool" --locked python "$tool/package_probe.py" \
        --app-root "$root/apps/wearable/emg_review" --output-dir "$stage/build"
    python3 -m zipfile -e "$stage/build/LabKit-Python-EMG-REVIEW-experiment.zip" "$stage"
    emg="$stage/LabKit Python EMG-REVIEW"
    verify_packaged_list "$(cd "$stage" && sh "$emg/launch.sh" --list)" emg_review
    (cd "$emg" && QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 uv run --locked --group mat python \
        -c 'import os,runpy,sys; sys.path.append(os.path.dirname(sys.argv[1])); runpy.run_path(sys.argv[1], run_name="__main__")' "$coverage/verify_emg_bundle.py")
    echo "Verifying EIS DTA import, grouping and export workflows"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" uv run --project "$tool" --locked python "$tool/package_probe.py" \
        --app-root "$root/apps/electrochem/eis" --output-dir "$stage/build"
    python3 -m zipfile -e "$stage/build/LabKit-Python-EIS-experiment.zip" "$stage"
    eis="$stage/LabKit Python EIS"
    verify_packaged_list "$(cd "$stage" && sh "$eis/launch.sh" --list)" eis
    (cd "$eis" && QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 uv run --locked python \
        -c 'import runpy,sys; runpy.run_path(sys.argv[1], run_name="__main__")' "$coverage/verify_eis_bundle.py")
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
