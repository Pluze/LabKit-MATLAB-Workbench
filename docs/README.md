# LabKit Workbench

```labkit-page
id: home
type: landing
audience: new-user
summary: Download LabKit and find a desktop App that can open your experimental data and export results.
```

Open-source desktop apps for analyzing, plotting, and exporting experimental data.

[Download for MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m) · [Download without MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/LabKit-Python-Launcher.zip) · [Browse Apps](use/apps/README.md)

Use Base MATLAB R2022b or later, or run supported Apps through the Python Launcher. First-time Python setup needs internet access. [Installation and platform requirements](use/README.md#with-one-launcher)

## Find an App for Your Data

- Open Gamry EIS `.DTA` files, compare Nyquist and Bode plots, and export impedance data. [EIS](use/apps/electrochemistry/eis/README.md)
- Open ECG recordings, detect R peaks, and measure signal-to-noise ratio for each beat. [ECG Print](use/apps/wearable/ecg-print/README.md)
- Open FLIR radiometric images, measure temperatures, and export data and rendered images. [FLIR Thermal](use/apps/image-measurement/flir-thermal/README.md)

![The LabKit EIS App with Nyquist and Bode plots from a synthetic impedance scan.](../tools/docs/assets/eis-workbench.webp)

The [App catalog](use/apps/README.md) lists more workflows and their input formats, outputs, and operating limits.

## Script, Develop, or Review Changes

- [API reference](reference/README.md) for calling LabKit functions from MATLAB with documented inputs, units, and outputs.
- [Develop LabKit](develop/README.md) for building Apps with the SDK, targeting Python, and contributing to the project.
- [Changes](changes/README.md) for the rationale behind current behavior and [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) for published versions and downloads.
