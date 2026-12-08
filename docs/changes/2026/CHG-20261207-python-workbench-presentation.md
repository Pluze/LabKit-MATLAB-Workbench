# Align the Python workbench with the native LabKit presentation

```labkit-change
id: CHG-20261207-python-workbench-presentation
date: 2026-12-07
type: fix
compatibility: compatible
component: repository
```

## Why

The Qt default theme and content-weighted splitter could make a Python App look dark and squeeze its sidebar. Qt tabs also represented navigation differently from the native workbench.

## What changed

The compiler reads the native light palette and sizing policy. The Qt workbench uses them for the product header, sidebar, workspace navigation, scrollable sections, and control sizing. Single-file panels and slidable numeric controls expose the native selection and precision-entry actions.

## Impact

Newly built Python Apps share LabKit's light appearance and use the same layout definitions and App callbacks as MATLAB.

## Compatibility and limits

Archives carry their own renderer and must be rebuilt to use renderer changes. Qt and MATLAB draw their native controls and dialogs using different platform implementations.

[Use LabKit](../../use/README.md)
