# Organize the generated Python project

```labkit-change
id: CHG-20261207-python-project-layout
date: 2026-12-07
type: refactor
compatibility: compatible
component: repository
```

## Why

Generated App modules, shared runtime modules, and environment files occupied the same folder. This made it difficult to identify which files belonged to a selected App and which were shared across the archive.

## What changed

The Python project groups each App's compiled module, declaration, and assets under `app/apps/`. The shared runtime lives under `app/labkit/`. The manifest points to each App's files and fingerprints the organized payload. Portable and Runtime archives retain their respective environment requirements.

## Impact

Find the selected App's generated files in its own folder. Start the archive from its root launcher and use it to verify the payload.

## Compatibility and limits

Previously generated ZIPs keep their original layout and can still use their included launchers. Scripts that read generated files can discover their locations through the manifest.

[Use LabKit](../../use/README.md)
