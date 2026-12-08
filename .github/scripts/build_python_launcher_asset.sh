#!/usr/bin/env bash
set -euo pipefail

source_commit=$(git rev-parse --verify --end-of-options "$1^{commit}")
archive=$2
folder='LabKit Python Launcher/'
readme=$(cat <<'README'
# LabKit Python Launcher

Extract this ZIP and keep its files together. Double-click **launch.command** on macOS or **launch.cmd** on Windows. On Linux, use the file manager Run action for **launch.sh** where available.

If the macOS entry does not open from Finder, run `/bin/sh ./launch.command` in Terminal from this folder. You can also type `/bin/sh` followed by a space, drag `launch.command` into Terminal, and press Return.

The launcher prepares Python automatically and retrieves the official Python Build. First use requires internet access and a writable user folder. The same launcher reuses the installed build on subsequent starts.

See the [LabKit user guide](https://pluze.github.io/LabKit-MATLAB-Workbench/) for supported platforms and archive requirements.
README
)

git archive --format=zip --output="$archive" --prefix="$folder" \
    --add-virtual-file="${folder}README.md:$readme"$'\n\n'"This Launcher was built from LabKit $1."$'\n' \
    "$source_commit" launcher.py launch.command launch.sh launch.cmd launch.ps1
