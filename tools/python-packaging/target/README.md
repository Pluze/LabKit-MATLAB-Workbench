# LabKit Python App archive

Extract the entire ZIP and open its root folder. If Python 3.11 or newer is available, run `python3 launcher.py` or `py -3 launcher.py` on Windows. Pick an App from the menu.

If the archive contains `app/runtime/`, you can start without a system Python. On macOS and Linux, run `./launch.sh`. On Windows, run `./launch.ps1` in PowerShell 7. Use the platform shown in `manifest.json` and preserve executable permissions when extracting on macOS and Linux.

An archive without `app/runtime/` uses uv to prepare locked Python and package dependencies. The first launch may need internet access. Ubuntu requires the Qt system libraries. A portable package with MAT object support may need a C compiler on Ubuntu ARM64 to prepare its pinned dependency. MATLAB, MATLAB Runtime, and an original LabKit checkout are unnecessary.

On macOS, Gatekeeper can block a quarantined embedded interpreter from a locally built Runtime ZIP. Use the portable ZIP for the same App selection when macOS reports this restriction.

The root contains the entry points and manifest. The `app/` directory holds generated files, locked dependencies, license metadata, and any embedded interpreter. Keep it beside the root files when moving the archive.

Use `--list` for the packaged App IDs and versions, `--version` for the build's source commit and release tag when present, or `--check` to verify the payload and any embedded runtime. The manifest records the selected Apps and dependencies. License and wheel metadata are under `app/LICENSES/`.
