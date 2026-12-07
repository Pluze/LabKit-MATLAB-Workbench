# Unify LabKit distribution around two Launchers

```labkit-change
id: CHG-20261207-unified-distribution
date: 2026-12-07
type: feat
compatibility: compatible
component: labkit_launcher | 2.3.1 -> 2.4.0
```

## Why

A checkout and a downloaded package exposed different entry points, and a formal release could omit its Python build. Users need to enter the same workflow from the distribution they have.

## What changed

The project and official releases expose MATLAB and Python Launchers. The Python Launcher detects a complete source tree or compiled archive, reuses a matching local build, and can download a verified prebuilt release when used as a standalone file. The MATLAB Launcher submits its checked Apps to the same locked Python packager and displays the result. Native MATLAB updates and repairs retain a complete recovery copy of the previous installation.

## Impact

Start from the root of a checkout or extracted package. The Python Launcher can build one or more compatible Apps, and official releases supply a prebuilt Python archive for users who only need to run those Apps.

## Compatibility and limits

MATLAB remains the source of scientific Apps. Portable Python archives prepare locked dependencies on first use. Embedded Runtime archives use the platform recorded in their manifest.

[Start LabKit](../../use/README.md)
