# Compare recorded history with current component versions

```labkit-change
id: CHG-20261220-change-inventory
date: 2026-12-20
type: fix
compatibility: compatible
component: repository
```

## Why

A continuous history can still stop before the installed version. A component with no entries has no broken links to reveal its absence.

## What changed

The documentation build compares the [recorded transitions](../../develop/documentation.md#structured-changes) with the public App catalog, facade metadata and Launcher metadata. It also checks component names on decisions without a transition.

## Impact

Maintainers can detect missing histories, stale endpoints and misspelled owners before publishing the index.

## Compatibility and limits

Retired components retain their histories. Reviewers still assess whether tool and workflow changes have sufficient rationale and whether a record describes the decision accurately.
