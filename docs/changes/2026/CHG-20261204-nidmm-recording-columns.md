# Keep NI-DMM recording displays current

```labkit-change
id: CHG-20261204-nidmm-recording-columns
date: 2026-12-04
type: fix
compatibility: compatible
component: labkit_NIDMMRecorder_app | 1.3.0 -> 1.3.1
```

## Why

The live display combined the current reading with a row of recent values. Buffered readings arrive as a column, which could interrupt the display update.

## What changed

The workbench uses the sample order to combine the latest reading and recent values when choosing display units. The recent-data table uses one row per reading regardless of the original vector orientation.

## Impact

The plot and recent-data table can continue updating when buffered readings arrive as columns.

## Compatibility and limits

Acquisition timing, display unit selection and recording file formats use the same contracts.
