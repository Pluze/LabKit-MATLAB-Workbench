---
name: labkit-scientific-plotting
description: "Create or revise scientific plots, figure collections, data-driven slides, and reports from supplied or referenced data or existing figures. Includes quick plots, existing panel revisions, and requests in any language. Use alongside destination authoring workflows. LabKit product-code changes use their existing workflows."
---

# LabKit Scientific Plotting

Run the entire workflow from comparison through verification for every data-figure request. Scale the effort to the task. A single chart still needs an input check, a plotting decision, a render, and inspection. This Skill owns the analysis and figures in a deck or report. The destination workflow owns assembly and delivery.

## Establish the comparison

- Identify the reader, question, comparison, destination, dimensions, units, and output format. Read the project guidance and inspect any supplied reference figure, deck, or venue requirements before building. Resolve the output language from the user's instruction, applicable project guidance, or the reference deliverable. Use it consistently across figures, captions, slides, and companion material regardless of the chat language. When requirements are unspecified, choose reversible defaults and report consequential assumptions.
- Inspect source schema, units, channel meanings, sampling and calibration, replicate or pairing identifiers, missing values, and instrument limits as applicable. Resolve consequential ambiguity before making a scientific claim. Keep an editable neutral label or a diagnostic plot useful while missing metadata is resolved.
- Decide what each mark represents and what should be visible in the caption. Keep measured observations, fitted curves, literature values, simulations, and hypothetical scenarios identifiable. Define the independent unit and the uncertainty display. Retain pairing and nesting when they affect interpretation.
- Select the figure form from the question. Use points and distributions for group comparisons, numeric positions for dose or time, measured points with labeled model curves for fits, and matched axes for waveform, spectrum, or condition comparisons. Use a primary view and a linked detail only when both answer distinct questions.

## Revise an existing figure or deck

Before drawing, open the matching panel in the current figure collection or
deck. Locate its editable figure project and generating code where available.
If the requested change can be made by selecting data, conditions, or traces,
make that change in the existing project or through its generator. Preserve
the applicable axes, units, condition colors, legend, and panel layout unless
the comparison or the user calls for a change.

If the existing project or generator is unavailable or cannot express the
requested comparison, use the closest suitable reference panel and record that
specific reason. Compare the export side by side with the current or reference
panel at its actual placement size before replacing it or using it on a new
slide.

## Analyze and draw

Read [analysis decisions](references/analysis.md) when choosing statistics, fitting models, selecting regions of interest, estimating spectra or SNR, converting scientific units, or handling censored or modeled data. Skip re-analysis for a style-only revision and check that coordinates, uncertainty and category meanings survive the edit.

- Find and reuse the applicable project entry points for reading, calculating, plotting, and exporting before writing replacements. When a project or request names Figure Studio or a LabKit preset, use the actual project entry point and preset. If a required path is unavailable, diagnose it and report any fallback explicitly. For other data and formats, choose an appropriate scientific renderer with editable marks and text.
- Apply [visual design and export](references/visual-design.md). Render one representative figure from real task data before generating a collection or deck. Check its values against the source, its marks and legend against the comparison, and its readability at the intended placement size. For slides or reports, inspect it in the actual destination layout. Fix defects at their source before producing the rest. For a single figure, this is its first export check.

## Verify and deliver

- Validate displayed values against the source or plotted-data table. Check representative mark positions, displayed units, group counts, uncertainty, domain limits, and legend-to-series mapping. For a style-only revision, compare the before and after plotted data.
- Inspect the final rendered figures and their assembled placement. Verify that each panel can be used independently with its reading elements intact. Reopen any promised editable artifact and distinguish its editing capabilities from those of the assembly. Fix defects and recheck the affected export.
- Deliver the requested figure and its relevant editable or vector form. For a new analysis, retain the generating code or reproducible project and enough caption or methods information to reconstruct the plotted results. Make paths portable, keep source inputs read-only, and give each output variant a single writer or distinct name. Report what was calculated, the analysis and rendering paths actually used, any material overrides or fallback, what was visually checked, and uncertainties that affect interpretation.
- Keep private inputs and derived lab figures in the approved local output location. Editable figures can embed data. Use synthetic values in repository examples and exclude real lab data, identifiers, and local paths from tracked changes.

When the task changes LabKit application or framework plotting, use its existing product workflow. Use `labkit-app-builder` for substantial App authoring, the scoped App or framework rules for maintenance, and `labkit-scientific-change-guard` when scientific behavior changes. A standalone figure request does not authorize those changes.
