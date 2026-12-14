# Preserve complete App workflows in Python packages

```labkit-change
id: CHG-20261214-compiled-design-workflow
date: 2026-12-14
type: feat
compatibility: compatible
component: labkit_ECGPrint_app | 4.4.0 -> 4.5.0
component: labkit_IontophoresisDesign_app | 1.0.0 -> 1.1.0
```

## Why

An area estimate cannot answer how electrode shape and spacing change branch currents, spatial fields or collection estimates. Hiding a result export also makes workflow coverage misleading. The packaged workflow needs the same scientific source and actions as MATLAB.

## What changed

The compiler links the full workbench. Shared runtime support covers polygon operations, graph components, sparse systems, iterative solvers, background results and interactive plots. The DXF template travels with the source assets. The linker reads the launch adapter from the MATLAB entrypoint and checks both branches of capability tests.

## Impact

The Python package opens the linked design pages. Users can import and export DXF layouts, edit contacts, solve the model and inspect spatial and time-dependent results. The separate area calculator has been removed. In [ECG Print](../../use/apps/wearable/ecg-print/README.md), Export ROI variable places the timetable in the MATLAB base workspace or saves the same named variable in a Python-selected MAT file.

## Compatibility and limits

Existing packages must be rebuilt to obtain the new workflow. The solver and scientific assumptions are unchanged. Numerical rounding and polygon ordering can vary. Synthetic comparisons do not validate the physiological model. See the [App manual](../../use/apps/wearable/iontophoresis-design/README.md).
