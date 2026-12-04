#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/packaged_workflows.sh"
archive=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit runtime smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

case "$(uname -s)" in
    Darwin) ditto -x -k "$archive" "$stage/extracted" ;;
    Linux) unzip -q "$archive" -d "$stage/extracted" ;;
    *) echo "Runtime smoke requires macOS or Linux" >&2; exit 2 ;;
esac
mkdir "$stage/moved" "$stage/empty home"
suite=all
expected_apps=("${workflow_apps[@]}")
extracted="$stage/extracted/LabKit Python $workflow_slug"
if [ -d "$stage/extracted/LabKit Python $release_slug" ]; then
    suite=release
    extracted="$stage/extracted/LabKit Python $release_slug"
    expected_apps=()
    while IFS= read -r app; do expected_apps+=("$app"); done <<< "$(release_app_list "$extracted/manifest.json")"
elif [ -d "$stage/extracted/LabKit Python CHRONO-OVERLAY" ]; then
    suite=chrono
    expected_apps=(chrono_overlay)
    extracted="$stage/extracted/LabKit Python CHRONO-OVERLAY"
elif [ -d "$stage/extracted/LabKit Python DIC-POSTPROCESS" ]; then
    suite=dic
    expected_apps=(dic_postprocess)
    extracted="$stage/extracted/LabKit Python DIC-POSTPROCESS"
    fixtures=$(cd "${2:-$coverage/references/dic}" && pwd)
else
    for app in "${standalone_workflow_apps[@]}" "${object_workflow_apps[@]}"; do
        candidate="$stage/extracted/LabKit Python $(standalone_slug "$app")"
        if [ -d "$candidate" ]; then
            suite=standalone
            expected_apps=("$app")
            extracted="$candidate"
            break
        fi
    done
fi
bundle="$stage/moved/Relocated LabKit"
mv "$extracted" "$bundle"
printf '[]\n' > "$stage/empty events.json"

# Use the bundled Python with only system paths available.
clean=(env -i PATH=/usr/bin:/bin HOME="$stage/empty home" QT_QPA_PLATFORM=offscreen UV_OFFLINE=1)
(
    cd "$stage"
    "${clean[@]}" sh -c '
        for command in uv matlab octave; do
            if command -v "$command" >/dev/null 2>&1; then exit 1; fi
        done
    '
    "${clean[@]}" sh "$bundle/launch.sh" --check
    listed=$("${clean[@]}" sh "$bundle/launch.sh" --list)
    verify_packaged_list "$listed" "${expected_apps[@]}"
    "${clean[@]}" sh "$bundle/launch.sh" "${expected_apps[0]}" --verify-events "$stage/empty events.json"
)
entrypoint=$(python3 -c 'import json, pathlib, sys; print(json.loads(pathlib.Path(sys.argv[1]).read_text())["embeddedRuntime"]["entrypoint"])' \
    "$bundle/manifest.json")
runtime=("${clean[@]}" "./$entrypoint" -E -s -B)
(
    cd "$bundle"
    if [ "$suite" = dic ]; then
        verify_dic_workflow "$fixtures" "${runtime[@]}"
    elif [ "$suite" = standalone ]; then
        verify_standalone_workflow "${expected_apps[0]}" "${runtime[@]}"
    elif [ "$suite" = release ]; then
        verify_release_workflows "$stage" "${runtime[@]}"
    else
        verify_packaged_workflows "$suite" "$stage" "${runtime[@]}"
    fi
)
test ! -e "$bundle/.venv"
