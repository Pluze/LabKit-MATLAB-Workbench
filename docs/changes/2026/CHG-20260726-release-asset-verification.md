# Verify the uploaded Launcher against the tagged file

```labkit-change
id: CHG-20260726-release-asset-verification
date: 2026-07-26
type: ci
compatibility: compatible
component: repository
```

## Why

Building a Launcher from the intended tag identifies the local file. It leaves open whether GitHub received the same bytes.

## What changed

The release workflow compared the uploaded Launcher’s SHA-256 digest and byte count with the prepared artifact and failed validation on a mismatch.

## Impact

Maintainers could detect an incorrect upload before treating the release asset as verified.

## Compatibility and limits

The comparison establishes file identity only. Launch behavior and compatibility still require their own checks. See the [release procedure](../../develop/release.md).
