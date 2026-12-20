# Jigsaw Auto

```labkit-page
id: app-jigsaw-auto
type: landing
audience: app-user
summary: Assemble photographed puzzle pieces, inspect neighboring cuts and reject a wrong pair.
```

Open **Jigsaw Auto** in Image Measurement, or call `labkit_JigsawAuto_app` with the App and SDK on the MATLAB path. Use Base MATLAB with LabKit App SDK 3.11 or later in the 3.x series and LabKit Image 2.x.

## Try a first board

Choose **Try six tiles**, then **Check joins**. Follow the yellow seam between two numbered tiles. The detail below the board shows the original pixels across that seam. Check that colors continue smoothly. Choose **Pieces** to see the two rotated cutouts, then return to **Board**. Choose a seam on the board or use **Previous** and **Next**.

## Assemble photographs

1. Use **Add photos** to load photographs or scans of one puzzle. Start with one overhead RGB photo. Spread the pieces apart, keep the whole outline of each piece visible and use a contrasting table. JPEG, BMP, TIFF and PNG are listed in the chooser.
2. Optionally use **Choose artwork** to add a tightly cropped image of the completed puzzle. Reference guidance needs enough consistent matches. Check the evidence message to see if the reference was accepted.
3. Choose **Solve puzzle**. The solver estimates the grid and orientation. In **Check joins**, choose **Mask** to inspect the first photograph’s detected foreground and **Pieces** to compare two aligned cuts. Return to **Board** to choose a different seam. If pieces have merged, remove glare, increase spacing and photograph them again.
4. Open **Check joins**. Inspect any discontinuity before choosing **Blend seams**. Blending changes display and export pixels only. **Restore cuts** reveals the original assembly. **Save PNG** exports the current image without selection markers.

Before solving, compare pieces near the camera with pieces on the far side of the table. If they look noticeably different in size, center the camera over the puzzle and keep it parallel to the table. Use diffuse light and a plain, matte background. A steep angle can hide edges and distort the grid even when every piece is inside the frame. If the mask misses pieces, retake the photo before rejecting individual joins.

To supply local paths programmatically, pass `jigsaw_auto.initialData(files)` or `jigsaw_auto.initialData(files,reference)` as the entry point's `InitialInput`. Use only images you can process and export locally. Corrections remain in memory.

## Read the evidence

The solver detects foreground, rectifies cuts and compares opposing contours and color samples. It assembles groups, tests competing layouts and checks neighboring contacts. When tabletop detection misses pieces or suggests an unusually long rectangle, the solver can compare up to four foreground masks. The last mask tests subtle color differences. An elongated board can still win. Check **Mask** first if the piece count looks wrong.

For a complete tabletop grid of 81 to 256 pieces, the solver can compare layouts grown from corners with layouts built row by row. It aligns color strips along each cut and checks rotations and exchanges before choosing a layout. When a proposed change swaps just two adjacent pieces, the solver checks how many mutual first choices it would preserve. On a tie it requires improvement under the original edge model. This check allows pieces to turn in place. Similar textures can still favor a wrong swap even when the total seam score improves. Other inputs can use multi-view association, partial layouts or reference alignment. Only photographed pieces supply the reconstruction pixels.

A lower contact cost indicates closer agreement within a scoring model. **Mutual first choice** means each edge ranked the other first. Repeated patterns, poor segmentation and distorted edges can still produce convincing wrong matches. A score is not an accuracy probability.

## Correct a join

Select **Wrong join · Reassemble** only if the two pieces should never touch. The search excludes the pair in every orientation. Review the new board and the before-and-after cost at the selected position. The explanation describes the measured rankings and cannot establish a unique cause. **Undo correction** restores the last board. Solving again resets exclusions.

Correction requires a complete board with comparable contact and rim scores. A partial board or a route without those measurements can still be inspected and exported. If the constrained search fails, the previous board remains available. Large puzzles, low contrast, similar artwork and textured backgrounds can defeat the search. Check the result independently.
