# Keep Launcher packaging controls in the catalog header

```labkit-change
id: CHG-20261207-launcher-packaging-header
date: 2026-12-07
type: fix
compatibility: compatible
component: labkit_launcher | 2.3.0 -> 2.3.1
```

## Why

MATLAB grid auto-placement could move a packaging control to a second row in the catalog header. That row compressed the target selector and button until their labels were clipped.

## What changed

The catalog count, package target selector, and packaging button have explicit positions in the same row as **Applications**. The sidebar reserves room for the primary launch label at narrow widths.

## Impact

After checking an App in the catalog, the target and **Package Checked** appear beside each other in the header.

## Compatibility and limits

The three packaging choices and the build request format retain their existing behavior.

[Launcher guide](../../use/apps/labkit-core/launcher/README.md)
