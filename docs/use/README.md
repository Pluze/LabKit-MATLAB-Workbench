# Use LabKit

```labkit-page
id: use
type: tutorial
audience: new-user
summary: Install or update LabKit, open the Launcher, choose an App, and find the current guide for your workflow.
```

Keep experimental data, projects, and exported results in a user-owned folder. On Windows, use `py -3 launcher.py` in place of `python3 launcher.py`.

## From a Checkout

- **MATLAB.** Use Base MATLAB R2022b or later. Open the project root and run `labkit_launcher`. See the [Launcher manual](apps/labkit-core/launcher/README.md) for catalog, preferences, and deployment controls.
- **Python.** Use Python 3.11 or later. From the root, run `python3 launcher.py`. In **Open an App**, choose an available App. LabKit builds it on demand, then reuses the build while its inputs match. Run `python3 launcher.py --list` for commands and verification status.

## With One Launcher

- **MATLAB.** Download [`labkit_launcher.m`](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m). Open its folder in Base MATLAB, run `labkit_launcher`, and follow the installation prompts.
- **Python.** Check the [release assets](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases). If the same release offers `launcher.py` and a Python Build ZIP, download `launcher.py` and run it with Python 3.11 or later. It retrieves and verifies the matching build, then reuses the installed copy. A release without those assets can run the native MATLAB Apps from its source ZIP. To use the current Python Launcher in that case, start from a checkout.

See [Upgrade or roll back LabKit](upgrade.md) for selecting a release or checking for updates.

## From an Archive

| Archive | Start in the extracted root |
| --- | --- |
| LabKit **Source code (zip)** | Run `labkit_launcher` in Base MATLAB. For a tag that includes the Python Launcher and compiler toolchain, `python3 launcher.py` can also build Apps on demand. |
| MATLAB App ZIP | Run `labkit_launcher` in Base MATLAB. The catalog shows the Apps included in the ZIP. |
| Portable Python Build or App ZIP | Run `python3 launcher.py`. It runs the compiled Apps using a locked environment. First startup may need internet access. |
| Python Runtime ZIP | Run `./launch.sh` on macOS or Linux, or `./launch.ps1` in PowerShell 7 on Windows. This uses the included Python and dependencies. Preserve executable permissions on macOS and Linux. |

Python archives include startup instructions and `manifest.json`. In new archives, `app/apps/` holds one folder per App, `app/labkit/` holds the shared Python runtime code, and a portable archive's `app/pyproject.toml` and `app/uv.lock` define its environment. Keep `app/` beside the root files when moving the archive. Use `--check` to verify its files or `--version` for its release and source revision. If macOS blocks the embedded interpreter in a locally built Runtime ZIP, use the portable archive for the same selection.

## Requirements

Python use requires no MATLAB installation, MATLAB Runtime, or license. The portable Launcher uses uv to prepare its locked Python environment. If uv is absent, the Python Launcher can install it using pip in a local virtual environment. Archive verification workflows cover macOS ARM64, Ubuntu ARM64, Ubuntu x86-64, and Windows x64. Runtime ZIPs work on the platform named in their manifest. Linux also needs desktop Qt libraries. Ubuntu ARM64 may require a C toolchain for a portable archive with MAT object support. Check the App guide for hardware and codec requirements.

## Package Python Apps

From a complete source folder, open `python3 launcher.py`, choose **Create a Python archive** or **Create a Python archive with Runtime**, and select one or more Apps. The Launcher prints progress and the final archive path. For a scripted selection use `python3 launcher.py --package APP_COMMAND APP_COMMAND`. Add `--with-runtime` to include Python for this host where the selected Apps support it. Use a fresh output folder with `--output-dir` when an archive of the same selection already exists.

From MATLAB, check Apps in the Launcher catalog, choose **Python** or **Python with Runtime**, and click **Package Checked**. Install uv before building. The session log reports source compatibility for each checked App before packaging, then shows build progress and the resulting ZIP path. A failed compatibility check for any App stops the archive build.

## Open An App

Select an App and click **Open Selected App**. The session log shows startup progress. If the App cannot start, look there for the error message.

Use the [App catalog](apps/README.md) to choose a workflow and confirm its input and output formats.

## Common App Commands

Click **LabKit ▾** at the upper left of the App window to open the tools menu.

- **Copy Main Plots** copies the current workspace plots.
- **Copy Current Interface** copies the complete App window as an image.
- **LabKit ▾ > Diagnostics > Open Session Log...** shows messages from the current session. Filter by severity, or turn on TRACE capture if you need more detail while reproducing a problem.

To resume work later, check the App guide for a project save option. Use the App’s export controls for results you want to use elsewhere. For troubleshooting after the App closes, look for its session log under `artifacts/logs/sessions/`.

## Source Checkout

Clone the repository only when you need source development, tests, profiling, or review:

```bash
git clone https://github.com/Pluze/LabKit-MATLAB-Workbench.git
cd LabKit-MATLAB-Workbench
```

In MATLAB, open the cloned folder and run `buildtool headless` for the headless test suite. See [Testing](../develop/testing.md) for other build tasks.
