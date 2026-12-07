# LabKit Documentation

```labkit-page
id: home
type: landing
audience: new-user
summary: Install LabKit, choose an App for your data, look up a MATLAB function, or find out what changed.
```

Run LabKit Apps for laboratory data in Base MATLAB or use the supported Python builds.

## Start LabKit

| How you got LabKit | MATLAB | Python |
| --- | --- | --- |
| Cloned or downloaded the source | Open the project root in MATLAB and run `labkit_launcher`. | In the project root, run `python3 launcher.py` and choose an App. On Windows, use `py -3 launcher.py`. |
| Downloaded a Launcher by itself | Download the [MATLAB Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m), open its folder in MATLAB, and run `labkit_launcher`. Follow the installation prompts. | Download the [Python Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/launcher.py) and run it with Python 3.11 or newer. It downloads the official prebuilt Apps on first use. |
| Downloaded an archive | Extract **Source code (zip)** from [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest), or extract your MATLAB App package. Open the extracted root in MATLAB and run `labkit_launcher`. | Extract the **LabKit Python** build or Runtime ZIP. Run `python3 launcher.py` from the extracted root. A Runtime ZIP can also start with `./launch.sh` on macOS or Linux or `./launch.ps1` in PowerShell on Windows, using its included Python. |

See [Use LabKit](use/README.md) for setup, platform requirements, and packaging.

## Choose By Goal

| I want to | Go to |
| --- | --- |
| Install or update LabKit, open the Launcher, or choose an App | [Use LabKit](use/README.md) |
| Build or extend an App, change source, test, document, package, or release | [Develop LabKit](develop/README.md) |
| Look up MATLAB syntax, fields, defaults, errors, or schemas | [Reference](reference/README.md) |
| Find out why an App or MATLAB function changed | [Changes](changes/README.md) |

## How The Documentation Fits Together

Read an App guide for instructions, or open a function reference for its arguments, defaults, and return values. To see what changed in a particular version, check [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases).

Search by App or function name, or browse the [documentation map](map/index.html).

## Need Help?

If an App behaves differently from its guide, tell us which App you used, what you did, what you expected, and what happened. See [Support](../.github/SUPPORT.md) for the logs to include and the details to remove before sharing.
