# Jigsaw Auto

```labkit-page
id: app-jigsaw-auto
type: landing
audience: app-user
summary: Assemble photographed puzzle pieces, inspect neighboring cuts and reject a wrong pair.
```

Open **Jigsaw Auto** in Image Measurement, or call `labkit_JigsawAuto_app` with the App and SDK on the MATLAB path. Use Base MATLAB with LabKit App SDK 3.11 or later in the 3.x series and LabKit Image 2.x.

![Jigsaw Auto showing a selected seam between two synthetic tiles and the corresponding color strips](../../../../../tools/docs/assets/jigsaw-auto-workbench.webp)

## Try a first board

Choose **Try six tiles**, then **Check joins**. Follow the yellow seam between two numbered tiles. The detail below the board shows the original pixels across that seam. Check that colors continue smoothly. Choose **Pieces** to see the two rotated cutouts, then return to **Board**. Choose a seam on the board or use **Previous** and **Next**.

## Assemble photographs

1. Use **Add photos** to load photographs or scans of one puzzle. Start with one overhead RGB photo. Spread the pieces apart, keep the whole outline of each piece visible and use a contrasting table. JPEG, BMP, TIFF and PNG are listed in the chooser.
2. Optionally use **Choose artwork** to add a tightly cropped image of the completed puzzle. Reference guidance needs enough consistent matches. Check the evidence message to see if the reference was accepted.
3. Choose **Solve puzzle**. The solver estimates the grid and orientation. In **Check joins**, choose **Mask** to inspect the first photograph’s detected foreground and **Pieces** to compare two aligned cuts. Return to **Board** to choose a different seam. If pieces have merged, remove glare, increase spacing and photograph them again.
4. Open **Repair**. On a complete photo board without reference artwork, the App may turn a broad blue sky above darker green or warm ground. Check the reported turn. Water and artwork can mislead this cue. Choose **Rotate left 90°** until the image is upright. Inspect any discontinuity before choosing **Blend seams**. Blending changes display and export pixels only. **Restore cuts** reveals the original assembly. **Save PNG** exports the current image without selection markers.

Before solving, compare pieces near the camera with pieces on the far side of the table. If they look noticeably different in size, center the camera over the puzzle and keep it parallel to the table. Use diffuse light and a plain, matte background. A steep angle can hide edges and distort the grid even when every piece is inside the frame. If the mask misses pieces, retake the photo before rejecting individual joins.

To supply local paths programmatically, pass `jigsaw_auto.initialData(files)` or `jigsaw_auto.initialData(files,reference)` as the entry point's `InitialInput`. Use only images you can process and export locally. Corrections remain in memory.

## Read the evidence

First check that the foreground separates every piece. The detector compares the table color, lighting, shadows and fine texture. A shadow can connect two printed regions on pale paper. A wide band of light can hide dark fragments on a mat. The App can reconsider those outlines before fitting the grid. Compare the **Mask** with the photo when the detected count or board shape looks wrong.

The App aligns the pieces, compares facing cuts and tests whether other contacts around a loop support each join. It checks the spacing and outside edges of a proposed board. A good fit across a single edge can still leave a gap, rotate a block or produce the wrong number of rows. On a straight-cut board, the estimated cell can extend past the photographed edge of a clipped piece. The preview and PNG repeat the nearest available edge color there. Check the original photograph before relying on fine detail at that edge.

A lower contact cost indicates closer agreement within a scoring model. **Mutual first choice** means each edge uniquely ranked the other first. The two ranks below the board count how many alternatives cost less on each side, plus one. Two ranks of one can include ties. Repeated patterns, poor segmentation and distorted edges can still produce convincing wrong matches. A score is not an accuracy probability.

### How to diagnose a wrong board

| What you see | What the solver checks | What to do |
| --- | --- | --- |
| Missing pieces or a fused outline | Distinct masks compete on seam residual, missing detections and clipped area. The area penalty starts above a quarter of a nominal tile to allow for tabs and sockets. | Check the outlines before changing joins. Separate touching pieces and retake the photo. |
| Correct piece count but a distorted grid | The camera model estimates how projected tile area changes across the photo. A clipped tile or a mixture of scales can bias that estimate. | Compare opposite sides of the table and use a more overhead view. |
| A plausible seam breaks the pattern elsewhere | A repeated local match can survive a mutual first-choice check. The solver also counts closed four-piece loops and compares connected regions. | Inspect the surrounding joins and require a known neighbor or exclude the suspect pair. |
| All seams look right but the picture is sideways | A whole-board rotation preserves the same contacts. A generated puzzle has an answer key for scoring after the search. | Rotate the photograph result before export. |

Search limits affect which layouts are considered. On rectified grids, dense exchanges run through 640 pieces. Larger boards use a shorter list of candidate joins for repair. At 2,048 pieces the directed edge matrix would contain over 67 million entries. The large-sheet path changes the sampled edge profiles and search strategy. These size limits control computation and have no statistical meaning. An early choice can still discard a correct layout.

