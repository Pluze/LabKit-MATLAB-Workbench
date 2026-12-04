# Carry the Mark-10 monitoring workflow into Python packages

```labkit-change
id: CHG-20261204-mark10-package-transport
date: 2026-12-04
type: fix
compatibility: compatible
component: labkit.mark10 | 1.1.0 -> 1.1.1
component: labkit_Mark10Monitor_app | 2.4.0 -> 2.4.1
```

## Why

The target needs the same owned serial sampling and analysis callbacks to build the recording and replay workflow.

## What changed

The facade removed unused internal line callbacks from its serial adapter. The App uses the workbench callback argument order when invalidating derived analysis state.

## Impact

The Python package can run recording and MAT replay through the shared transport and workbench.

## Compatibility and limits

Public facade calls and recording formats retain their existing contracts. Packaged serial behavior has been checked with a simulated device on macOS ARM64.
