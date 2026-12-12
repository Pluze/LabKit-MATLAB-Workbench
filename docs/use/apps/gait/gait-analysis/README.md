# Gait Analysis

```labkit-page
id: app-gait-analysis
type: landing
audience: app-user
summary: Convert a Video Marker project into segmented treadmill swing steps, kinematics, gait parameters, visual reports, and reproducible CSV outputs.
```

Gait Analysis converts a current Video Marker project into independently segmented treadmill swing steps, per-frame kinematics, per-step gait parameters, visual step reports, and reproducible CSV outputs. Loading and analysis are deliberately separate: loading first shows the complete tracked skeleton trajectory in **Gait Preview**; analysis then enables one-step-at-a-time review.

![Gait Analysis with synthetic data showing joint angles, segment lengths, and landmark trajectories](../../../../../tools/docs/assets/gait-analysis-workbench.webp)

Open the Video Marker recording in **Load & analyze**. Use **Detection** to adjust how steps are found. Inspect individual steps and save their measurements in **Review & export**.

## Open Gait Analysis

From the LabKit launcher, select **Gait Analysis** and choose **Open Selected App**. From a source checkout, run:

```matlab
labkit_GaitAnalysis_app
```

## Supported Input

The only file input is a current Video Marker archive MAT file. It must contain:

- frames-by-points-by-2 pixel coordinates;
- point IDs, point names, and skeleton edges;
- frame annotation status and source when present;
- video frame count, frame rate, duration, width, and height;
- scale calibration and physical unit when calibrated.

The App uses the timing, skeleton, calibration, and annotation information in the Video Marker project; it does not reopen the video to infer missing metadata. Generic coordinate tables and unrelated MAT files are therefore not accepted. Retired Video Marker project and autosave formats are not migrated by Gait Analysis.

The selected Video Marker MAT remains a live source while Gait Analysis is open.

Coordinates use image convention: the origin is at the upper left and Y increases downward. The skeleton preview preserves that convention. Angle and length time series use conventional plot axes.

## Two-Stage Workflow

### 1. Load And Inspect All Trajectories

Choose **Open Video Marker MAT**. Before any analysis runs, the workspace overlays every recorded skeleton and each named point trajectory. This view is intended to expose gross tracking failures, missing landmarks, unexpected skeleton order, and coordinate orientation before derived numbers are produced.

The source summary reports frame count, point count, embedded frame rate, source format, and unit. Role fields are populated from matching source point names; `iliac_crest` is accepted for the iliac role.

### 2. Analyze And Review One Step

Choose **Run analysis**. In **Review & export**, select a row in the step table or use **Previous step** and **Next step**. The 2-by-2 workspace shows:

1. all skeleton poses from lift-off through landing, with point trajectories;
2. hip, knee, and ankle angle traces;
3. iliac-hip, hip-knee, knee-ankle, and ankle-foot length traces;
4. the complete recording's overlaid skeletons and all named point trajectories as persistent context.

Both spatial plots use the current pixels-per-unit calibration and unit name for their coordinates and axis labels while retaining the image origin and downward-positive Y direction. They preserve equal X/Y data units so gait shape is not stretched by the available panel geometry. Loading a different Video Marker source, running analysis, changing scale options, or changing the selected step fits the new data once. A parameter edit clears an applied analysis once; further detection edits preserve the raw-pose inspection zoom until analysis runs again.

The **Selected Step Details** box in the control panel reports swing duration, step length, iliac/hip/knee/ankle/foot translations, and each joint's minimum, maximum, and range of motion. The plots remain free of metric text so tracked poses are not covered. You can inspect each step directly without first exporting intermediate figures.

## Step Segmentation

The default treadmill detector operates on the smoothed foot X coordinate. A lift-off candidate is a local maximum whose prominence is at least the configured threshold and whose height is at least the configured mean-minus-sigma standard-deviation floor. Candidates closer than the minimum interval retain the higher peak. Every accepted lift-off is independently paired with the lowest subsequent foot X value before the next lift-off, or before the recording ends. That following minimum is the landing event.

This pairing keeps a completed last swing valid even when the recording ends before another lift-off. These are image-kinematic treadmill events, not force-plate contact measurements.

When a later lift-off exists, the app additionally derives cycle time, stance time, cadence, and duty factor. Those values are legitimately unavailable for the final independently complete swing if no next lift-off was recorded.

## Calculations

