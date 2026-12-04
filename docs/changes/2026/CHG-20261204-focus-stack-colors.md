# Use portable colors for Focus Stack maps

```labkit-change
id: CHG-20261204-focus-stack-colors
date: 2026-12-04
type: fix
compatibility: compatible
component: labkit_FocusStack_app | 1.11.0 -> 1.11.1
```

## Why

The maps need a common color scale for targets that run independently of MATLAB. Turbo is available in both target environments.

## What changed

The focus-index preview and PNG and the confidence preview use Turbo.

## Impact

Colors differ from earlier Focus Stack versions. Compare maps using the same color scale when assembling figures.

## Compatibility and limits

Focus-index values, confidence scores, fused data and the summary CSV retain their existing meanings and formats.
