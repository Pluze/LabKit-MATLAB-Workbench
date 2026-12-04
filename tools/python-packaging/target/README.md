# LabKit Python bundle

Install uv and run `./launch.sh --list` to see the packaged Apps. Run
`./launch.sh APP_ID` to launch one. On Windows, use PowerShell 7
and run `./launch.ps1 APP_ID`.

An archive with a `runtime/` directory includes Python and its dependencies.
Extract it on the platform listed in `manifest.json`. Preserve executable
permissions on macOS and Linux. Run the same launch command for your
platform. The embedded interpreter uses the dependencies recorded in the
manifest.

Run `./launch.sh --check` to check the extracted payload against its
manifest fingerprints, including the Python runtime where bundled. On
Windows, run `./launch.ps1 --check`. A normal launch checks the App and
shared package files before opening the interface.

For a source-only archive, uv prepares a pinned Python environment in the
archive's `.venv` directory. First launch may require network access.
On Ubuntu ARM64, a source archive that includes MATLAB object support
requires a C toolchain and the ordinary Qt system libraries. uv builds the
locked MAT object dependency on first launch when no cached wheel exists.
The launcher uses the archive's locked dependencies and ignores inherited
Python import paths. Wheel metadata and license texts are under `LICENSES/`.
