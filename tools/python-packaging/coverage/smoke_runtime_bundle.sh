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
if [ -d "$stage/extracted/LabKit Python CHRONO-OVERLAY" ]; then
    suite=chrono
    expected_apps=(chrono_overlay)
    extracted="$stage/extracted/LabKit Python CHRONO-OVERLAY"
elif [ -d "$stage/extracted/LabKit Python DIC-POSTPROCESS" ]; then
    suite=dic
    expected_apps=(dic_postprocess)
    extracted="$stage/extracted/LabKit Python DIC-POSTPROCESS"
    fixtures=$(cd "${2:?Supply the DIC workflow reference directory}" && pwd)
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
    listed=$("${clean[@]}" sh "$bundle/launch.sh" --list)
    verify_packaged_list "$listed" "${expected_apps[@]}"
    "${clean[@]}" sh "$bundle/launch.sh" "${expected_apps[0]}" --verify-events "$stage/empty events.json"
)
(
    cd "$bundle"
    if [ "$suite" = dic ]; then
        "${clean[@]}" ./runtime/bin/python3.14 -E -s -B \
            -c 'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' \
            "$coverage/verify_dic_bundle.py" "$fixtures"
    else
        verify_packaged_workflows "$suite" "$stage" "${clean[@]}" ./runtime/bin/python3.14 -E -s -B
    fi
)
test ! -e "$bundle/.venv"
