#!/bin/sh
set -eu
root="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
if [ "$#" -gt 0 ] || [ "${LABKIT_GUI_TEST_MODE:-}" = hidden ]; then
    exec /bin/sh "$root/launch.sh" "$@"
fi

log="$(mktemp -t labkit-launch)"
trap 'rm -f "$log"' EXIT
if /bin/sh "$root/launch.sh" >"$log" 2>&1; then
    exit 0
else
    code=$?
fi
/usr/bin/osascript - "$log" <<'APPLESCRIPT'
on run arguments
    set logPath to item 1 of arguments
    set details to do shell script "/usr/bin/tail -n 8 " & quoted form of logPath
    display alert "LabKit couldn’t open" message ("Make sure you extracted the whole ZIP. First-time setup may need an internet connection." & return & return & details) buttons {"Close"} default button "Close"
end run
APPLESCRIPT
exit "$code"
