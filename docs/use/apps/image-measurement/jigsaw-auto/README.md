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

The solver detects foreground, rectifies cuts and compares opposing contours and color samples. It assembles groups, tests competing layouts and checks neighboring contacts. When tabletop detection misses pieces or suggests an unusually long rectangle, the solver can compare foreground masks, including a shaded-paper model for light backgrounds. With up to 256 detections, weak contact evidence or distorted outlines can trigger another check using fine texture and background color. An elongated board can still win. Check **Mask** first if the piece count looks wrong.

On a light background, the detector can separate a shadow bridge when distinct printed areas account for most of the joined region. For a sparse field of at least 32 detected regions on a dark mat, it can compare a local background estimate based on the typical fragment size. This can separate dark scraps from broad lighting bands. The alternate mask must still agree with the original foreground and identify predominantly dark material. Check the outlines before solving, especially on pale artwork or small fragments.

For a complete tabletop grid of 81 to 256 pieces, the solver can compare layouts grown from corners with layouts built row by row. For complete tabletop grids of up to 256 pieces, the solver also tests whether three other contacts around a square support a proposed join. It checks the proposed layout against the original costs and requires at least two new mutual matches for each one it breaks. It aligns color strips along each cut and checks rotations and exchanges before choosing a layout. When a proposed change swaps just two adjacent pieces, the solver checks how many mutual first choices it would preserve. On a tie it requires improvement under the original edge model. This check allows pieces to turn in place. Similar textures can still favor a wrong swap even when the total seam score improves. Other inputs can use multi-view association, partial layouts or reference alignment. Only photographed pieces supply the reconstruction pixels.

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

Select **Exclude pair and solve** only if the two pieces should never touch. The search excludes the pair in every orientation. Review the new board and the before-and-after cost at the selected position. The explanation refers to the excluded pair and counts replaced neighbor pairs across the board. The ranks under the board describe the current join. If the outline looks distorted, check **Mask** for merged pieces or missing corners. The explanation describes the measured rankings and cannot establish a unique cause. **Repair → Undo last change** restores one prior board. Solving again resets corrections.

To preserve a known contact, open **Repair → Pick two pieces on board**. Click each piece in turn or enter both IDs before clicking. Check the yellow numbers and choose **Lock pair and solve**. The pieces must share an edge. Their relative direction and rotation remain free. Repeat to add contacts. Check **Locked pairs** after each search. If contacts conflict, undo the last change or solve again.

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

## Join irregular fragments

In **Assemble**, add transparent PNG cutouts or a photo with separated fragments on a contrasting background. Keep the camera distance similar across shots. Choose **Join irregular fragments**. The App compares reversed outline sections and nearby colors, then estimates continuous rotations, translations and relative scales. It rejects substantial overlaps and places unconnected groups side by side. Inspect the group count before using **Repair → Rotate left 90°** or **Save PNG**.

For one photo without transparency, first open **Check joins → Mask**. Compare the white areas with the actual fragments. A missing corner or two pieces touching in the mask calls for another photo with more separation and diffuse light. The mask shows the detected shapes in the original photo, even after rotation and repair.

On a desk with a consistent border color, the App estimates how brightness varies across the frame. It can separate pieces joined by shadow or restore strokes on pale vertical strips. It changes the detected count only when the new outlines form a more consistent set of compact shapes. Check for missing small pieces, especially when sizes differ widely. Two alternative masks with the same count must also agree on at least 75% of the larger area for each corresponding face before the App compares their layouts. For 9 to 15 faces, competing camera fits require 80% overlap to limit the effect of wide shadows.

For rectangular pieces, the App checks whether four straight sides fit each outline after correcting the camera angle. For equal faces, the change in apparent area across the photograph provides another estimate of the camera angle. The App compares edge straightness and the spread of face dimensions before choosing a projection. It compares color just inside each edge and checks that facing sides have similar lengths. When the median absolute deviation of side lengths is at most two pixels, the App fits square cells. Each piece has a single scale for all four sides. Its local spacing averages its longer side and its mean side length, with the median board pitch as a lower bound. Before discarding a partial layout, the search checks how well the next piece can meet both exposed sides at once. If rounding prevents the square pieces from forming a connected layout with a loop, the App allows one extra pixel at the common pitch and repeats the overlap checks. For square photographs, the App compares each join with the second-best option on both sides. A clear winner favors joining the pieces. A tie gives little evidence about whether that edge belongs on the outside. The same comparison guides the search and the choice of frame. Directional monochrome pages retain their line penalties because many blank margins can tie. Repeated textures can still suggest the wrong aspect ratio. It tries different row and column counts and checks that the joins form a loop without excessive overlap. You can still use **Check joins** to correct a wrong neighbor. Inspect the picture across both directions of the grid, since repeating patterns can fit several arrangements.

