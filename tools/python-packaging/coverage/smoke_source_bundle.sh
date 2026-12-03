#!/usr/bin/env bash
set -euo pipefail

coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=$(dirname "$coverage")
root=$(cd "$tool/../.." && pwd)
stage=$(mktemp -d "${TMPDIR:-/tmp}/LabKit source smoke.XXXXXX")
trap 'rm -rf "$stage"' EXIT

unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
if [ "$#" -eq 0 ]; then
    echo "Building Chrono Overlay, CIC, CSC and VT Resistance from source"
    UV_PROJECT_ENVIRONMENT="$stage/build-env" uv run --project "$tool" --locked python "$tool/package_probe.py" \
        --app-root "$root/apps/electrochem/chrono_overlay" \
        --app-root "$root/apps/electrochem/cic" \
        --app-root "$root/apps/electrochem/csc" \
        --app-root "$root/apps/electrochem/vt_resistance" \
        --output-dir "$stage/build"
    slug=CHRONO-OVERLAY-CIC-CSC-VT-RESISTANCE
    archive="$stage/build/LabKit-Python-$slug-experiment.zip"
else
    # Release rehearsal supplies its Chrono Overlay archive.
    slug=CHRONO-OVERLAY
    archive=$1
fi
python3 -m zipfile -e "$archive" "$stage"
bundle="$stage/LabKit Python $slug"
cp "$coverage/synthetic-pulse.DTA" "$stage/synthetic-pulse.DTA"
listed=$(cd "$stage" && sh "$bundle/launch.sh" --list)
printf '%s\n' "$listed"
expected=$'chrono_overlay'
if [ "$#" -eq 0 ]; then
    expected=$'chrono_overlay\ncic\ncsc\nvt_resistance'
fi
test "$(printf '%s\n' "$listed" | awk '{print $1}')" = "$expected"
cd "$bundle"
export PYTHONPATH=. QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
uv run --locked python "$coverage/probe_chrono_import.py" "$stage/synthetic-pulse.DTA"
if [ "$#" -eq 0 ]; then
    reference="$coverage/references"
    cp "$reference/cvct normal.DTA" "$stage/cvct normal.DTA"
    uv run --locked python "$coverage/verify_csc_import.py" "$stage/cvct normal.DTA" "$reference"
    uv run --locked python "$coverage/verify_pulse_bundle.py" "$stage/synthetic-pulse.DTA" "$reference"
fi
