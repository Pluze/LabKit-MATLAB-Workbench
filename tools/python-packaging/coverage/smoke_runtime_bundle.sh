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
    while IFS= read -r app; do expected_apps+=("$app"); done <<< "$(release_app_list "$extracted/manifest.json" --with-runtime)"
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

# Use the bundled Python with only system paths available.
clean=(env -i PATH=/usr/bin:/bin HOME="$stage/empty home" QT_QPA_PLATFORM=offscreen UV_OFFLINE=1)
(
    cd "$stage"
    "${clean[@]}" sh -c '
        for command in uv matlab octave; do
            if command -v "$command" >/dev/null 2>&1; then exit 1; fi
        done
    '
    "${clean[@]}" sh "$bundle/launch.sh" --prepare
    test ! -e "$stage/empty home/.labkit"
    "${clean[@]}" sh "$bundle/launch.sh" --check
    listed=$("${clean[@]}" sh "$bundle/launch.sh" --list)
    verify_packaged_list "$listed" "${expected_apps[@]}"
)
entrypoint=$(python3 -c 'import json, pathlib, sys; print(json.loads(pathlib.Path(sys.argv[1]).read_text())["embeddedRuntime"]["entrypoint"])' \
    "$bundle/manifest.json")
runtime=("${clean[@]}" "$bundle/$entrypoint" -E -s -B)
(
    cd "$bundle/app"
    "${runtime[@]}" - "${expected_apps[0]}" <<'PYTHON'
import sys

from PySide6.QtWidgets import QApplication
sys.path.insert(0, "..")
from launcher import ROOT, decode_manifest, open_app

manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
app = QApplication([])
window = open_app(manifest["apps"][sys.argv[1]])
assert not window.isVisible()
window.close()
print(f"PASS hidden Launcher startup and close: {sys.argv[1]}")
PYTHON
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
test ! -e "$bundle/app/.venv"

if [ "$(uname -s)" = Darwin ]; then
    # Model an extractor quarantining the ad-hoc interpreter in this test copy.
    bundled_python="$bundle/$entrypoint"
    quarantine='0082;00000000;LabKitTest;'
    /usr/bin/xattr -w com.apple.quarantine "$quarantine" "$bundled_python"
    test -x "$bundle/launch.command"
    "${clean[@]}" UV_OFFLINE=0 LABKIT_GUI_TEST_MODE=hidden "$bundle/launch.command" "${expected_apps[0]}"
    test -f "$bundle/app/.venv/pyvenv.cfg"
    # A trusted archive can also use the system shell when its entry lacks the execute bit.
    /usr/bin/xattr -w com.apple.quarantine "$quarantine" "$bundle/launch.command"
    chmod a-x "$bundle/launch.command"
    (
        cd "$bundle"
        "${clean[@]}" LABKIT_GUI_TEST_MODE=hidden /bin/sh ./launch.command "${expected_apps[0]}"
    )
    test ! -x "$bundle/launch.command"
    test "$(/usr/bin/xattr -p com.apple.quarantine "$bundle/launch.command")" = "$quarantine"
    test "$(/usr/bin/xattr -p com.apple.quarantine "$bundled_python")" = "$quarantine"
fi
