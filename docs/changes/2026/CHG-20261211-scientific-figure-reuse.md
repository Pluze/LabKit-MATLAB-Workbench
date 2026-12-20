# Keep scientific figure revisions tied to the data and editable project

```labkit-change
id: CHG-20261211-scientific-figure-reuse
date: 2026-12-11
type: docs
compatibility: compatible
component: repository
```

## Why

Rebuilding an existing panel from its exported image can lose the data selection, measurement units and comparison conventions that gave the plot meaning.

## What changed

Figure preparation starts with the source data, the experimental unit and the intended comparison. For revisions, maintainers locate the matching panel and reuse its editable project or generator when it can express the requested change.

## Impact

Readers can compare revised figures with the rest of a report while authors retain a reproducible path from the data to the export.

## Compatibility and limits

When a project is missing or cannot express the comparison, the author identifies the limitation and checks the replacement against the closest reference. Visual agreement alone cannot establish scientific validity.