For each frame the app calculates unsigned 0-180 degree hip, knee, and ankle angles from adjacent segment vectors and four Euclidean segment lengths. A single-frame source retains these per-frame measurements and produces no swing rows. A nonfinite or zero-length vector produces `NaN`; the app does not invent an angle.

For each lift-off-to-landing step it calculates:

- swing duration;
- two-dimensional foot endpoint displacement, reported as step length;
- two-dimensional endpoint translation for iliac, hip, knee, ankle, and foot;
- minimum, maximum, and range of motion for hip, knee, and ankle;
- cycle time, stance time, cadence per minute, and duty factor when the next lift-off exists;
- validity and a concrete rejection reason for duration, step length, or hip translation rules.

Foot displacement is exported as `step_length` because each row describes one active swing rather than a complete stride.

## Parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| Iliac, hip, knee, ankle, foot point | Matching role name | Exact, case-insensitive source point assigned to each anatomical role. |
| Frame rate | `0` until supplied by the source | Used only when the source has no usable per-frame time vector. Current Video Marker projects populate it automatically. |
| Pixels per unit | `1` | Pixel density for physical outputs. A valid Video Marker calibration replaces it automatically. |
| Unit name | `px` | Physical unit label associated with pixels per unit. |
| First-frame first point as origin | Off | Shifts scaled coordinate exports; raw pixel coordinates remain unchanged. |
| Smooth window | 5 frames | Centered finite-value mean applied independently to each point and axis. |
| Minimum foot-X prominence | 20 source units | Minimum prominence required for a lift-off peak. |
| Peak-height sigma | 2 | Requires a lift-off peak to be at least mean foot X minus this many standard deviations. |
| Minimum interval | 0.2 s | Minimum time between lift-off peaks; converted to frames from source timing. |
| Minimum swing | 3 frames | Minimum accepted inclusive lift-off-to-landing span and timing-free separation fallback. |
| Maximum swing | 300 frames | Maximum accepted inclusive lift-off-to-landing span. |
| Minimum step length | 1 output unit | Minimum two-dimensional foot endpoint displacement. |
| Maximum hip translation | 1,000,000 output units | Upper endpoint-displacement QC rule; the default normally leaves it inactive. |

Changing any parameter makes the previous result out of date. **Run analysis** computes from the loaded pose and current parameters each time; unchanged inputs produce the same numerical results.

## Outputs

**Export CSV set** writes:

- `<source>_frames.csv`: frame/time, step membership, event flags, three joint angles, four segment lengths, and scaled point coordinates;
- `<source>_coordinates.csv`: raw pixel and scaled/origin-shifted coordinates;
- `<source>_steps.csv`: event boundaries, timing, cadence/duty factor, step length, five point translations, joint extrema/ROM, validity and reason;
- `<source>_summary.csv`: source geometry, counts, valid-step means, and global joint extrema.

Coordinate column names are sanitized and shortened to MATLAB's supported length. Numeric suffixes distinguish collisions in point order, preserving every point even when different names become the same table identifier.

## Use Without The GUI

```matlab
pose = gait_analysis.sourceFiles.readPoseFile("marker-project.mat");
opts = gait_analysis.analysisRun.optionsForPose( ...
    pose, gait_analysis.analysisRun.defaultOptions());
result = gait_analysis.analysisRun.computeGait(pose, opts);
writetable(result.stepTable, "steps.csv");
```

`computeGait` performs no UI or file writes. Its result contains `frameTable`, `coordinateTable`, `stepTable`, `summaryTable`, paired `events`, normalized `options`, `ok`, and `message`.

## Related Functions And Apps

- `gait_analysis.sourceFiles.readPoseFile`
- `gait_analysis.analysisRun.defaultOptions`
- `gait_analysis.analysisRun.optionsForPose`
- `gait_analysis.analysisRun.computeGait`
- [Video Marker](../../image-measurement/video-marker/README.md)
- [Gait apps](../README.md)

## Limitations

- Kinematic lift-off and landing are not substitutes for force or pressure measurements.
- The default detector reflects lateral treadmill motion and assumes the foot travels toward increasing X before returning toward decreasing X.
- Smoothing and prominence affect event boundaries and must be reported with scientific results.
- Tracking confidence and manual/predicted frame status are preserved from Video Marker but are not yet automatic step-exclusion rules.
- For comparisons across recordings or animals, export the step tables and analyze them together outside the App.
