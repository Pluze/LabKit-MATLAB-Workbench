# Keep ECG Print ROI exports available across targets

```labkit-change
id: CHG-20261204-ecg-print-package-exports
date: 2026-12-04
type: fix
compatibility: compatible
component: labkit_ECGPrint_app | 4.3.0 -> 4.3.1
```

## Why

A Python package has no MATLAB base workspace. The App already provides a file export for the same prepared ROI.

## What changed

The App declares and updates the workspace action only when the MATLAB workspace export capability is available.

## Impact

Python users can export the prepared ROI as a MAT file. MATLAB users can also export it to the workspace.

## Compatibility and limits

The prepared timetable and file export keep their existing data contracts.
