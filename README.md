<img src="tools/docs/assets/labkit-perspective.svg" width="44" height="44" alt="">

# LabKit Workbench

[![Release](https://img.shields.io/github/v/release/Pluze/LabKit-MATLAB-Workbench?label=release)](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) [![Continuous Integration](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml) [![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-0969da)](https://pluze.github.io/LabKit-MATLAB-Workbench/) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Open-source desktop apps for experimental data analysis. Open instrument files, compare measurements, and export plots or results.

[**Browse Apps**](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/) · [**Download for MATLAB**](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m) · [**Download without MATLAB**](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/LabKit-Python-Launcher.zip)

Use Base MATLAB R2022b or later and run `labkit_launcher` from the download folder. For supported Apps without MATLAB, extract the Python Launcher and open the script for your operating system. First setup needs internet access. [Setup and platform requirements](https://pluze.github.io/LabKit-MATLAB-Workbench/use/#with-one-launcher)

## Find an App for Your Data

| If you have | You can | App |
| --- | --- | --- |
| Gamry EIS `.DTA` files | Compare impedance scans, plot Nyquist and Bode views, and export CSV | [EIS](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/electrochemistry/eis/) |
| ECG recordings in BIOPAC ACQ, MAT, or a delimited table | Detect R peaks, measure per-beat signal-to-noise ratio, and export results | [ECG Print](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/wearable/ecg-print/) |
| FLIR radiometric images | Measure temperatures and export data and rendered images | [FLIR Thermal](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/image-measurement/flir-thermal/) |

The [App catalog](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/) lists supported files and instruments, outputs, and guides that explain each App's methods and limits. [See EIS in action](https://pluze.github.io/LabKit-MATLAB-Workbench/#inside-the-eis-app).

## Documentation and Support

- [Installation and updates](https://pluze.github.io/LabKit-MATLAB-Workbench/use/) · [Release notes and downloads](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest)
- [Use scientific functions from MATLAB](https://pluze.github.io/LabKit-MATLAB-Workbench/reference/) · [Build or extend an App](https://pluze.github.io/LabKit-MATLAB-Workbench/develop/)
- [Support and contributing](.github/SUPPORT.md)

## Citation and License

For citation metadata, see the [Zenodo archive](https://zenodo.org/records/21250089) and [DOI: 10.5281/zenodo.21250088](https://doi.org/10.5281/zenodo.21250088). LabKit is open source under the [MIT License](LICENSE).
