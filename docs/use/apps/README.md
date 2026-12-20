# LabKit Apps

```labkit-page
id: apps
type: landing
audience: app-user
summary: Choose a LabKit app by the laboratory result you need, then use its manual for supported inputs, workflow, calculations, outputs, and recovery.
```

Choose an App by its input and result, or [browse by family](#browse-by-family). Open the guide for the full screenshot, scientific methods, operating limits, and export steps. The screenshots show the MATLAB interfaces with synthetic inputs. NI-DMM Recorder uses simulated readings.

[Get a Launcher](../README.md#with-one-launcher) for MATLAB or Python. The [v9.1.0 Python build](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases/tag/v9.1.0) includes 22 Apps. Apps marked **separate package** require a [custom Python archive](../README.md#package-python-apps) for that runtime. Instrument and driver requirements still apply.

## Choose An App

| Task | App | Input | Principal output | Runtime |
| --- | --- | --- | --- | --- |
| Prepare image pairs for an external DIC solver | [DIC Preprocess](dic/dic-preprocess/README.md) | Reference and moving images | Aligned images, crops, mask | MATLAB · Python |
| Render and summarize Ncorr strain results | [DIC Postprocess](dic/dic-postprocess/README.md) | Ncorr MAT, reference image, mask | Strain overlays and summary CSV | MATLAB · Python |
| Overlay chrono voltage and current traces | [Chrono Overlay](electrochemistry/chrono-overlay/README.md) | Chrono DTA | Plot and CSV | MATLAB · Python |
| Measure charge-injection capacity | [CIC](electrochemistry/cic/README.md) | Chrono DTA | CIC result table and CSV | MATLAB · Python |
| Compare cyclic and time-domain CSC | [CSC](electrochemistry/csc/README.md) | CV/CT DTA | Per-cycle CSC and CV data | MATLAB · Python |
| Inspect impedance curves | [EIS](electrochemistry/eis/README.md) | EIS DTA | Nyquist/Bode plots and CSV | MATLAB · Python |
| Estimate voltage-transient resistance | [VT Resistance](electrochemistry/vt-resistance/README.md) | Chrono DTA | Resistance table and CSV | MATLAB · Python |
| Record NI-DMM voltage, current, resistance, or diode measurements | [NI-DMM Recorder](electrical-measurement/ni-dmm-recorder/README.md) | NI USB-4065 on 64-bit Windows with NI drivers | UTC-aligned CSV and complete MAT recording | MATLAB · Python (separate package, live acquisition unverified) |
| Convert tracked points into gait metrics | [Gait Analysis](gait/gait-analysis/README.md) | Current Video Marker archive MAT | Frame, step, coordinate, and summary tables | MATLAB · Python |
| Monitor, record, replay, and fit Mark-10 force/travel data | [Mark-10 Monitor](force-gauges/mark10-monitor/README.md) | ESM303 + Series 5, CSV, LOG, or MAT | Live plots, recordings, branch stiffness, and modulus CSV | MATLAB · Python (separate package) |
| Compare image intensity inside reusable regions | [ROI Analyzer](image-measurement/roi-analyzer/README.md) | Scalar or RGB images | ROI statistics, project MAT, parameter JSON, and CSV | MATLAB · Python |
| Crop image batches at repeatable geometry | [Batch Image Crop](image-measurement/batch-crop/README.md) | Image files | Same-size crops and manifest | MATLAB · Python |
| Measure curve radius, curvature, and length | [Curvature Measurement](image-measurement/curvature/README.md) | Image | Overlay and measurement CSV | MATLAB · Python |
| Decode and measure radiometric images | [FLIR Thermal](image-measurement/flir-thermal/README.md) | FLIR radiometric image | Temperature data, measurements, rendered image | MATLAB · Python |
| Fuse focal planes | [Focus Stack](image-measurement/focus-stack/README.md) | Aligned image stack | Fused image and focus map | MATLAB · Python (separate package, near-tie results may differ) |
| Apply a repeatable enhancement pipeline | [Image Enhance](image-measurement/image-enhance/README.md) | Image files | Enhanced images and manifest | MATLAB · Python |
| Match appearance to a reference image | [Image Match](image-measurement/image-match/README.md) | Source and reference images | Matched images and manifest | MATLAB · Python |
| Assemble puzzle pieces and inspect disputed joins | [Jigsaw Auto](image-measurement/jigsaw-auto/README.md) | Photos, cutouts or a complete image | Assembled PNG and join evidence | MATLAB · Python (separate package) |
| Annotate ordered landmarks across video | [Video Marker](image-measurement/video-marker/README.md) | Video | Project MAT and coordinate CSV | MATLAB · Python |
| Restyle figures and export visible plot data | [Figure Studio](labkit-core/figure-studio/README.md) | FIG or popout axes | Styled figure and plot data | MATLAB · Python |
| Inspect RHS recordings and define channels | [RHS Preview](neurophysiology/rhs-preview/README.md) | RHS file or folder | Preview, protocol JSON, filter record | MATLAB · Python |
| Detect trains and measure neural responses | [Nerve Response Analysis](neurophysiology/nerve-response-analysis/README.md) | Filter record and protocol JSON | Analysis JSON and CAP metrics | MATLAB · Python |
| Review aligned responses and statistics | [Response Review and Stats](neurophysiology/response-review-stats/README.md) | Analysis JSON or segment CSV | Metrics CSV and summary | MATLAB · Python |
| Compare Raman spectra and measure peaks | [Raman](spectroscopy/raman/README.md) | SPA, SPG, delimited text or workbook | Baseline, overlays, bands and peaks CSV | MATLAB (source) |
| Compare groups with a reference using t-tests | [T-Test Wizard](statistics/ttest-wizard/README.md) | CSV, TSV, workbook, or entered values | Results, CSVs, and mean/SD or box plot | MATLAB · Python |
| Compare electrode layouts and sweat inlet positions | [Iontophoresis Design](wearable/iontophoresis-design/README.md) | DXF or drawn contacts | Electric fields, branch currents and estimated inlet flow | MATLAB · Python |
| Inspect ECG and measure per-beat SNR | [ECG Print](wearable/ecg-print/README.md) | BIOPAC ACQ, MAT, or delimited table | Per-beat measurements, ROI timetable, and waveform image | MATLAB · Python |
| Mark EMG baseline and activity and inspect SNR and spectral content | [EMG Review](wearable/emg-review/README.md) | BIOPAC ACQ, MAT, or delimited table | Paired RMS and SNR, PSD, spectrogram, and metrics CSV | MATLAB · Python |

## Browse By Family

- [DIC](dic/README.md) - preparation and postprocessing around a DIC solver.
- [Electrochemistry](electrochemistry/README.md) - DTA-based chrono, CV/CT, impedance, charge, and resistance workflows.
- [Electrical Measurement](electrical-measurement/README.md) - direct electrical-instrument recording and synchronized exports.
- [Gait](gait/README.md) - pose-coordinate analysis and gait metrics.
- [Force Gauges](force-gauges/README.md) - force/travel monitoring, recording, safe gauge setup, replay, and specimen analysis.
- [Image Measurement](image-measurement/README.md) - calibrated image, thermal, annotation, crop, fusion, and appearance workflows.
- [LabKit Core](labkit-core/README.md) - the launcher and general MATLAB graphics tools.
- [Neurophysiology](neurophysiology/README.md) - RHS inspection, response analysis, and review.
- [Spectroscopy](spectroscopy/README.md) - Raman baseline correction and peak comparison.
- [Statistics](statistics/README.md) - explicit first-versus-each t-tests and result-based group plotting.
- [Wearable](wearable/README.md) - wearable biosignal workflows.

## Work in an App

Use the buttons in the left pane to switch workflow steps. Choose a result with the buttons below the App title. The buttons wrap onto additional rows in a narrow workspace. The **LabKit ▾** button opens plot-copy and session diagnostics tools.

## Start an App

Open `labkit_launcher`, select one App, and choose **Open Selected App**. Choose **Open App Guide** when you want the selected App's manual online or from a generated local copy.

In the Python Launcher, select an App and choose **Open App**. Use `--list` to see availability for that installation or archive. Use the same App manual for the scientific workflow and check its environment notes for target-specific file or device limits. [Python startup and requirements](../README.md)

Source-checkout users can also call an app command after adding LabKit to the MATLAB path:

```matlab
labkit_launcher
% Or, after repository path setup:
labkit_CIC_app
```

See [Use LabKit](../README.md) for installation, updating, version selection, and source-checkout setup. The [LabKit Launcher manual](labkit-core/launcher/README.md) documents its complete interactive and programmatic surface.

## Common App Behavior

Open **LabKit ▾ > Diagnostics** for the session log and optional TRACE capture. Session logs are retained under `artifacts/logs/sessions/`. Apps that support saving work provide their own save and open controls.

Keep inputs and exported results outside the replaceable LabKit runtime folder. Inputs are preserved unless the App guide explicitly describes an in-place operation.

## Programmatic Use

Important scientific and deterministic app operations can be called without opening the GUI. Each app page identifies its supported app-owned functions and links them to the generated [API Reference](../../reference/README.md). Reusable file parsers and generic processing functions live in the public `labkit.*` libraries.

MATLAB must be able to see both the repository root and the owning app root. The launcher prepares these paths automatically. In a source checkout, add them explicitly before calling an app package:

```matlab
repoRoot = "/path/to/LabKit-MATLAB-Workbench";
addpath(repoRoot)
addpath(fullfile(repoRoot, "apps", "electrochem", "cic"))

help cic.analysisRun.computeCIC
```

For another app, replace the final app path with the directory that directly contains its `+package` folder. Do not add every repository subfolder with `genpath`; app roots are independent and may contain same-named private or development files that should not become global MATLAB commands.
