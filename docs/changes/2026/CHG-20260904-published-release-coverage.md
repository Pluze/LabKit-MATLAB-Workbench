# Check release notes across the full published interval

```labkit-change
id: CHG-20260904-published-release-coverage
date: 2026-09-04
type: docs
compatibility: compatible
component: repository
```

## Why

The last merged pull request can represent only a fraction of a release. An intervening tag can also refer to a build that was never published.

## What changed

Release preparation starts from the previous published release, verifies the tag relationship and reconciles the complete interval with component versions, Changes and manuals. After publication or editing, the maintainer reads back the notes and assets against that inventory.

## Impact

Users can find additions, fixes and required upgrade steps even when several deliveries were combined in one release.

## Compatibility and limits

Internal work remains in the delivery evidence. This procedure does not publish a release automatically or turn every commit into a release note.
