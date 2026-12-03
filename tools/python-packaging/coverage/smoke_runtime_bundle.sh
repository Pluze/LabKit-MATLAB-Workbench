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
extracted="$stage/extracted/LabKit Python $workflow_slug"
if [ -d "$stage/extracted/LabKit Python CHRONO-OVERLAY" ]; then
    suite=chrono
    extracted="$stage/extracted/LabKit Python CHRONO-OVERLAY"
fi
bundle="$stage/moved/Relocated LabKit"
mv "$extracted" "$bundle"
printf '[]\n' > "$stage/empty events.json"

# The system PATH excludes externally installed uv and Python.
clean=(env -i PATH=/usr/bin:/bin HOME="$stage/empty home" QT_QPA_PLATFORM=offscreen UV_OFFLINE=1)
(
    cd "$stage"
    "${clean[@]}" sh -c '! command -v uv >/dev/null 2>&1'
    listed=$("${clean[@]}" sh "$bundle/launch.sh" --list)
    if [ "$suite" = all ]; then
        verify_packaged_list "$listed" "${workflow_apps[@]}"
    else
        verify_packaged_list "$listed" chrono_overlay
    fi
    "${clean[@]}" sh "$bundle/launch.sh" chrono_overlay --verify-events "$stage/empty events.json"
)
(
    cd "$bundle"
    verify_packaged_workflows "$suite" "$stage" "${clean[@]}" ./runtime/bin/python3.14 -E -s -B
)
test ! -e "$bundle/.venv"
