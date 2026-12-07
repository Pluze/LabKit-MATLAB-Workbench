# LabKit Python App archive

Extract the entire ZIP. In its root folder run `./launch.sh` on macOS or Linux, or `./launch.ps1` in Windows PowerShell. Pick an App from the menu. Pass `--prepare` to set up the environment without opening an App. Preserve executable permissions when extracting on macOS and Linux.

An archive containing `app/runtime/` uses its included Python and dependencies and can start offline. Use the platform shown in `manifest.json`.

A portable archive prepares uv, Python, and locked dependencies as needed. First setup needs internet access if the local cache is empty. The shell launcher works without a preinstalled Python, Conda, or uv. Ubuntu requires the Qt system libraries. A portable package with MAT object support may need a C compiler on Ubuntu ARM64 to prepare its pinned dependency. MATLAB, MATLAB Runtime, and an original LabKit checkout are unnecessary.

On macOS, Gatekeeper can block a quarantined embedded interpreter from a locally built Runtime ZIP. Use the portable ZIP for the same App selection when macOS reports this restriction.

Keep `app/` beside the entry points when moving the archive. The files have the following roles.

```text
LabKit Python …/
├── launcher.py, launch.sh, launch.ps1
├── README.md, manifest.json
└── app/
    ├── apps/
    │   └── <app-id>/
    │       ├── compiled.py
    │       ├── declaration.json
    │       └── assets/                when used by this App
    ├── labkit/                        shared Python implementation
    ├── LICENSES/                      dependency notices and versions
    ├── pyproject.toml, uv.lock, .python-version   portable archives
    ├── .venv/                         created on a portable archive's first run
    └── runtime/                       embedded Runtime archives
```

The manifest maps each App ID to its generated files. The App's MATLAB source remains the place to make changes for the next build.

Use `--list` for the packaged App IDs and versions, `--version` for the build's source commit and release tag when present, or `--check` to verify the payload and any embedded runtime. The manifest records the selected Apps and dependencies. License and wheel metadata are under `app/LICENSES/`.