With at least three pieces in that photo, the App tries a shared tabletop plane and compares it with separately scaled matches. It tests a front view and slopes of 18° and 35° toward each side of the frame. When at least three outlines have usable corners, it also searches continuously for a slope that restores near-right angles along one camera axis. With at least four usable corners, the App also tries a diagonal correction if it reduces the trimmed corner error by at least a quarter. Neighboring trials allow for imprecise corners. The longer frame dimension approximates the focal length in pixels. **Correction** reports the selected angle magnitude. Zero means no tilt was applied. This is a search setting, not a measurement of the camera angle. For multiple files and transparent cutouts there is no shared camera estimate.

For tabs of similar size, keep the straight shoulders on both sides of each tab visible. The App uses them to estimate a common spacing and tests whether the joins close a loop inside a rectangular frame.

For strips, photograph at least four full-length pieces from the same page on a dark, plain, neutral mat. Leave space between them. The App can use their common length to estimate tilt even when widths differ.

On monochrome pages, agreement across printed lines and strokes helps identify half-turns. The App combines foreground-weighted interpolation with nearest-pixel edge samples. For at least 32 printed strips, it also compares two sampling depths and an averaged edge profile. On smoothly shaded pages it instead estimates the missing rim from the two adjacent interior columns and compares the shading across the join.

The App checks both orientations of each strip and can also turn a whole run of strips end for end. Check both ends of a run that looks right internally but breaks a line where it meets the rest of the page.

The App estimates spacing from each strip’s area and length. For 32 or more strips, neighboring strips share a 0.15-pixel allowance for the blurred edge. This reduces drift across a long page but does not resolve a misplaced block. Follow a line of print across several joins to check the order. Blurred strokes and white margins make this unreliable. Cross-cut scraps lack the common length cue.

For photographs with at least 32 usable fragments, a systematic change in projected areas and orientation moments can propose an additional common camera plane. The App gives this estimate limited weight when comparing reconstructions because an arrangement sorted by piece size or orientation can imitate camera distortion. A connected cut that breaks during nearest-pixel projection can be resampled using foreground coverage. In contour matching, a disconnected camera detection stays visible as an isolated piece while the other outlines are matched. At least two connected outlines are needed.

On a crowded neutral table, the App also estimates background light from a wider neighborhood anchored to the photo border. Lower contrast can recover faint print. A stricter threshold can separate pieces joined by glare. For 9 to 15 detected pieces the App tests a wider range of contrast levels. On dark tables it can discount broad reflections while retaining color cues. A small closing can reconnect diagonal tips when the body count is preserved. An alternate mask must preserve the number of detected pieces or increase it and improve the consistency of their areas and outlines. For 9 to 15 pieces, the App can reconnect diagonal tips and repair narrow gaps within a single outline. It keeps at least three quarters of the repaired area from the original mask and avoids other pieces. It rejects a fill that spreads the mask farther from its center relative to its area. Check for missing tips or filled-in notches even when the count looks right.

For straight faces the App skips the outer pixel layer and the ends of each edge to reduce color from the table. It compares the change in color across each proposed join with changes just inside both pieces. Typical color noise across the puzzle limits the influence of very flat regions. A few extreme differences, such as highlights, carry less weight than a mismatch across the full edge. When the median absolute deviation in side lengths exceeds two pixels, it also weighs the length mismatch. This can miss fine print confined to the very edge. For neutral printed squares with a strong line direction, the App also compares brightness profiles across text lines. Check the order of lines across the whole page. Repeated patterns can still put a row in the wrong place.