## Correct a join

Select **Exclude pair and solve** only if the two pieces should never touch. The search excludes the pair in every orientation. Review the new board and the before-and-after cost at the selected position. The explanation refers to the excluded pair and counts replaced neighbor pairs across the board. The ranks under the board describe the current join. If the outline looks distorted, check **Mask** for merged pieces or missing corners. The explanation describes the measured rankings and cannot establish a unique cause. **Repair → Undo** restores one prior board. Solving again resets corrections.

To preserve a known contact, open **Repair → Pick two pieces on board**. Click each piece in turn or enter both IDs before clicking. Check the two IDs below the picture and choose **Lock and solve**. On strips and boards with more than 64 pieces, the first piece turns blue and the second turns gold. Smaller boards highlight their numbers in yellow. The pieces must share an edge. Their relative direction and rotation remain free. Repeat to add contacts. Check **Locked pairs** after each search. If contacts conflict, undo the last change or solve again.

Grid correction requires a complete board with comparable contact and rim scores. A partial board or a route without those measurements can still be inspected and exported. If the constrained search fails, the previous board remains available. Large puzzles, low contrast, similar artwork and textured backgrounds can defeat the search. Check the result independently.

## Make a puzzle from one image

Load one complete picture in **Assemble**. If you choose artwork it takes precedence over the photo list. Open **Create**, choose **Squares**, **Tabs** or **Torn** under **Cut style**, set the row and column counts from 2 to 8, enter an integer shuffle seed and choose **Shuffle, solve and grade**. The App resizes the whole image to the chosen proportions, which can change its aspect ratio. It shuffles and turns the tiles and compares colors at the cuts. A uniform or repetitive picture may have several equally plausible solutions.

For an automated run with the App on the MATLAB path, use the same operation.

```matlab
result = jigsaw_auto.assembly.challenge("picture.png",[3 4],17);
disp(result.score.summary)
imwrite(result.image,"reconstructed.png")
```

Pass an RGB or grayscale matrix in place of the filename. For squares, the solver receives the shuffled pieces and grid dimensions. The evaluator uses the original order after solving to choose a global orientation and count correct positions and poses. A pose needs both the correct piece and its rotation. `result.score.exact` requires every pose to be correct. This exercise does not test photo segmentation.

For interlocking pieces or unequal torn regions, supply a fourth argument.

```matlab
result = jigsaw_auto.assembly.challenge("picture.png",[2 3],17,"Torn");
disp(result.score.summary)
```

**Tabs** creates interlocking edges. **Torn** creates an irregular partition with junctions. Rows and columns set the number of pieces and picture proportions. The fragment solver sees only images and masks. Grading allows one common translation, rotation and scale. Centers must agree within 4.4 pixels at the generated pitch of 88 pixels. The complex rotation and scale factors must differ by at most 0.09, about five degrees at unit scale. Pieces in separate groups cannot all pass. A passing pose may still have a visible gap at the cut.

For **Tabs** and **Torn**, **px RMS** reports the root mean square displacement of all fragment pixels in the original generated picture, measured in pixels. Among the single-piece alignments with the most correct poses, grading chooses the smallest displacement. A large piece contributes more than a small one. Read `result.score.pixelRMSE` for the unrounded value. An ordinary photograph has no answer key.

## Join fragments or strips

In **Assemble**, add the pieces of one image with **Add photos**, then choose **Join fragments or strips**. Choose **Solve puzzle** for a conventional grid of interlocking pieces. For a complete picture you want to cut up, open **Create** instead.

| Input | How to prepare it | First check |
| --- | --- | --- |
| A photo of separated fragments | Use a matte background that contrasts with every piece. Leave the outer border of the photo clear. | Open **Check joins → Mask** and look for joined edges or missing tips. |
| Full-length strips | Photograph the strips side by side or load one narrow scan per file. Keep the page ends intact. | Follow a line of print through several cuts, then check the page direction. |
| Small cross-cut scraps | Keep the original scale and provide one cutout per transparent PNG. Preserve the silhouette at the original resolution. | Look at the group count. Different groups appear next to each other for inspection. |
| Unequal or irregular pieces | Show one planar face per cutout. Keep camera distance similar across separate files. | Inspect distinctive corners and check where a group meets the next one. |

### Photograph loose pieces

A shadow can connect neighboring pieces. A reflection can make part of a pale face disappear. If the mask is wrong, increase the separation or change the illumination before trying a manual repair. The detector estimates how brightness varies over a table. A second mask must have consistent sizes and shapes. Even when the number of detections is correct, a small tip can be missing or a narrow gap can be filled.

