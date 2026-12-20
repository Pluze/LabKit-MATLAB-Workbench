# Identify the inputs behind a preview or export

```labkit-change
id: CHG-20260623-image-task-inputs
date: 2026-06-23
type: refactor
compatibility: compatible
component: repository
```

## Why

Image controls can change after a preview or calculation. A result that still exists in memory can describe an earlier crop, input file or set of processing options.

## What changed

Batch Image Crop, Focus Stack, Image Enhance and Image Match captured the inputs to a processing step separately from live controls. Each App defined which changes invalidated its prepared result or last successful export.

## Impact

The Apps could reuse completed work when the relevant inputs matched and distinguish a new task from a repeated action.

## Compatibility and limits

Each workflow owned its comparison. A matching preview alone did not establish that an output file existed or that export succeeded.
