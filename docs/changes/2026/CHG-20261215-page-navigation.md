# Make workbench controls easier to reach by touch

```labkit-change
id: CHG-20261215-page-navigation
date: 2026-12-15
type: feat
compatibility: compatible
component: labkit.app | 3.8.0 -> 3.9.0
component: labkit_EIS_app | 1.13.1 -> 1.14.0
```

## Why

A collapsed page selector hid available analyses. Closely spaced controls and slider-only styling made precise touch input difficult.

## What changed

The [App SDK](../../develop/framework/README.md) keeps page buttons visible in the MATLAB and Python workbenches. The workspace uses its full width for navigation and wraps buttons onto additional rows as needed.

The workbench gives actions, page buttons, entry fields and slider rows more height. [EIS](../../use/apps/electrochemistry/eis/README.md) pairs its line width and marker size sliders with direct numeric entry.

## Impact

Users can switch directly between results while keeping the active page highlighted. A linked pair of panes still shares the sidebar buttons.

## Compatibility and limits

Existing page definitions and selection callbacks are unchanged. Each extra row uses some vertical workspace.
