# LabKit Documentation

```labkit-page
id: home
type: landing
audience: new-user
summary: Start the research workbench, choose an App for your data, use LabKit libraries, or develop an App.
```

Use LabKit to review laboratory data, measure and visualize results, or build your own workflow. Run native Apps in MATLAB, use generated Python Apps for supported workflows, or call the public MATLAB libraries from your scripts.

## Start LabKit

- **From a checkout** — Open its root in MATLAB and run `labkit_launcher`, or run `python3 launcher.py` (`py -3 launcher.py` on Windows). [Source startup](use/README.md#from-a-checkout)
- **With one Launcher** — Use the MATLAB Launcher from the release assets. Use the standalone Python Launcher when that release supplies the matching Python Build ZIP. [Launcher downloads](use/README.md#with-one-launcher)
- **From a ZIP** — Extract it and start in the extracted root. A Python Runtime ZIP provides a platform script and includes Python. [Archive startup](use/README.md#from-an-archive)

![The EIS App displays Nyquist, impedance magnitude, and phase plots for a synthetic scan.](../tools/docs/assets/eis-workbench.webp)

## Find a Scientific Workflow

- **Electrochemistry** — Review impedance spectra, stimulation charge, and other electrochemical measurements. [Electrochemistry Apps](use/apps/electrochemistry/README.md)
- **Images and digital image correlation** — Prepare image sequences, make measurements, or analyze tracked motion. [Image measurement](use/apps/image-measurement/README.md) · [Digital image correlation](use/apps/dic/README.md)
- **Biosignals and movement** — Review ECG or EMG, inspect neural recordings, or analyze gait. [Wearable signals](use/apps/wearable/README.md) · [Neurophysiology](use/apps/neurophysiology/README.md) · [Gait](use/apps/gait/README.md)

Browse the [App catalog](use/apps/README.md) for all workflows and their input formats, numerical methods, exports, and operating limits.

## Script, Build, and Maintain

- **Use LabKit functions** — Look up inputs, units, defaults, outputs, and examples for public MATLAB APIs. [API reference](reference/README.md)
- **Develop an App** — Build on the App SDK and check which parts of the MATLAB source can run on the Python target. [App development](develop/app-authoring/app-development.md) · [Python deployment](develop/app-authoring/python-deployment.md)
- **Contribute or trace a change** — Use the development guides for testing and release work. Follow Changes for the rationale behind current behavior and Releases for the tags and assets users can download. [Develop LabKit](develop/README.md) · [Changes](changes/README.md) · [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases)

Use the search box to find an App, function, or task. The [documentation map](map/index.html) lists all current guides and indexes.
