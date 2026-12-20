#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/packaged_workflows.sh"
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit source smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT UV_NO_SYNC
export PYTHONDONTWRITEBYTECODE=1
affected=()
read -ra affected <<< "${AFFECTED_APPS:-}"
affected_catalog_apps() {
    local app path
    for app in "$@"; do
        path=$(awk -v app="$app" '$2 ~ ("/" app "$") {print "apps/" $2}' "$workflow_catalog")
        if [[ " ${affected[*]} " == *" $path "* ]]; then
            printf '%s\n' "$app"
        fi
    done
}

if [ "$#" -eq 0 ]; then
    if [ "${#affected[@]}" -eq 0 ] ||
        [ -n "$(affected_catalog_apps "${workflow_apps[@]}")" ]; then
        echo "Building verified Apps from a LabKit source archive"
        exported="$stage/LabKit source"
        source_commit=$(git -C "$root" rev-parse HEAD)
        mkdir "$exported"
        git -C "$root" archive "$source_commit" | tar -x -C "$exported"
        exported_tool="$exported/tools/python-packaging"
        exported_roots=()
        for arg in "${workflow_roots[@]}"; do
            case "$arg" in
                "$root"/*) exported_roots+=("$exported/${arg#"$root"/}") ;;
                *) exported_roots+=("$arg") ;;
            esac
        done
        UV_PROJECT_ENVIRONMENT="$stage/build-env" uv sync --project "$exported_tool" --locked
        PATH="$stage/no-tools" "$stage/build-env/bin/python" "$exported_tool/package_labkit_app.py" \
            "${exported_roots[@]}" --bundle-label "$workflow_slug" --output-dir "$stage/build"
        if [ "${#affected[@]}" -eq 0 ]; then
            PATH="$stage/no-tools" QT_QPA_PLATFORM=offscreen "$stage/build-env/bin/python" \
                "$exported_tool/coverage/verify_independent_app.py"
        fi
        if [ -z "$(git -C "$root" status --porcelain --untracked-files=normal)" ]; then
            echo "Comparing the archive build with the same Apps built from the checkout"
            "$stage/build-env/bin/python" "$tool/package_labkit_app.py" \
                "${workflow_roots[@]}" --bundle-label "$workflow_slug" --output-dir "$stage/checkout"
            cmp "$stage/build/LabKit-Python-$workflow_slug.zip" "$stage/checkout/LabKit-Python-$workflow_slug.zip"
        fi
    fi
    if [ "${#affected[@]}" -eq 0 ]; then
        for check in app_selection matrix_pages reductions condition_truth datetime_arithmetic exception_log regex drawnow mat_save renderer_factory snapshot_include rectangle point_slots startup background_runtime value_equality plot_markers graphics_guides graphics_patches dta_column biosignal_link ecg_peaks ecg_preparation ecgnext eis_groups table_json table_selection table_edit rhs_index image_records image_renderer png_export dic_registration video_marker_values thermal_region binary_file cell_index focus_presentation ttest_categories readcell ttest_statistics ttest_plot loading_analysis mark10_protocol mark10_recording mark10_replay; do
            QT_QPA_PLATFORM=offscreen PYTHONPATH="$tool" \
                "$stage/build-env/bin/python" "$coverage/verify_$check.py"
        done
        PYTHONPATH="$tool" "$stage/build-env/bin/python" "$coverage/verify_mat_read.py" "$stage/mat-read"
    fi
    embedded_objects=0
    smoke_apps=("${standalone_workflow_apps[@]}" "${candidate_workflow_apps[@]}")
    if [ "${LABKIT_TEST_MAT_OBJECTS:-0}" = 1 ]; then
        smoke_apps+=("${object_workflow_apps[@]}" "${video_workflow_apps[@]}")
    fi
    if [ "${#affected[@]}" -gt 0 ]; then
        selected=$(affected_catalog_apps "${smoke_apps[@]}")
        smoke_apps=()
        if [ -n "$selected" ]; then
            while IFS= read -r app; do smoke_apps+=("$app"); done <<< "$selected"
        fi
    fi
    if [ "${#smoke_apps[@]}" -gt 0 ] && [ ! -d "$stage/build-env" ]; then
        UV_PROJECT_ENVIRONMENT="$stage/build-env" uv sync --project "$tool" --locked
    fi
    if [ "${LABKIT_TEST_MAT_OBJECTS:-0}" = 1 ] && { [ "${#affected[@]}" -eq 0 ] ||
        [ -n "$(affected_catalog_apps roi_analyzer "${object_workflow_apps[@]}" "${video_workflow_apps[@]}")" ]; }; then
        mat_python=$(PYTHONPATH="$tool" "$stage/build-env/bin/python" \
            -c 'from bundle_runtime import MAT_OBJECTS_PYTHON; print(MAT_OBJECTS_PYTHON)')
        mat_env="$stage/mat-objects-build-env"
        public_groups=(--group mat-objects --group nidmm --group serial --group video)
        if [ "$(uname -s)/$(uname -m)" = Linux/aarch64 ]; then
            embedded_objects=1
            echo "Preparing the locked Linux MAT object builder"
            uv venv --python "$mat_python" "$mat_env"
            uv export --project "$tool" --locked --no-emit-project "${public_groups[@]}" >"$stage/mat-requirements.txt"
            uv pip install --directory "$tool/target" --python "$mat_env/bin/python" --require-hashes \
                -r "$stage/mat-requirements.txt"
        else
            UV_PROJECT_ENVIRONMENT="$mat_env" uv sync --project "$tool" \
                --locked --python "$mat_python" --no-build "${public_groups[@]}"
        fi
        if [ "${#affected[@]}" -eq 0 ]; then
            PYTHONPATH="$tool" "$stage/build-env/bin/python" "$coverage/verify_public_bundle.py"
            for check in ecg_timetable mat_object_strings; do
                PYTHONPATH="$tool" "$mat_env/bin/python" "$coverage/verify_$check.py"
            done
        fi
    fi
    # The stock macOS Bash treats an empty array as unset under nounset.
    for app in ${smoke_apps[@]+"${smoke_apps[@]}"}; do
        echo "Verifying $app from its standalone source archive"
        slug=$(standalone_slug "$app")
        builder=(uv run --project "$tool" --locked)
        runtime=(uv run --locked)
        app_path=$(workflow_app_path "$app")
        app_suite=$(awk -v path="$app_path" '$2 == path { print $1 }' "$workflow_catalog")
        package_options=(--app-root "$root/apps/$app_path" --output-dir "$stage/build")
        suffix=""
        build_env="$stage/build-env"
        if [ "${LABKIT_TEST_MAT_OBJECTS:-0}" = 1 ] &&
                { [ "$app" = roi_analyzer ] || [ "$app_suite" = mat-objects ] || [ "$app_suite" = video-source ]; }; then
            builder+=(--python "$mat_python" --no-build --group mat-objects)
            runtime+=(--python "$mat_python" --no-build)
            package_options+=(--mat-objects)
            suffix="-mat-objects"
            build_env="$stage/mat-objects-build-env"
            if [ "$app_suite" = video-source ]; then
                builder+=(--group video)
            elif [ "$embedded_objects" = 1 ]; then
                "$mat_env/bin/python" "$tool/package_labkit_app.py" "${package_options[@]}" --with-runtime
                bash "$coverage/smoke_runtime_bundle.sh" \
                    "$stage/build/LabKit-Python-$slug$suffix-linux-arm64.zip"
                continue
            fi
        fi
        if [ "$embedded_objects" = 1 ] && [ "$app_suite" = video-source ]; then
            "$mat_env/bin/python" "$tool/package_labkit_app.py" "${package_options[@]}"
        else
            UV_PROJECT_ENVIRONMENT="$build_env" "${builder[@]}" python "$tool/package_labkit_app.py" \
                "${package_options[@]}"
        fi
        python3 -m zipfile -e "$stage/build/LabKit-Python-$slug$suffix.zip" "$stage"
        standalone="$stage/LabKit Python $slug"
        groups=$(bundle_dependency_groups "$standalone/manifest.json")
        verify_packaged_list "$(cd "$stage" && sh "$standalone/launch.sh" --list)" "$app"
        if [ "$embedded_objects" = 1 ] && [ "$app_suite" = video-source ]; then
            sh "$standalone/launch.sh" --prepare
            (cd "$standalone/app" && export QT_QPA_PLATFORM=offscreen
             verify_standalone_workflow "$app" .venv/bin/python)
        else
            while IFS= read -r group; do
                if [ -n "$group" ]; then runtime+=(--group "$group"); fi
            done <<< "$groups"
            (cd "$standalone/app" && export QT_QPA_PLATFORM=offscreen
             verify_standalone_workflow "$app" "${runtime[@]}" python)
        fi
    done
    archive="$stage/build/LabKit-Python-$workflow_slug.zip"
    if [ "${#affected[@]}" -gt 0 ] && [ ! -f "$archive" ]; then
        exit 0
    fi
else
    archive=$1
fi
python3 -m zipfile -e "$archive" "$stage"
suite=all
bundle="$stage/LabKit Python $workflow_slug"
if [ -d "$stage/LabKit Python $release_slug" ]; then
    suite=release
    bundle="$stage/LabKit Python $release_slug"
elif [ "$#" -gt 0 ] && [ -d "$stage/LabKit Python CHRONO-OVERLAY" ]; then
    suite=chrono
    bundle="$stage/LabKit Python CHRONO-OVERLAY"
fi
printf '%s\n' 'open("ambient-imported", "w").close()' >"$stage/sitecustomize.py"
if [ "$#" -eq 0 ] && [ "${#affected[@]}" -eq 0 ]; then
    # Exercise the shipped bootstrap without seeing the CI-installed Python or uv.
    mkdir -p "$stage/shell-path" "$stage/launcher-home"
    checksum_tool=shasum
    if command -v sha256sum >/dev/null 2>&1; then
        checksum_tool=sha256sum
    fi
    for utility in dirname uname mkdir mktemp curl "$checksum_tool" tar gzip mv rm cat; do
        utility_path=$(command -v "$utility")
        ln -s "$utility_path" "$stage/shell-path/$utility"
    done
    export LABKIT_LAUNCHER_HOME="$stage/launcher-home"
    PATH="$stage/shell-path" /bin/sh "$bundle/launch.sh" --check
    test -x "$LABKIT_LAUNCHER_HOME/bin/uv"
else
    (cd "$stage" && UV_PROJECT_ENVIRONMENT="$stage/foreign-env" PYTHONPATH="$stage" sh "$bundle/launch.sh" --check)
fi
test ! -e "$bundle/app/.venv"
test ! -e "$stage/foreign-env"
test ! -e "$bundle/ambient-imported"
listed=$(cd "$stage" && sh "$bundle/launch.sh" --list)
first_app=$(printf '%s\n' "$listed" | awk 'NR == 1 { print $1 }')
(cd "$stage" && LABKIT_GUI_TEST_MODE=hidden QT_QPA_PLATFORM=offscreen \
    CONDA_PREFIX="$stage/fake-conda" UV_NO_SYNC=1 UV_PYTHON=wrong \
    UV_PROJECT_ENVIRONMENT="$stage/foreign-env" PYTHONPATH="$stage" sh "$bundle/launch.sh" "$first_app")
test -f "$bundle/app/.venv/pyvenv.cfg"
if [ "$(uname -s)" = Darwin ]; then
    echo "Verifying macOS startup with a Finder-hidden Qt plug-in"
    plugin=$(find "$bundle/app/.venv/lib" -name libqoffscreen.dylib -print -quit)
    test -f "$plugin"
    cp -p "$plugin" "$stage/hidden-qt-cache"
    chflags hidden "$stage/hidden-qt-cache"
    ln -f "$stage/hidden-qt-cache" "$plugin"
    LABKIT_GUI_TEST_MODE=hidden QT_QPA_PLATFORM=offscreen sh "$bundle/launch.sh" "$first_app"
    python3 - "$plugin" "$stage/hidden-qt-cache" <<'PYTHON'
from pathlib import Path
import stat
import sys

installed, cache = map(Path, sys.argv[1:])
assert not installed.stat().st_flags & stat.UF_HIDDEN
assert cache.stat().st_flags & stat.UF_HIDDEN
assert installed.read_bytes() == cache.read_bytes()
PYTHON
fi
test ! -e "$stage/foreign-env"
test ! -e "$bundle/ambient-imported"
if [ "$suite" = release ]; then
    expected_apps=()
    while IFS= read -r app; do expected_apps+=("$app"); done <<< "$(release_app_list "$bundle/manifest.json")"
    verify_packaged_list "$listed" "${expected_apps[@]}"
elif [ "$suite" = all ]; then
    if [ "$#" -eq 0 ]; then
        python3 - "$bundle/manifest.json" "$source_commit" <<'PYTHON'
import json
from pathlib import Path
import sys

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if manifest["sourceCommit"] != sys.argv[2]:
    raise SystemExit("Bundle sourceCommit does not match the exported LabKit revision")
PYTHON
    fi
    verify_packaged_list "$listed" "${workflow_apps[@]}"
else
    verify_packaged_list "$listed" chrono_overlay
fi
cd "$bundle/app"
export QT_QPA_PLATFORM=offscreen
runtime=(uv run --locked)
groups=$(bundle_dependency_groups ../manifest.json)
while IFS= read -r group; do
    if [ -n "$group" ]; then runtime+=(--group "$group"); fi
done <<< "$groups"
if [ "$suite" = release ]; then
    verify_release_workflows "$stage" "${runtime[@]}" python
else
    verify_packaged_workflows "$suite" "$stage" "${runtime[@]}" python
fi
