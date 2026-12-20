# Verify owning manuals and version evidence against committed trees

```labkit-change
id: CHG-20261216-integration-contract-evidence
date: 2026-12-16
type: ci
compatibility: compatible
component: repository
```

## Why

Version metadata can be present while its current manual is missing, ambiguous or unchanged. A working directory can also differ from the tree a pull request proposes.

## What changed

The integration inventory and repository policy resolve source ownership, version metadata and manuals from Git trees. They inspect both sides of a path move and require a corresponding manual update for a version transition.

## Impact

Reviewers can identify missing documentation or inconsistent metadata before a versioned component reaches main.

## Compatibility and limits

The contract package has no independent product version. An automated version check cannot identify every change to developer tooling or establish that a manual explains the new behavior.
