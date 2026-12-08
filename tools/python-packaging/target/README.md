# LabKit Python App archive

Extract the entire ZIP and open the new folder.

- **macOS** — double-click `launch.command`.
- **Windows** — double-click `launch.cmd`. On managed computers, the organization’s Windows script policy still applies.
- **Linux** — use **Run** on `launch.sh` if your file manager offers executable-script launch.

If the macOS entry does not open from Finder, run `/bin/sh ./launch.command` in Terminal from this folder. You can also type `/bin/sh` followed by a space, drag `launch.command` into Terminal, and press Return.

If there is one App, it opens directly. If there are several, choose the one you want from the LabKit dialog. First setup may take a few minutes. Keep the `app` folder beside the launchers.

An archive containing `app/runtime/` uses its included Python and dependencies and can start offline. Use the platform shown in `manifest.json`.

A portable archive prepares uv, Python, and locked dependencies as needed. First setup needs internet access if the local cache is empty. The shell launcher works without a preinstalled Python, Conda, or uv. Ubuntu requires the Qt system libraries. A portable package with MAT object support may need a C compiler on Ubuntu ARM64 to prepare its pinned dependency. MATLAB, MATLAB Runtime, and an original LabKit checkout are unnecessary.

If macOS blocks the bundled interpreter, the macOS ARM64 Runtime archive prepares managed Python for the same Apps. This first setup requires internet if the dependencies are uncached.

Keep `app/` beside the entry points when moving the archive. The files have the following roles.

```text
LabKit Python …/
├── launch.command, launch.cmd, launch.sh, launch.ps1, launcher.py
├── README.md, manifest.json
└── app/
    ├── apps/
    │   └── <app-id>/
    │       ├── compiled.py
    │       ├── declaration.json
    │       └── assets/                when used by this App
    ├── labkit/                        shared Python implementation
    ├── LICENSES/                      dependency notices and versions
    ├── pyproject.toml, uv.lock, .python-version   portable and macOS Runtime archives
    ├── .venv/                         created on a portable archive's first run
    └── runtime/                       embedded Runtime archives
```

The manifest maps each App ID to its generated files. The App's MATLAB source remains the place to make changes for the next build.

Use `--list` for the packaged App IDs and versions, `--version` for the build's source commit and release tag when present, or `--check` to verify the payload and any embedded runtime. The manifest records the selected Apps and dependencies. License and wheel metadata are under `app/LICENSES/`.
