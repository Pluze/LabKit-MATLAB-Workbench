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

Jigsaw Auto compares tabletop foreground masks, searches rectangular layouts and checks neighbor swaps and four-piece loops against reciprocal edge matches. Fine texture helps distinguish low-contrast outlines. Users can require or exclude neighboring pairs on complete boards with contact measurements. A projected area model accounts for tilt. A separate contour search places irregular cutouts without a grid and compensates for modest scale differences.

## Impact

Users can generate a scored puzzle from an image, inspect edge ranks and disputed outlines, rerun the search with corrections and rotate the exported image.

## Compatibility and limits

The correction search needs a complete rectangle and retains a limited set of partial boards. The automatic orientation cue needs a distinct sky and ground. A low score cannot certify a solution.
