# Use LabKit

```labkit-page
id: use
type: tutorial
audience: new-user
summary: Install or update LabKit, open the Launcher, choose an App, and find the current guide for your workflow.
```

Keep experimental data, projects, and exported results in a user-owned folder. For Python, double-click `launch.command` on macOS or `launch.cmd` on Windows. On Linux, use your file manager’s **Run** action on `launch.sh` where available. First setup can take a few minutes.

## From a Checkout

- **MATLAB.** Use Base MATLAB R2022b or later. Open the project root and run `labkit_launcher`. See the [Launcher manual](apps/labkit-core/launcher/README.md) for catalog, preferences, and deployment controls.
- **Python.** Open the launcher in the source root. Select an App and click **Open App**. LabKit builds it on demand, then reuses the build while its inputs match. Pass `--list` to the shell launcher for commands and verification status.

## With One Launcher

- **MATLAB.** Download [`labkit_launcher.m`](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m). Open its folder in Base MATLAB, run `labkit_launcher`, and follow the installation prompts.
- **Python.** Check the [release assets](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases). If the same release offers `launcher.py` and a Python Build ZIP, download `launcher.py` and run it with Python 3.11 or later. It retrieves and verifies the matching build, then reuses the installed copy. If the computer has no Python, copy `launch.sh` or `launch.ps1` from the same release's source archive beside `launcher.py` and start with the shell script. A release without those assets can run the native MATLAB Apps from its source ZIP. To use the current Python Launcher in that case, start from a checkout.

See [Upgrade or roll back LabKit](upgrade.md) for selecting a release or checking for updates.

## From an Archive

| Archive | Start in the extracted root |
| --- | --- |
| LabKit **Source code (zip)** | Run `labkit_launcher` in Base MATLAB. For a tag that includes the Python Launcher and compiler toolchain, the root shell launcher can also build Apps on demand. |
| MATLAB App ZIP | Run `labkit_launcher` in Base MATLAB. The catalog shows the Apps included in the ZIP. |
| Portable Python Build or App ZIP | Run the root shell launcher. It prepares a locked environment for the compiled Apps. |
| Python Runtime ZIP | Run the root shell launcher on the platform named in the manifest. It uses the included Python and dependencies and can start offline. Preserve executable permissions on macOS and Linux. |

Python archives include startup instructions and `manifest.json`. In new archives, `app/apps/` holds one folder per App, `app/labkit/` holds the shared Python runtime code, and a portable archive's `app/pyproject.toml` and `app/uv.lock` define its environment. Keep `app/` beside the root files when moving the archive. Use `--check` to verify its files or `--version` for its release and source revision. If macOS blocks the embedded interpreter, current macOS ARM64 Runtime archives automatically prepare a managed Python environment for the same Apps. This needs internet on first use. The launcher also repairs Finder-hidden Qt plug-ins in the archive runtime before opening an App.

## Requirements

Python use requires no MATLAB installation, MATLAB Runtime, or license. On supported hosts the shell launcher can prepare a locked environment without preinstalled Python, Conda, or uv. First setup needs internet access and standard shell tools. On macOS and Linux the download requires curl or wget, tar, and sha256sum or shasum. The launcher can reuse the release-tested uv on PATH or install it, along with its managed Python, under `~/.labkit/`. Set `LABKIT_LAUNCHER_HOME` to choose a different writable folder. The system Python and active Conda environment keep their settings. On older archives that require direct Python startup, use Python 3.11 or later. Archive verification workflows cover macOS ARM64, Ubuntu ARM64, Ubuntu x86-64, and Windows x64. Runtime ZIPs work on the platform named in their manifest. Linux also needs desktop Qt libraries. Ubuntu ARM64 may require a C toolchain for a portable archive with MAT object support. Check the App guide for hardware and codec requirements.

Python Apps use the same MATLAB App layout declarations and LabKit's light workbench palette. Controls appear in the sidebar and named workspace views appear in the header. Drag a divider to resize the sidebar or its sections. A narrow workspace can use a view selector to keep all views available. Plot editing shows the current instruction above the data. When a slider includes a numeric field, use its arrows or type a value for precise changes. Right-click a zoomable plot to choose which axes respond to the mouse wheel. An automatic legend stays in place while you zoom or pan. It can change position when you resize the pane. Click a sample to pin its data tip. Hold **Shift** while clicking to compare several samples.

## Package Python Apps

Open the Python Launcher in a complete source folder. Select the Apps you want, choose whether to include Python Runtime, and click **Create Archive…**. Pick a save folder. When the build succeeds, click **Open Save Folder** to find your ZIP. The progress panel shows any build errors. Scripted builds can still use the shell launcher with `--package`.

From MATLAB, check Apps in the Launcher catalog, choose **Python** or **Python with Runtime**, and click **Package Checked**. Choose where to save the ZIP. The Launcher prepares the build environment in the background if uv is missing. First setup needs internet access. If the installed uv cannot fetch the exact interpreter for a Runtime archive, LabKit prepares its release-tested uv in the tool cache. The session log reports source compatibility for each checked App before packaging, then shows build progress and the resulting ZIP path. A failed compatibility check for any App stops the archive build.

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
