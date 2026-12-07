# LabKit MATLAB Workbench

<img src="tools/docs/assets/labkit-perspective.svg" width="44" height="44" alt="">

[![Release](https://img.shields.io/github/v/release/Pluze/LabKit-MATLAB-Workbench?label=release)](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases)
[![Continuous Integration](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-0969da)](https://pluze.github.io/LabKit-MATLAB-Workbench/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LabKit is a collection of focused MATLAB Apps for laboratory analysis, measurement, and visualization. Open an App from one launcher to review data, inspect plots, and export results. Workflows include electrochemistry, DIC, image measurement, biosignals, gait, force gauges, and statistics.

Use Base MATLAB for native Apps or Python for compatible generated Apps. MATLAB source is shared across both paths. The Python path requires neither MATLAB nor MATLAB Runtime.

## Quick Start

| How you got LabKit | MATLAB | Python |
| --- | --- | --- |
| Cloned or downloaded the source | Open the project root in MATLAB and run `labkit_launcher`. | In the project root, run `python3 launcher.py` and choose an App. On Windows, use `py -3 launcher.py`. |
| Downloaded a Launcher by itself | Download the [MATLAB Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m), open its folder in MATLAB, and run `labkit_launcher`. Follow the installation prompts. | Download the [Python Launcher](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/launcher.py) and run it with Python 3.11 or newer. It downloads the official prebuilt Apps on first use. |
| Downloaded an archive | Extract **Source code (zip)** from [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest), or extract your MATLAB App package. Open the extracted root in MATLAB and run `labkit_launcher`. | Extract the **LabKit Python** build or Runtime ZIP. Run `python3 launcher.py` from the extracted root. A Runtime ZIP can also start with `./launch.sh` on macOS or Linux or `./launch.ps1` in PowerShell on Windows, using its included Python. |

Use `python3 launcher.py --list` to see available Python Apps. A portable Python build prepares its locked Python environment on first use and may need network access. A source checkout builds the selected App on demand and reuses a matching build on subsequent runs. For requirements, packaging, and updates, see [Use LabKit](https://pluze.github.io/LabKit-MATLAB-Workbench/use/).

## Choose Your Goal

| I want to | Start here |
| --- | --- |
| Find an App for my data, understand its calculations and limits, or follow a workflow | [App catalog and guides](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/) |
| Call analysis functions from MATLAB scripts or look up inputs and outputs | [API reference](https://pluze.github.io/LabKit-MATLAB-Workbench/reference/) |
| Build or extend an App, contribute code, test, or maintain a release | [Develop LabKit](https://pluze.github.io/LabKit-MATLAB-Workbench/develop/) |
| Understand why behavior changed | [Changes](https://pluze.github.io/LabKit-MATLAB-Workbench/changes/) |
| Report a problem or request a workflow | [Support and contributing](.github/SUPPORT.md) |

App guides own workflow details; the API reference owns exact function contracts. [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) describe published versions and upgrade actions.

## Citation and License

For citation metadata, see the [Zenodo archive](https://zenodo.org/records/21250089) and [DOI: 10.5281/zenodo.21250088](https://doi.org/10.5281/zenodo.21250088). LabKit is open source under the [MIT License](LICENSE).
