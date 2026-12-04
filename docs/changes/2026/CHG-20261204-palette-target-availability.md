# Offer color palettes supported by each runtime

```labkit-change
id: CHG-20261204-palette-target-availability
date: 2026-12-04
type: fix
compatibility: compatible
component: labkit.thermal | 1.1.4 -> 1.1.5
component: labkit_FLIRThermal_app | 1.9.0 -> 1.9.1
component: labkit_FigureStudio_app | 0.12.0 -> 0.12.1
```

## Why

FLIR Thermal and Figure Studio offered a MATLAB palette whose color table is unavailable to the Python deployment target.

## What changed

The Apps expose the native Parula choice when available. The Python target offers the supported choices and preserves explicit RGB color tables imported from supported figures.

## Impact

Both Apps can be compiled for Python. MATLAB workflows retain their original color choices and radiometric temperature calculations.

## Compatibility and limits

Python packages cannot select Parula by name. For FLIR project state with that selection, select a supported palette in MATLAB before transferring the state.
