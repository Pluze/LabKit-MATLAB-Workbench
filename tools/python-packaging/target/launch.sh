#!/bin/sh
set -eu
cd "$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
if [ -d runtime ]; then
    if [ -f runtime/python.exe ]; then
        printf '%s\n' 'This archive contains Windows Python. Run launch.ps1 on Windows.' >&2
        exit 126
    fi
    if [ ! -x runtime/bin/python3.14 ]; then
        printf '%s\n' 'Bundled Python is missing or not executable. Extract the ZIP with permissions preserved.' >&2
        exit 126
    fi
    exec ./runtime/bin/python3.14 -E -s -B launcher.py "$@"
fi
if ! command -v uv >/dev/null 2>&1; then
    printf '%s\n' 'uv is required. Install it and make it available on PATH.' >&2
    exit 127
fi
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
# @linux-arm64-mat-launch@
exec uv run --locked python -E -s -B launcher.py "$@"