For 9 to 15 irregular pieces, the App compares camera angles and alternative outlines using the fitted contacts and the colors two and four pixels inside neighboring faces. It checks whether the colors continue across the join, counting each pair once. For each matching outline, a layout covering at most 80% of its frame after oblique correction can compete with two more views. One keeps the original pixels and allows different scales. The other uses a common scale in a front view. For each join, the App looks for another route between the two pieces. Every step needs at least four usable color samples. The App combines the lowest-cost local measurements along a shortest alternate route. A measurement that disagrees with the selected positions or turns cannot support the loop. It compares the predicted center and rim with the direct measurement before awarding a loop bonus. Repeated textures can still support a consistent but wrong loop. Better color agreement across the join and a wider loop support a steeper camera correction. A chain with no loop can still turn a whole branch incorrectly.

If a rectangular result has the right outer edges but the picture breaks in the middle, check the order of whole rows or columns. For small curved pieces the App can exchange two neighboring runs inside the frame. It compares color and slope across the full width of each changed join, then adjusts positions and rotations together. The new arrangement needs a connected set of measured joins with at least two independent loops. Blank or repeated patterns can still lead to the wrong order.

For a photo with 3 to 15 irregular pieces and many competing matches, the App rechecks the selected camera plane using several lengths of each outline. It keeps this replacement only if it closes a loop, adds contacts, improves total evidence without reducing average evidence, and retains a majority of the original neighbors without increasing the group count or reducing the fraction of the enclosing rectangle covered by the pieces. During this replacement, a retained pair must also keep its relative turn within 45° unless the layout crosses from at most 80% frame coverage to over 80%. In **Check joins**, inspect the direction of the pattern across each seam. Two pieces can be neighbors even when one is turned incorrectly.

For a connected layout with a median square root of piece area up to 64 pixels, the App checks how much of the enclosing rectangle the pieces cover. If coverage is insufficient, it looks for a join with no alternate path connecting its two sides. It tries other measured turns of that pair, moving the whole branch together. It accepts a correction only if the result covers over 80% of the frame and passes the join and overlap checks. This assumption can be misleading for a puzzle with an intentionally open outline.

For these small pieces, **Check joins** retains distinct measurements from both searches even when the second layout loses. Short cuts can match without a visible bend. The App makes one bounded correction along the opposing contour normals. Longer measured contacts carry more weight. A straight cut gives little evidence about sliding along it. When the first layout leaves the frame open, a new combination of these contacts can replace it only with one connected group, a loop, at least as many contacts and stronger combined evidence. It must also cover more than 80% of the frame or, for 9 to 15 pieces, improve texture continuity across the seams.

If a connected layout still leaves the frame open and you have not required or excluded a join, the App can try several row counts and turns for similarly sized pieces. It compares curved edges, nearby colors and measured relative poses together. The pieces then move freely off the grid. If the measured contours cannot close the layout and larger faces suggest erosion, a second layout tests a half-pixel increase in spacing. For sides that follow the pixel rows or columns to within a pixel at the typical edge tip, it tests a full pixel instead. Both facing edges can lose the same fraction of a pixel in that alignment. Agreement across distant rows and columns adds at most one contact to the score. A replacement must improve the combined evidence, pass the overlap and frame checks, and retain a connected set of measured joins with at least two independent loops. Repeated patterns can satisfy those checks in the wrong order. If there is no comparable grid or the proposed frame stays open, the App can move a whole branch across a weak join. For 9 to 15 pieces it can move two separate branches together, checking for overlap in their final positions. Only one relative pose per pair can contribute to the score. A replacement must add a measured path and improve the combined score while keeping the pieces connected.

If the layout covers over 80% and contains a loop, the App fits positions and rotations across facing contours. When the estimated scales agree within half a pixel across a typical piece, straight runs on the same outer side also constrain sliding. With larger discrepancies the App uses only internal joins, except when the largest piece has more than 2.25 times the area of the smallest. In that case it fits exterior lines after restoring the common scale. The App rechecks join tolerance and overlap before accepting the fit. A wrong neighbor or missing paper can still leave visible gaps.

