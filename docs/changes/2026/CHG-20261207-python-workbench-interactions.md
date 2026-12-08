# Match the Python workbench across editing and loaded views

```labkit-change
id: CHG-20261207-python-workbench-interactions
date: 2026-12-07
type: fix
compatibility: compatible
component: labkit.app | 3.7.4 -> 3.7.5
component: labkit_ResponseReviewStats_app | 1.9.1 -> 1.9.2
component: labkit_FigureStudio_app | 0.12.1 -> 0.12.2
component: labkit_FLIRThermal_app | 1.9.1 -> 1.9.2
component: labkit_Mark10Monitor_app | 2.4.1 -> 2.4.2
component: labkit.image | 2.0.5 -> 2.1.0
component: labkit.thermal | 1.1.5 -> 1.2.0
component: labkit_launcher | 2.4.3 -> 2.4.4
```

## Why

A compiled App could open in the light workbench while an action was clipped, a plot retained its empty view limits, or editing instructions were missing. These differences affected workflows after loading data and changing views.

## What changed

The Python workbench follows the native layout more closely as sections resize and controls update. Sidebar section titles use the native text baseline, single-line layout, and caption color. The Python header renders the LabKit mark at the native size using a higher-resolution image. Paired slider and numeric controls commit changes together. Each range endpoint uses the same field height and label spacing as the native workbench. File-panel buttons keep labels on one line when they fit the styled text area and wrap longer labels when there is room for two lines. File lists use the native row height and inactive selection color. Read-only fields reserve the native height for supplementary Unicode characters. Read-only text uses the native line spacing where the matching system font is available. Compact plot options stay grouped at the top of the pane when the plot expands. Locked tables keep their headings readable. The intersection of the column and row headers uses the native header fill. Workspace tables align their captions with the native panels, and the vertical scrollbar begins below the header. Disabled buttons use the native text color. Disabled numeric fields use the native light background and outline. Numeric field text aligns with the right inset of the native edit control. Inline form labels and compact workspace rows read their dimensions from the shared MATLAB layout policy. Sidebar page scrollbars align their thumbs with the native workbench while preserving the space reserved for scrolling. Numeric controls use MATLAB’s short display format and retain full precision while editing and committing values. Plot editing uses the native default instructions. The mouse wheel follows the declared zoom direction and offers a separate choice for each Y axis in dual-axis plots. Clicking a sample pins its data tip for comparison. Plot renderers can open and update an auxiliary window through the existing request counter. Loaded plots refresh automatic limits and preserve manual navigation until the view is reset. Chart labels, raster scales, image instructions, and table rows use the corresponding native spacing. Vertical tick density counts the visible rounded labels, including both endpoints when they land on ticks, as the plot grows. Workbench chart density uses the declared logical font size so differences in fallback font metrics do not change the tick interval. A sparse automatic vertical ruler with enough space reserves the next finer label width. Very shallow aspect-constrained line plots center the data box and reduce vertical tick crowding. Automatic image rulers increase horizontal tick density in compact plots. Titled image previews with hidden rulers preserve the native margins and shift as the plot changes from width-limited to height-limited. The Python linker discovers versioned scientific facade sources through existing MATLAB metadata. The MATLAB Launcher prepares Python builds through the same platform bootstrap as the Python Launcher so inherited uv and Conda settings cannot skip dependency preparation. Runtime archives omit mutable Finder metadata from the ZIP and fingerprint manifest. Single-axis chart labels use the native inset for the standard text size. Image interaction instructions use the native axes title scale. When an image preview changes between width- and height-limited layouts, the plot fits through the transition with native margins and preserves square data pixels. Hiding chart rulers preserves the data position. Major grid lines reach unruled chart edges when a tick is at the exact limit. Logarithmic rulers show automatic minor grid lines and preserve explicit grid settings across plot updates. Logarithmic minor tick marks use half the major mark length and follow the declared tick direction. Automatic legends retain their placement through zoom and pan, and use free space beside narrow plots when their labels need room. Legend text follows the native baseline relative to its line sample at different font sizes. Legend text uses the chart's logical pixel scale across devices with different DPI. Boxed legends retain all four edges at fractional display scales. Compact multiline chart titles reserve the native space above the plot. When a shallow plot cannot contain its legend, resizing the pane can move the legend between the upper and lower bands as in the native workbench. A single-series legend also considers data near the right side of the plot when choosing a position. Automatic legends on filled charts use discrete position bands. A rising curve below its endpoint chord can use the open upper-left corner. Scatter legends avoid the rendered markers, use compact marker samples, and keep the same position when the input rows are reordered. Data markers stay whole when their centers lie on an axis limit. Explicit outside corner legends reserve space and align with the corresponding plot edge. Legend symbols and labels use the native horizontal spacing, and east-side legends leave room beside the last horizontal tick. Dashed strokes follow native spacing, and reference lines honor their default and explicit opacity while preserving the label color. The renderer uses the declaration's MATLAB color order for automatic series colors in both plots and legends. The Python Session Log adds an event table, minimum severity, selectable details, and manual TRACE capture. When the same archive includes Figure Studio, the Python plot context menu transfers the current plot and view limits into its MATLAB-authored editor. Figure Studio refreshes preview font and stroke sizes after the native plot pane resizes. Large horizontal and vertical tick labels use native font-relative anchors on either side. Fixed-aspect plots account for the space occupied by large ruler labels as the window changes size. Equal-unit plots with an east-side legend recover unused vertical inset when the data box nearly fills the axes, preserving the native coordinate ranges during resize. In Response Review Stats, switching to aligned waveforms restores the time ruler after the category summary.

FLIR Thermal and Figure Studio offer the same Viridis preset in both targets using one MATLAB-owned RGB table. FLIR projects with a saved Parula selection open using Viridis. Figure Studio continues to use explicit RGB palettes from imported figures when **Source** is selected. See the [earlier palette availability decision](CHG-20261204-palette-target-availability.md).

On macOS, the Python Launcher repairs Finder-hidden Qt plug-ins in the LabKit-managed environment before opening its GUI. This lets an archive reuse a dependency cache whose file visibility settings would otherwise hide the platform plug-ins.

Mark-10 Monitor sorts port choices in both targets. On macOS the Python runtime includes the dial-in device associated with a discovered callout device when that alias exists. Refresh continues to list endpoints without opening them.

## Impact

Releases package the standalone Python Launcher and its platform entry points in one small ZIP. It can prepare Python and retrieve the official build on first use.

Researchers can use the same App declaration and callback workflow in either target. An App build preserves its MATLAB source and provenance.

## Compatibility and limits

Rebuild existing Python archives to pick up the updated renderer. Verify your target platform and workflows with the extracted archive. Font rendering, platform dialogs, and device availability depend on the host.

[Use LabKit](../../use/README.md)
