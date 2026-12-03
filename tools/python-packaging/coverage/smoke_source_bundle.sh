#!/usr/bin/env bash
set -euo pipefail

coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=$(dirname "$coverage")
root=$(cd "$tool/../.." && pwd)
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit source smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
archive=${1:-"$stage/build/LabKit-Python-CHRONO-OVERLAY-experiment.zip"}
if [ "$#" -eq 0 ]; then
    uv run --project "$tool" --locked python "$tool/package_probe.py" \
        --app-root "$root/apps/electrochem/chrono_overlay" --output-dir "$stage/build"
fi
python3 -m zipfile -e "$archive" "$stage"
bundle="$stage/LabKit Python CHRONO-OVERLAY"
cp "$coverage/probe_chrono_import.py" "$bundle/"
cp "$coverage/synthetic-pulse.DTA" "$stage/input pulse.DTA"
(cd "$stage" && sh "$bundle/launch.sh" --list)
(cd "$bundle" && QT_QPA_PLATFORM=offscreen uv run --locked python probe_chrono_import.py "$stage/input pulse.DTA")
