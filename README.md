# LabKit MATLAB Workbench

<img src="tools/docs/assets/labkit-perspective.svg" width="44" height="44" alt="">

[![Release](https://img.shields.io/github/v/release/Pluze/LabKit-MATLAB-Workbench?label=release)](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases)
[![Continuous Integration](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-0969da)](https://pluze.github.io/LabKit-MATLAB-Workbench/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LabKit is an open-source research workbench for laboratory measurement, analysis, and visualization. Open an App to inspect experimental data, work with plots and measurements, and export results. Call its public scientific libraries from MATLAB scripts, or build a new workflow with the App SDK.

One MATLAB codebase serves both runtime targets. MATLAB runs Apps natively. The LabKit compiler generates Python Apps from supported MATLAB source. The Python path runs without MATLAB, MATLAB Runtime, or a MATLAB license.

## Quick Start

| What you have | MATLAB | Python |
| --- | --- | --- |
| Source checkout | Open the root in MATLAB and run `labkit_launcher`. | In the root folder, double-click `launch.command` on macOS or `launch.cmd` on Windows. On Linux, use **Run** on `launch.sh` if your file manager offers it. |
| Just a Launcher | Download [`labkit_launcher.m`](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m), open its folder in MATLAB, and run `labkit_launcher`. | When a release lists both `launcher.py` and a Python Build ZIP, download and run `launcher.py` with Python 3.11+. For first-time setup without Python, put the matching shell script from that release's source archive beside it. If these assets are absent, use the current source checkout. |
| An archive | Extract **Source code (zip)** or your MATLAB App ZIP. Open the extracted root in MATLAB and run `labkit_launcher`. | Extract the complete Python Build, App, or Runtime ZIP and open the launcher in its root folder. |

Native Apps require Base MATLAB R2022b or later. The shell entry prepares Python and uv on first use when needed. Run it with `--prepare` to set up without opening an App. A Runtime ZIP uses its included Python and dependencies. Use `--list` to see available Python Apps. The portable build prepares its locked environment on first use. A checkout builds the selected App on demand and reuses a matching build afterward. [Release assets](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest) · [Setup and platform requirements](docs/use/README.md)

## Explore the Workbench

![The LabKit EIS App with Nyquist and Bode plots from a synthetic lab fixture.](tools/docs/assets/eis-workbench.webp)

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
