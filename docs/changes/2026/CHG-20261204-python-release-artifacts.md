# Build and verify LabKit Python release archives

```labkit-change
id: CHG-20261204-python-release-artifacts
date: 2026-12-04
type: feat
compatibility: compatible
component: repository
```

## Why

Python delivery needs the App selection, scientific code, dependency lock, and packaged artifacts to come from the same LabKit revision. A uv-managed source ZIP serves users who can initialize an environment. A host-matched embedded ZIP serves users who need to start with the interpreter and dependencies already present.

Codec and device probes informed the release boundary. A platform encoder probe demonstrated a workflow but still loaded the locked FFmpeg binaries. A relinked codec prototype established that a staged payload could relocate on a tested platform, while it left cross-platform distribution unresolved. Release admission therefore follows the verified combination of App, archive form, dependencies, and platform.

## What changed

The same build core handles direct CLI selection, MATLAB Launcher requests, CI, and release construction. Verified release selections come from the workflow catalog. Four native jobs build and exercise the macOS ARM64, Linux ARM64, Linux x86-64, and Windows x64 runtime ZIPs. The release path also checks the source ZIP, relinks the expected release code, and checks source provenance, payload fingerprints, and dependency metadata before publication.

## Impact

Users start the extracted package with its shell or PowerShell launcher. The package lists only included Apps. The standard profile and the MATLAB-object profile have explicit App and dependency selections. Maintainers can rehearse the same release build from a task branch.

## Compatibility and limits

The source package can require network access on first launch. Some platforms require a C toolchain for the MATLAB-object dependency. Video Marker is distributed in the source profile because embedded PyAV would redistribute codec binaries. Device packages still have platform and driver requirements. The release catalog reflects the available workflow evidence.

[Release process](../../develop/release.md) · [Launcher packaging](../../use/apps/labkit-core/launcher/README.md)
