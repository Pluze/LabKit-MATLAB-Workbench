# Hand checked Apps to the Python builder

```labkit-change
id: CHG-20261204-python-package-requests
date: 2026-12-04
type: feat
compatibility: compatible
component: labkit_launcher | 2.2.0 -> 2.3.0
```

## Why

The Launcher already selects Apps for source packaging. The Python compiler can use the same selection while running independently from the MATLAB process.

## What changed

Package Checked offers Python source and Python with Runtime alongside the MATLAB target. The Python choices save a temporary request and display a command that includes its path.

## Impact

Copy the command from the Launcher into a terminal open at the checkout. Add `--check-source` to check the selection before writing the archive.

## Compatibility and limits

The MATLAB packaging target retains its existing workflow. The Python builder checks App compatibility and needs uv for environment preparation.
