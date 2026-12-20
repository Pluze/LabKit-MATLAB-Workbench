# Check Change coverage beyond versioned components

```labkit-change
id: CHG-20261219-change-coverage
date: 2026-12-19
type: docs
compatibility: compatible
component: repository
```

## Why

A tool can start accepting a new input or change the evidence required to publish an artifact without changing an App, facade or Launcher version. A version-only inventory can leave that decision invisible to future maintainers.

## What changed

The PR inventory identifies areas outside version checks and distinguishes new Change records, edited descriptions, component corrections and deletions. The documentation build follows recorded versions from first introduction and rejects duplicate or disconnected transitions. Reviewers map each independent change in behavior or procedure to its rationale and explain exclusions. The [documentation guide](../../develop/documentation.md#structured-changes) shows how to record a repository decision without inventing a version.

## Impact

Maintainers can follow a change in a build, validation or release contract from the Changes index. A shared App and runtime decision can still be described once.

## Compatibility and limits

The inventory highlights where judgment is needed. Paths cannot determine whether a change affects readers, and the presence of an unrelated record cannot establish coverage. Versioned components retain their existing checks.
