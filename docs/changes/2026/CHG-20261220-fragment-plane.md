# Correct tilted photographs and inspect irregular puzzle layouts

```labkit-change
id: CHG-20261220-fragment-plane
date: 2026-12-20
type: feat
compatibility: compatible
component: labkit_JigsawAuto_app | 1.0.0 -> 1.1.0
```

## Why

One slanted photograph can give matching cuts different shapes. A locally attractive alignment can also close a loop poorly and put the wrong pieces together.

## What changed

Boundary uncertainty can change the apparent lengths and spacing of adjacent faces. The solver compares alternative clearances and checks the positions of distant pieces. Interior color and slope agreement across each join help rank competing camera angles, outlines and complete layouts. A wider estimate of table illumination can recover faint faces in dense groups. Independent joins can reposition branches even without a rectangular frame.

For similarly sized curved pieces, competing layouts combine side profiles and measured poses. After free registration a replacement needs stronger evidence and two independent loops of measured contacts. Unequal pieces with inconsistent scale estimates receive an internal alignment before the exterior fit. Consistent half-level rounding of byte samples prevents small interpolation differences from changing background masks.

Small photographed pieces retain distinct local matches independently of the chosen layout. The search and final fit trace each outline in the same direction so opposing normals constrain short contacts consistently. Shared exterior lines constrain sliding when the frame and scale estimates agree. A repeated neighbor can hide a different relative turn. Small photographed layouts now check that turn before accepting more contacts, allowing a large correction when the pieces first fill the frame. When one join alone connects two branches, another measured turn can restore frame coverage without changing neighbors. A compact layout can use opposing contour normals to refine rotations and translations jointly at a common scale. Near-square pieces share a limited spacing adjustment to reduce accumulated rounding drift.

On small photographed sets, a single contour length can miss a short junction and leave a long chain of errors. Jigsaw Auto compares several lengths on the selected plane and requires a loop, more contacts and stronger overall evidence while retaining most neighbors and preserving average contact quality, connectivity and frame coverage.

Jigsaw Auto compares a common tabletop projection with independent scale estimates. It checks the whole set of contacts after adjusting each competing layout, anchors contour sampling to a consistent crossing and can level a nearly rectangular assembly. Layouts from local color transitions compete with layouts from trimmed regions when both identify the same number of pieces. The original detection mask stays available during repairs. On light tabletops the detector checks for separate printed faces inside a shadow bridge. On oblique photos, complementary tabs can establish a common pitch when the resulting contacts close a loop and support a rectangular frame. Full-length strips can constrain the camera by their shared length. The detector isolates light paper on a dark neutral surface. Monochrome strips use stroke transitions measured within the same page. Irregular cutouts can vote for exact quarter turns and whole-pixel offsets without a rectangular target.

For photographs of scattered fragments, local texture can recover enclosed print lost to glare. Dense searches can prioritize joins supported by an independent path through another piece. Fixed contour windows retain straight or short contacts that extending a fit around a corner can displace. Additional weak contacts can raise total evidence even when the typical join gets worse. The resulting layout must preserve average contact evidence and close a loop after the overlap and alignment checks. For monochrome strip photos, the App estimates half-turns from line and stroke patterns, assigns one successor per strip with two open margins and reconnects separate cycles into a single sequence. The direction penalty scales with agreement across the page. When the RMS change per row is less than a third of the within-column RMS contrast, the App compares extrapolated shading without subtracting a shared line pattern. A half-turn of a contiguous run preserves its internal joins, so the solver can repair both ends together when the combined cost falls. Area divided by length estimates strip width. Long chains share a subpixel edge allowance between neighbors to limit cumulative drift. For collections of at least 32 strips, multiple edge sampling profiles contribute to the same strip contact cost. A two-state dynamic program checks half-turns along the proposed page order before reconsidering that order. For crowded, sparse dark material on a dark mat, a fragment-scale median estimates the local substrate, and a stronger core supports each weak outline. Bounding rectangles eliminate disjoint fragment pairs before raster overlap testing. For crowded photographed fragments, spatial area and orientation dispersion can propose and weakly corroborate an additional camera projection. Foreground-weighted resampling can preserve a connected narrow neck when nearest sampling breaks it. Unusable detected outlines remain visible in isolated groups so matching the remaining photographed fragments can proceed.

Dense continuous searches can reconsider small cuts through the accepted contact graph and compare sparse global pose estimates with the initial layout. Distinct pairs corroborate a proposed placement, inconsistent measurements receive reduced weight, and a misplaced piece can be relocated using multiple neighbors. Repairs retain connected components, locks, and the scale and interior-overlap limits. Camera trials use the initial fit before the selected projection receives the additional search, and require a stronger evidence gain to accept it. For a selected oblique plane, additional long and short contour windows supply distinct relative poses while preserving the original ordering. A changed global placement must retain a closed loop. The strip matcher combines foreground-weighted interpolation with the nearest camera samples, giving equal weight to individual edge profiles.

A lighting gradient can connect unrelated faces across a desk or erase the gap between white strips. A local background estimate can revise the component count when it improves the combined shape and area consistency score. Equal counts alone cannot establish that two masks represent the same bodies. Each alternative outline must overlap at least three quarters of both areas.

Straight edges leave the offset along a join ambiguous. For photographed rectangular pieces, the App now estimates each face from its area moments, retains native pixels for a front view, and tests a grid using edge colors and side lengths. A layout has to survive the overlap check and retain a loop. Other cut shapes continue to use contour registration.

## Impact

Use **Check joins** to separate missing outlines from ambiguous turns and poorly aligned loops. Users can check the applied correction, inspect evidence for the previous join after exclusion and keep editing without repeating the camera search. Generated irregular puzzles report pixel displacement alongside pose counts. Users can fill short gaps between accepted neighbors in the preview and saved image without altering the evidence.

## Compatibility and limits

Existing square puzzles and photo imports keep their controls. The search takes longer. The continuous corner fit can propose an oblique camera direction. The digital method depends on preserved sampling. Blank strips and repeated print remain ambiguous. Focal length remains approximate. Interpolated pixels are estimates. Strong lens distortion, curled paper and overlapping fragments remain unsupported. Leveling does not establish the subject’s upright orientation.
