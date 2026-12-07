#!/bin/sh
set -eu
cd "$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
if [ -d app/runtime ]; then
    if [ -f app/runtime/python.exe ]; then
        printf '%s\n' 'This archive contains Windows Python. Run launch.ps1 on Windows.' >&2
        exit 126
    fi
    python=./app/runtime/bin/python3.14
    if [ ! -x "$python" ]; then
        printf '%s\n' 'Bundled Python is missing or not executable. Extract the ZIP with permissions preserved.' >&2
        exit 126
    fi
    if [ "$(uname -s)" = Darwin ] &&
        /usr/bin/xattr -p com.apple.quarantine "$python" >/dev/null 2>&1 &&
        /usr/bin/codesign -dv "$python" 2>&1 | /usr/bin/grep -qx 'Signature=adhoc'; then
        printf '%s\n' 'macOS has quarantined this embedded Python. Use the portable LabKit archive for this selection.' >&2
        exit 126
    fi
    exec "$python" -E -s -B launcher.py --prepared "$@"
fi
if ! command -v uv >/dev/null 2>&1; then
    printf '%s\n' 'uv is required. Install it and make it available on PATH.' >&2
    exit 127
fi
exec uv run --no-project --python "$(cat app/.python-version)" python -E -s -B launcher.py "$@"
