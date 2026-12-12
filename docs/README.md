# LabKit Workbench

```labkit-page
id: home
type: landing
audience: new-user
summary: Download LabKit and find a desktop App that can open your experimental data and export results.
```

LabKit Workbench brings together 25 open-source desktop Apps for laboratory measurement, analysis, and visualization. Record instrument readings, analyze signals and images, and export plots and tables.

- [Browse Apps](use/apps/README.md)
- [Download for MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/labkit_launcher.m)
- [Download without MATLAB](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/latest/download/LabKit-Python-Launcher.zip)

Use Base MATLAB R2022b or later, or run supported Apps through the Python Launcher. Both launchers need internet for first setup. Check the catalog for Apps that require separate Python packages. [Installation and platform requirements](use/README.md#with-one-launcher)

## Find an App for Your Data

- [Compare impedance scans](use/apps/electrochemistry/eis/README.md) Open Gamry EIS `.DTA` files and export Nyquist and Bode data from EIS.
- [Measure ECG signal quality](use/apps/wearable/ecg-print/README.md) Detect R peaks and measure per-beat signal-to-noise ratio in ECG Print.
- [Measure temperatures in images](use/apps/image-measurement/flir-thermal/README.md) Open FLIR radiometric images and export temperature data or rendered images.
- [Analyze mechanical tests](use/apps/force-gauges/mark10-monitor/README.md) Replay Mark-10 force and travel recordings to estimate stiffness or modulus.
- [Inspect strain fields](use/apps/dic/dic-postprocess/README.md) Overlay Ncorr strain data on a reference image and export summary measurements.
- [Analyze gait](use/apps/gait/gait-analysis/README.md) Convert tracked landmarks into step measurements and summary tables.

[Browse the full App catalog](use/apps/README.md) for screenshots, supported inputs, outputs, and runtime options.

## Use the Same Methods in Your Own Work

- [Analyze data in MATLAB](reference/README.md) with readers for Gamry, BIOPAC, Intan RHS, and radiometric FLIR files, or call documented App calculations without opening a window.
- [Build an App](develop/README.md) using shared controls, diagnostics, and deployment tools. You can keep the App in an [independent repository](develop/private-apps.md).
- [Follow a scientific change](develop/app-authoring/architecture.md#from-requirement-to-release) from a measurement problem through agent-assisted development, testing, and review.

See [Changes](changes/README.md) for design decisions and compatibility, or [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) for published downloads.