For one photo, the App can estimate a common tabletop plane from edge directions, corners, changes in apparent size and the spacing of repeated shapes. **Correction** reports the tilt applied by the solver. Zero means it kept the front view. Focal length is approximate. A slanted view, different elevations or an arrangement sorted by size can mislead this estimate. Separate files and transparent cutouts have no common camera estimate.

For a sheet cut into rectangles, include all the pieces. Rows can have different heights and columns can have different widths if each cut runs across the sheet. The App estimates the camera angle and side lengths from the photo, compares print just inside each edge and checks how the joins close around a loop. Alignments in one row constrain the next. Repeated textures can still give the wrong shape. Check both the short and long sides of the assembled picture.

For curved cuts, keep the straight shoulders beside each tab visible. Leave bare table around each piece so the solver can tell a faint shoulder from a neighboring edge. For free outlines, the App matches reversed sections of contour at several lengths, estimates how far each piece turns and moves, and checks overlap and agreement with other paths between the pieces. A row of similar cuts can slide even when local fits look good. Check the continuity of the artwork well beyond the selected pair.

### Reconstruct a page from strips

Use at least four full-length strips. For a photo, use a dark neutral mat with space between strips. Their common length helps estimate camera tilt even when widths differ. For separate scans, crop to the page ends, keep one resolution and include any unprinted strips. The strip solver needs rectangular faces at least six pixels wide, at least four times as long as the widest strip, and lengths that differ by no more than four pixels. It uses the common rows without stretching individual strips. The App reads images. Rasterize a PDF before cutting it into test pieces.

The App can turn each strip and reverse a whole run. It compares strokes across the seam and, when present, the irregular edges of a sheet on the scanner mat. Text direction can help orient the page. Check the result with **Rotate left 90°** if the page is sideways or upside down. An uninterrupted row of strips can still contain a misplaced block.

Open **Check joins**. The first selection favors a join at a blank strip or one with a close alternative. **Blank strip** means the paper has little identifying detail. **Equal edge fits** means the visible measurements cannot distinguish the options. **Closer local fit exists** means a different neighbor fits that edge better in isolation. Follow the print at both ends of a run before excluding a pair. Two completely white strips may be indistinguishable.

In **Repair**, **Balance light** or **Level paper** can reduce brightness differences on photographed strips. **Preview PNG** shows the export without inspection marks. **Show joins** returns to inspection. Check the output before saving, especially on colored paper.

### Use separate cutouts

For three or more pieces cut from the same raster, preserve every boundary pixel and use quarter turns. Rectangular chips can match through the printed strokes that cross a cut. On a large set of narrow chips with ragged edges, the App compares the tooth patterns on opposing sides. It checks the full shared edge and uses agreement around triangles and quadrilaterals to support weak matches. A loose group can fill a gap if only one placement fits and no other group claims the same space. Repeated straight edges, clipped corners and damaged teeth can leave several groups or no distinctive match.

For cutouts in memory, pass parallel cell arrays of images and logical masks to `jigsaw_auto.assembly.fragments(images,masks)`. Use one connected piece per mask. Free outlines require at least 64 foreground pixels. A solid rectangular chip can be smaller if both sides span at least two pixels. For independent continuous fits, the solver tests fifteen relative scales from about 0.71 to 1.40 and limits the ratio between the largest and smallest scales in a group to 1.5. Inspect `scale` before relying on a join.

**Fill narrow gaps** previews interpolated color across short gaps of up to eight pixels in a fragment layout. For a fitted rectangular sheet, use **Blend seams**. **Restore cuts** shows the original pixels. **Save PNG** follows the preview. Interpolation can hide a wrong join. The close-ups and grades still use the measured pixels. A new solve, rotation or undo restores the original view.

### Review and repair a fragment layout

Use **Check joins → Board** to follow the highlighted cut. Choose **Previous** or **Next** to inspect another pair. Three close-ups show different parts of the cut. Choose **Pieces** to hide surrounding fragments. Compare color transitions and look for gaps.

The search can adjust the positions of whole groups using contacts around loops. When another path connects the same pieces, check whether its placement agrees. If no other path links them, that cut alone holds the groups together. Repeated outlines can still produce a convincing wrong match.

| Message | What to check |
| --- | --- |
| Another turn fits as well | The same pair has a local fit at least a quarter turn away with equal or lower cost. Check lettering or image edges. |
| Single link | Removing this join separates the pieces. Check continuity across all three close-ups. |
| Loop mismatch | The contact uses more than half the geometric tolerance. Inspect the other joins around it before excluding a pair. |
| Other cuts also align | Another path supports the placement. Check the artwork for repeated patterns. |

Choose **Exclude pair and solve** when two pieces should never touch. **Evidence** describes the earlier fit and the changes to the layout. The selected join now describes the revised result.

To keep a known pair together, use **Repair → Pick two pieces on board** and **Lock and solve**. The solver can use only the measured contacts. If the cut is missing, check the original outlines or try separate PNG cutouts. A correction reuses the selected camera model. **Undo** restores the previous result.
