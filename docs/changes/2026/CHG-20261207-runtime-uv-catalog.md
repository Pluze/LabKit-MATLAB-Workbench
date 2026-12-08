# Prepare LabKit Python from the shell

```labkit-change
id: CHG-20261207-runtime-uv-catalog
date: 2026-12-07
type: fix
compatibility: compatible
component: repository
component: labkit_launcher | 2.4.1 -> 2.4.2
```

## Why

Python setup needed an interpreter or uv before a user could start from source or a portable archive. An installed uv could run the compiler successfully while its download catalog lacked the exact interpreter for the selected Runtime profile. The build failed after all selected Apps passed the source check.

## What changed

The source checkout and Python archives share shell launchers. The first run can verify and install uv and prepare managed Python in a user-owned folder. The MATLAB Launcher reuses uv from the same location and starts the shared setup automatically when uv is missing. The shared packager checks for the exact interpreter download before preparing the Runtime. If the installed uv catalog lacks it, the packager uses the release-tested uv through its tool cache.

## Impact

On supported platforms, users can prepare the environment, build from source, and launch Python Apps without a preexisting Python environment. A Runtime archive launches with its packaged interpreter.

## Compatibility and limits

The selected Python version and dependency lock still define the archive. First-time downloads need internet access. Linux graphical Apps still use the host Qt libraries, and Runtime archives retain their platform and App restrictions.

[Use LabKit](../../use/README.md)
