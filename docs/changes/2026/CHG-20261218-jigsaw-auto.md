# Assemble tiles and review questionable joins

```labkit-change
id: CHG-20261218-jigsaw-auto
date: 2026-12-18
type: feat
compatibility: compatible
component: labkit_JigsawAuto_app | new -> 1.0.0
```

## Why

A plausible local match can put the wrong pieces together. Users need a way to question it and inspect a revised board.

## What changed

Jigsaw Auto compares tabletop foreground masks, searches rectangular layouts and checks isolated neighbor swaps against reciprocal edge matches. Users can exclude a wrong pair on complete boards with contact measurements.

## Impact

Users can try a generated puzzle, inspect seam scores and rerun the search with corrections.

## Compatibility and limits

The correction search needs a complete rectangle and retains a limited set of partial boards. A low score cannot certify a solution.
