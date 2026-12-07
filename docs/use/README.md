# Use LabKit

```labkit-page
id: use
type: tutorial
audience: new-user
summary: Install or update LabKit, open the Launcher, choose an App, and find the current guide for your workflow.
```

Follow these steps to install LabKit and open your first App. If you are changing the source code, start with [Develop LabKit](../develop/README.md).

## Start In MATLAB

Use Base MATLAB R2022b or later and open the folder that contains `labkit_launcher.m`. This can be a checkout, an extracted GitHub **Source code (zip)**, a standalone MATLAB App package, or a folder with only the downloaded [MATLAB Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m). Run `labkit_launcher` and follow the installation prompts if only the Launcher is present. See the [LabKit Launcher manual](apps/labkit-core/launcher/README.md) for details.

Keep experimental data, projects, and exported results in a user-owned folder. Installed Apps run offline when their inputs are local. Device workflows may need the driver and hardware listed in the App guide.

## Start In Python

Use Python 3.11 or newer to run the Launcher. On Windows, use `py -3 launcher.py` wherever these steps say `python3 launcher.py`.

- **Checkout or complete source ZIP.** Run `python3 launcher.py` from the root. Choose **Open an App**, then select a verified App. LabKit builds that App when its source or build inputs change and reuses a matching build on repeat launch. Run `python3 launcher.py --list` to see verified commands and which Apps are outside the verified Python catalog.
- **Launcher download only.** Run the downloaded [Python Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/launcher.py). It checks GitHub for a published Python build, verifies the download, and opens its App picker. Later launches use the locally installed build. See [Upgrade or roll back LabKit](upgrade.md) for choosing a release or checking for updates.
- **Prebuilt or Runtime ZIP.** Extract the ZIP and run `python3 launcher.py` from the extracted root. Select an App from the picker. For a Runtime ZIP with no system Python, run `./launch.sh` on macOS or Linux or `./launch.ps1` in PowerShell 7 on Windows. Preserve executable permissions when extracting on macOS or Linux. The Runtime is built for the platform named in `manifest.json`. Run `python3 launcher.py --check` to verify the archive after extracting, or pass `--check` to the platform script. Use `--version` to display its release version when available and its source revision.

The extracted root contains the launchers, README, and `manifest.json`. Keep `app/` beside them when moving the package. If macOS blocks the embedded interpreter in a locally built Runtime ZIP, use the portable archive for the same App selection.

The portable Launcher uses uv to prepare the locked Python environment with the Python and packages selected by the bundle. If uv is missing, the Python Launcher can provision it in a local virtual environment using pip. Setup and updates may require internet access. The macOS ARM64, Ubuntu ARM64, Ubuntu x86-64, and Windows x64 platforms are verified by the bundle workflows. Linux also requires its desktop Qt system libraries. On Ubuntu ARM64, portable packages with MAT object support may need a C toolchain to prepare the locked object reader. Device and codec requirements are listed in the relevant App guides. Python use requires no MATLAB installation, MATLAB Runtime, or MATLAB license.

## Package Python Apps

From a complete source folder, open `python3 launcher.py`, choose **Create a Python archive** or **Create a Python archive with Runtime**, and select one or more Apps. The Launcher prints progress and the final archive path. For a scripted selection use `python3 launcher.py --package APP_COMMAND APP_COMMAND`. Add `--with-runtime` to include Python for this host where the selected Apps support it. Use a fresh output folder with `--output-dir` when an archive of the same selection already exists.

From MATLAB, check Apps in the Launcher catalog, choose **Python** or **Python with Runtime**, and click **Package Checked**. Install uv before building. The Launcher displays progress, diagnostics, and the resulting ZIP path in its session log.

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