For at least 16 pieces with many competing contour matches and no manual constraints, the App can reconsider the relative angles and offsets while fitting all pieces in each connected group. It narrows the allowed misalignment in stages. Each pair contributes at most one match per fit. The final check rejects overlaps, disconnected fits and a loss of contacts. For larger sets with many competing contour matches, the App compares a direct join with the placement inferred through a third piece. A layout suggested by these triangles must retain a closed loop after checking alignment and overlap. After selecting an oblique plane for a large, densely matched collection, the solver measures additional long and short contour windows. On the selected camera plane, dense searches with at least 16 fragments also test straight and curved sections without extending them around corners. These local matches carry an ambiguity penalty. A new layout must close a loop and improve total evidence without lowering average evidence per join. Coincident poses do not earn extra proposals. The additional measurements can remain available for manual correction even if the global repair does not establish a better closed loop. After each trial layout, the App checks whether adjusting a loop keeps every accepted contact. A camera correction must improve the combined fit without increasing the group count. For a single group supported by a loop, the App can straighten a rectangular border if the fragments fill at least 90% of the enclosing rectangle. Check the subject and use **Rotate left 90°** as needed.

For dense continuous searches with at least 16 pieces, the global fit also compares alternative connections across small cuts in the layout. Multiple measurements of the same pair contribute one vote to a proposed placement. It retains connected groups, explicit locks, scale bounds and the original overlap limit when accepting a repair. With camera photos, this additional search runs on the selected projection and requires the gain of at least one ideal independent contact before replacing the initial layout.

For existing cutouts, pass parallel cell arrays of images and logical masks to `jigsaw_auto.assembly.fragments(images,masks)`. Each mask must describe one connected piece with at least 64 pixels. Piece sizes and outlines may differ. The method assumes planar pieces.

For three or more digital cutouts, preserve the original resolution and use quarter turns. Leave the pieces in separate transparent files. For rectangular shreds, the App compares equal-length sides using color and the change across the edge. It skips featureless ends. For irregular cuts, repeated boundary patterns vote for a common rotation and offset. When strong matches connect the set, the App keeps whole-pixel placements even on a board with holes. No row count or target outline is needed. Repeated text, plain margins and nearly identical strips can still produce wrong orders. A single group does not prove a correct order.

For irregular cuts without a consistent pixel grid, the App tests fifteen relative scales between about 0.71 and 1.40 and limits the largest scale in a group to 1.5 times the smallest. Inspect the returned `scale` values before relying on a join. Straight cuts, repeated contours, missing material, extreme perspective and glare can lead to unresolved or false joins. For a fragment layout, use **Repair → Fill narrow gaps** to preview interpolated color between accepted neighbors. Only short empty runs up to 8 pixels wide qualify. **Restore cuts** shows the original pixels. **Save PNG** follows the visible setting. Close-ups, selection boundaries and grades keep using the raw layout. A wrong contact can still be filled, so inspect the joins first. A new solve, undo or rotation restores the raw view.

### Review and repair a fragment layout

Use **Check joins → Board** to follow the highlighted cut. Choose **Previous** or **Next** to inspect another pair. Three close-ups show different parts of the cut. Choose **Pieces** to hide surrounding fragments. Compare color transitions and look for gaps.

The search compares alternative groups and adjusts placements using contacts around loops. When another path connects the same pieces, check whether its placement agrees. If no other path links them, that cut alone holds the groups together. Repeated outlines can still produce a convincing wrong match.

| Message | What to check |
| --- | --- |
| Another turn fits as well | The same pair has a local fit at least a quarter turn away with equal or lower cost. Check lettering or image edges. |
| Single link | Removing this join separates the pieces. Check continuity across all three close-ups. |
| Loop mismatch | The contact uses more than half the geometric tolerance. Inspect the other joins around it before excluding a pair. |
| Other cuts also align | Another path supports the placement. Check the artwork for repeated patterns. |

If a lock has no measured match, check the mask or try separate cutouts. If measured cuts conflict, undo a previous lock. A correction reuses the selected camera model and cannot repair a missing outline.

Choose **Exclude pair and solve** to remove a false contact. **Evidence** describes the earlier fit and how many contacts disappeared. The selected join now describes the revised board. To keep a known pair together, use **Repair → Pick two pieces on board** and **Lock pair and solve**. Only measured contacts are available. If a cut was missed, check the original outlines and try transparent PNGs. **Undo last change** restores the previous result.
