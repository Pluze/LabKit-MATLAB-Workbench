# Organize extracted Python archives

```labkit-change
id: CHG-20261207-python-bundle-layout
date: 2026-12-07
type: fix
compatibility: compatible
component: repository
```

## Why

Generated modules, dependency files, and launchers shared the archive's root folder. Quarantined embedded Python could also be terminated before it could report an error on macOS.

## What changed

New archives group modules, dependencies, license files, and the optional Runtime in `app/`. The root contains the launchers, README, and manifest. The macOS Launcher reports when quarantine blocks the ad hoc signed interpreter. The declaration evaluator reuses the existing NaN array constructor for App-local helpers.

## Impact

Launch from the extracted root. When macOS blocks a locally generated Runtime ZIP, use the portable form of the same App selection.

## Compatibility and limits

Previously built archives keep their original layout. The standalone Python Launcher can still open them. macOS Runtime ZIPs that need public distribution require macOS signing and notarization.

[Use LabKit](../../use/README.md)
