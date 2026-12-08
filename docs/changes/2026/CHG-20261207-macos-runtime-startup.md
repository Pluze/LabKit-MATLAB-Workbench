# Open and package Python Apps from the desktop

```labkit-change
id: CHG-20261207-macos-runtime-startup
date: 2026-12-07
type: fix
compatibility: compatible
component: labkit_launcher | 2.4.2 -> 2.4.3
```

## Why

An extraction tool can add a quarantine marker to the ad-hoc Python executable inside a locally built Runtime ZIP. The ZIP could verify correctly yet stop at startup. Python source packaging also used a terminal menu.

## What changed

The macOS Runtime ZIP includes the locked project metadata used by the portable build. The same launcher starts with managed Python when macOS quarantines the embedded interpreter. Python archives include desktop entries for macOS and Windows. The source launcher now has an App list and archive controls. The MATLAB Launcher lets users choose the Python ZIP save folder before building.

## Impact

Users can open an archive or package their App selection using the desktop controls. The managed environment is reused on later launches.

## Compatibility and limits

The launcher leaves macOS security settings and quarantine markers intact. The embedded interpreter still supports offline startup where macOS permits it. Preparing the fallback for the first time can require internet access. Existing archives keep the behavior of the Launcher shipped inside them.

[Use LabKit](../../use/README.md)
