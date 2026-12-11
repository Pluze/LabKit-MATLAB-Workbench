# LabKit Workbench

```labkit-page
id: home
type: landing
audience: new-user
summary: Download LabKit and find a desktop App that can open your experimental data and export results.
```

Open-source desktop apps for experimental data analysis. Open instrument files, compare measurements, and export plots or results.

- [Browse Apps](use/apps/README.md)
- [Download for MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m)
- [Download without MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/LabKit-Python-Launcher.zip)

Use Base MATLAB R2022b or later, or run supported Apps through the Python Launcher. First-time Python setup needs internet access. [Installation and platform requirements](use/README.md#with-one-launcher)

## Find an App for Your Data

- [Compare impedance scans](use/apps/electrochemistry/eis/README.md) Open Gamry EIS `.DTA` files and export Nyquist and Bode data from EIS.
- [Measure ECG signal quality](use/apps/wearable/ecg-print/README.md) Detect R peaks and measure per-beat signal-to-noise ratio in ECG Print.
- [Measure temperatures in images](use/apps/image-measurement/flir-thermal/README.md) Open FLIR radiometric images and export temperature data or rendered images.

## Inside the EIS App

![The LabKit EIS App with Nyquist and Bode plots from a synthetic impedance scan.](../tools/docs/assets/eis-workbench.webp)

## Script, Develop, or Review Changes

- [API reference](reference/README.md) for calling LabKit functions from MATLAB with documented inputs, units, and outputs.
- [Develop LabKit](develop/README.md) for building Apps with the SDK, targeting Python, and contributing to the project.
- [Changes](changes/README.md) for the rationale behind current behavior and [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) for published versions and downloads.
