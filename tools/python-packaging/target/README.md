# LabKit Python experiment bundle

Install uv and run `./launch.sh --list` to see the packaged Apps. Run
`./launch.sh APP_ID` to launch one. The PowerShell candidate is
`./launch.ps1 APP_ID`. Windows launch is unverified.

An archive with a `runtime/` directory includes Python and its dependencies.
Extract it with executable permissions preserved and run `./launch.sh APP_ID`
on the platform listed in `manifest.json`. uv is unnecessary at launch.

Run `./launch.sh --check` to check the extracted payload against its
manifest fingerprints, including the Python runtime where bundled.

For a source-only archive, on first launch uv prepares the pinned Python environment and may require
network access. The runtime uses the archive contents and the locked Python
dependencies. Wheel metadata and license texts are under `LICENSES/`.
