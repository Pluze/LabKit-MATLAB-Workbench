#!/usr/bin/env bash
set -euo pipefail

coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
archive=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit runtime smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

ditto -x -k "$archive" "$stage/extracted"
mkdir "$stage/moved" "$stage/empty home"
mv "$stage/extracted/LabKit Python CHRONO-OVERLAY" "$stage/moved/Relocated overlay"
bundle="$stage/moved/Relocated overlay"
cp "$coverage/probe_chrono_import.py" "$bundle/"
cp "$coverage/synthetic-pulse.DTA" "$stage/input pulse.DTA"
printf '[]\n' > "$stage/empty events.json"

# The system PATH excludes externally installed uv and Python.
clean=(env -i PATH=/usr/bin:/bin HOME="$stage/empty home" QT_QPA_PLATFORM=offscreen UV_OFFLINE=1)
(
    cd "$stage"
    "${clean[@]}" sh -c '! command -v uv >/dev/null 2>&1'
    "${clean[@]}" sh "$bundle/launch.sh" --list
    "${clean[@]}" sh "$bundle/launch.sh" chrono_overlay --verify-events "$stage/empty events.json"
)
(
    cd "$bundle"
    "${clean[@]}" ./runtime/bin/python3.14 -E -s -B probe_chrono_import.py "$stage/input pulse.DTA"
)
test ! -e "$bundle/.venv"
