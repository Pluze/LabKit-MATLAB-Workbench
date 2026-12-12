<img src="tools/docs/assets/labkit-perspective.svg" width="44" height="44" alt="">

# LabKit Workbench

[![Release](https://img.shields.io/github/v/release/Pluze/LabKit-MATLAB-Workbench?label=release)](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) [![Continuous Integration](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Pluze/LabKit-MATLAB-Workbench/actions/workflows/ci.yml) [![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-0969da)](https://pluze.github.io/LabKit-MATLAB-Workbench/) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

LabKit Workbench brings together 25 open-source desktop Apps for laboratory measurement, analysis, and visualization. Record instrument readings, analyze signals and images, and export plots and tables.

[**Browse Apps**](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/) · [**Download for MATLAB**](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m) · [**Download without MATLAB**](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/LabKit-Python-Launcher.zip)

- **MATLAB R2022b or later** — Run `labkit_launcher` from the download folder in Base MATLAB.
- **Without MATLAB** — Extract the Python Launcher and open `launch.cmd` (Windows), `launch.command` (macOS), or `launch.sh` (Linux). Check the catalog for Apps that need a separate package.

Both launchers need internet access for first setup. [Setup and platform requirements](https://pluze.github.io/LabKit-MATLAB-Workbench/use/#with-one-launcher)

## Explore the Workbench

| [![EIS with synthetic data](tools/docs/assets/eis-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/electrochemistry/eis/)<br>**[EIS](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/electrochemistry/eis/)**<br>Impedance | [![ECG Print with synthetic data](tools/docs/assets/ecg-print-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/wearable/ecg-print/)<br>**[ECG Print](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/wearable/ecg-print/)**<br>Beat quality | [![FLIR Thermal with synthetic data](tools/docs/assets/flir-thermal-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/image-measurement/flir-thermal/)<br>**[FLIR Thermal](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/image-measurement/flir-thermal/)**<br>Heat maps |
| :---: | :---: | :---: |
| [![Mark-10 Monitor with synthetic data](tools/docs/assets/mark10-monitor-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/force-gauges/mark10-monitor/)<br>**[Mark-10 Monitor](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/force-gauges/mark10-monitor/)**<br>Stiffness | [![DIC Postprocess with synthetic data](tools/docs/assets/dic-postprocess-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/dic/dic-postprocess/)<br>**[DIC Post&shy;process](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/dic/dic-postprocess/)**<br>Strain maps | [![Gait Analysis with synthetic data](tools/docs/assets/gait-analysis-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/gait/gait-analysis/)<br>**[Gait Analysis](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/gait/gait-analysis/)**<br>Step metrics |
| [![Nerve Response with synthetic data](tools/docs/assets/nerve-response-analysis-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/neurophysiology/nerve-response-analysis/)<br>**[Nerve Response](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/neurophysiology/nerve-response-analysis/)**<br>Event counts | [![T-Test Wizard with synthetic data](tools/docs/assets/ttest-wizard-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/statistics/ttest-wizard/)<br>**[T-Test Wizard](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/statistics/ttest-wizard/)**<br>Group tests | [![Figure Studio with synthetic data](tools/docs/assets/figure-studio-workbench.webp)](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/labkit-core/figure-studio/)<br>**[Figure Studio](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/labkit-core/figure-studio/)**<br>Plot styling |

[Browse all Apps](https://pluze.github.io/LabKit-MATLAB-Workbench/use/apps/) to compare input formats, outputs, and runtime support. Screenshots show real MATLAB workflows using synthetic data.

## Build on LabKit

You can use the same readers and analysis functions in a MATLAB script. For example, with the repository root on your path and a Gamry impedance file in the current folder, read frequency and impedance magnitude without opening EIS.

```matlab
[scan, status] = labkit.dta.loadFile("measurement.DTA", "eis");
if ~status.ok
    error("%s", status.message)
end
spectrum = table(scan.freq_Hz, scan.Zmod_ohm, 'VariableNames', {'Hz', 'Ohm'});
```

- [Explore scientific APIs](https://pluze.github.io/LabKit-MATLAB-Workbench/reference/) for recordings, images, instruments, and GUI-free App calculations.
- [Build an App](https://pluze.github.io/LabKit-MATLAB-Workbench/develop/) with shared layouts, session diagnostics, and packaging. Keep your methods and exports in your own package, including in an [independent repository](https://pluze.github.io/LabKit-MATLAB-Workbench/develop/private-apps.html).
- [Follow a scientific change](https://pluze.github.io/LabKit-MATLAB-Workbench/develop/app-authoring/architecture.html#from-requirement-to-release) through human review, coding-agent guidance, contract tests, and protected integration.

[Setup and updates](https://pluze.github.io/LabKit-MATLAB-Workbench/use/) · [Release notes](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest) · [Report a problem or contribute](.github/SUPPORT.md)

## Citation and License

For citation metadata, see the [Zenodo archive](https://zenodo.org/records/21250089) and [DOI: 10.5281/zenodo.21250088](https://doi.org/10.5281/zenodo.21250088). LabKit is open source under the [MIT License](LICENSE).
