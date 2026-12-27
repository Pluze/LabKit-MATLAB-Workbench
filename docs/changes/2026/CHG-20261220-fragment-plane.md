# Assemble photographed puzzles, irregular pieces and paper strips

```labkit-change
id: CHG-20261220-fragment-plane
date: 2026-12-20
type: feat
compatibility: compatible
component: labkit_JigsawAuto_app | 1.0.0 -> 1.1.0
```

## Why

A shadow can fuse two pieces. Perspective can make matching edges look different. A convincing local fit can rotate an entire group incorrectly. A straight paper edge may give almost no clue about its neighbor. Users need to see what the solver measured, correct a bad join and inspect the result before export.

## What changed

- For interlocking puzzles, the App checks the tabletop boundary, lighting and spacing of repeated shapes. It uses mutually favored pairs to estimate how precisely photographed tabs match their sockets and checks for clear table around a faint piece. Missing slots can remain open.
- For photographed fragments, the solver compares plausible outlines and camera projections. It keeps alternative poses for a pair, checks neighboring placements against independent paths and fits the poses together. For straight cuts it fits the camera and face sizes together. Rows and columns can vary in size. When a fitted cell extends past a clipped image, the renderer samples the nearest edge color. The solver compares competing edge matches, texture and the cost of closing corners before discarding a layout.
- For full-length paper strips, the App estimates a common page height and compares printed strokes, cut profiles and both possible directions. It can reverse a whole run of strips. On separate rectangular chips it compares printed edges and cutting intervals. On ragged chips it checks complementary teeth against the original contours and looks for independent support around a loop.
- **Check joins** shows the evidence for a proposed contact, including ambiguous turns, a group held by one cut, and blank paper. Users can exclude a wrong pair or lock a known contact, solve again and undo the correction. Generated irregular puzzles report pixel displacement alongside the number of correct poses.
- On dense boards and strips, **Repair** highlights two pieces in place of overlapping numbers. It can preview interpolated gaps or more even paper brightness, depending on the layout. **Save PNG** exports the selected appearance. Close-ups and grading use the measured pixels.

## Impact

Use **Solve puzzle** for an interlocking board. Use **Join fragments or strips** for other cuts, including separate scans from one page. Check the detected pieces before accepting a reconstruction. A manual correction reuses the selected camera fit and cannot restore a missed outline.

## Compatibility and limits

The App keeps its image inputs and saved project format. The solver can return a different layout and may take longer on dense or ambiguous images. Camera tilt and reading direction are estimates. Separate digital pieces need consistent sampling. Blank margins, missing material, damaged teeth and repeated print can leave several groups or a plausible but wrong order. A single connected group does not establish correctness.
