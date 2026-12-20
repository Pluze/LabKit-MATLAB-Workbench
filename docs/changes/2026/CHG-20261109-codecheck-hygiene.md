# Include repository hygiene in Codecheck

```labkit-change
id: CHG-20261109-codecheck-hygiene
date: 2026-11-09
type: chore
compatibility: compatible
component: repository
```

## Why

A clean MATLAB analysis could leave repository text problems or an unreviewed runtime call for a separate check to discover.

## What changed

Codecheck reports repository text findings and source boundary violations alongside MATLAB analysis and compatibility findings. Its clean mode also fails on hygiene findings.

## Impact

Maintainers can locate an offending file, line and category from the [Codecheck report](../../develop/tools/codecheck.md) before integration.

## Compatibility and limits

The checks examine source and text. Clean runtime execution and scientific tests remain necessary.
