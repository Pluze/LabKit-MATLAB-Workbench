# Clarify documentation entry paths

```labkit-change
id: CHG-20261207-documentation-entry-paths
date: 2026-12-07
type: docs
compatibility: compatible
component: repository
```

## Why

The README and documentation home repeated launch instructions, and they made the same assumptions about the assets of different release tags. Search and navigation also needed clearer keyboard interaction and smaller-screen layouts.

## What changed

The README describes the product and root entry points. Documentation Home routes readers by how they obtained LabKit and what they want to do next. The Use guide owns the detailed startup paths and points to the assets published for each tag. The site improves keyboard search, gives current documentation priority in general searches, and validates App illustration paths.

## Impact

Readers can find the startup path for an existing archive, check availability before downloading a Launcher, or follow the documentation from a workflow to its current manual and API.

## Compatibility and limits

Existing manual and reference routes remain available. Release downloads still depend on the selected tag. The illustrated EIS example uses synthetic inputs.

[Documentation Home](../../README.md) · [Use LabKit](../../use/README.md)
