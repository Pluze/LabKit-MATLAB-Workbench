#!/bin/sh
set -eu
cd "$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
if ! command -v uv >/dev/null 2>&1; then
    printf '%s\n' 'uv is required. Install it and make it available on PATH.' >&2
    exit 127
fi
exec uv run --locked python launcher.py "$@"
