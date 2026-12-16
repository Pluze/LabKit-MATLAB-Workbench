# T-Test Wizard

```labkit-page
id: app-ttest-wizard
type: landing
audience: app-user
summary: Compare two or more numeric groups against a designated reference group and draw a publication-oriented mean and standard-deviation plot.
```

T-Test Wizard captures numeric categories, compares selected categories against a chosen reference, and draws a mean-and-standard-deviation or box plot. It initially uses the first category as reference and includes every other category.

![T-Test Wizard with synthetic data showing box plots for reference and treatment groups](../../../../../tools/docs/assets/ttest-wizard-workbench.webp)

Use **Source data** and **Edit groups** to prepare observations and **Run tests** to compare groups. The workspace shows the source values in **Data**, group definitions in **Categories**, and results in **Plot**. Adjust **Plot appearance** or use **Export** to save the tables.

## Open T-Test Wizard

From the LabKit launcher, select **T-Test Wizard** and choose **Open Selected App**. From a source checkout, run:

```matlab
labkit_TTestWizard_app
```

The App requires Base MATLAB and the LabKit App Framework. It does not require Statistics and Machine Learning Toolbox.

## Workflow

Use the four pages on the left to prepare, run, and export a comparison:

1. **Source data** — open a table or paste observations.
2. **Edit groups** — assign selected values to categories.
3. **Run tests** — choose the reference and comparison categories, run the t-test, and review result rows.
4. **Plot appearance** — adjust the presentation of the completed comparison plot.
5. **Export** — save all group observations and result rows as separate CSVs.

The right workspace has three user-selectable pages:

- **Data** keeps the opened source table above the editable analysis table, each using half of the workspace.
- **Plot** gives the completed statistical figure the full workspace.
- **Categories** provides the full-width name, order, sample count, and comparison editor; choose its reference and batch actions under **Run tests**.

Changing data or test settings does not silently recalculate the plot. A compact status beside the plot controls reports **OUT OF DATE** until **Run / refresh comparisons** is used again. The short **What will run** and **Result family** summaries stay compact so the result table and plot controls receive most of the vertical space.

## Add Groups From A Table

The Data step accepts `.csv`, `.tsv`, `.xlsx`, and `.xls`. Workbook worksheets can be selected from the dropdown. Headers and labels remain visible in the source grid.

For each group:

1. select its numeric cells;
2. leave **Source selection to** at `(new group)`, or choose an existing group;
3. choose **Add selected source cells**;
4. repeat for every additional group.

Finite numeric cells and numeric text are accepted. Blank and label cells are skipped with a visible count. `NaN` and infinities block that selection until they are excluded or corrected. Opening another file replaces the source grid but keeps all groups already captured.

For a new group, the App proposes a name from the nearest useful header above the selection. It follows merged-style headings to the left and combines up to two useful levels, such as `Treatment A - Metric Y`. Dates, row numbers, and numeric summary cells are not used as names. The proposed label remains editable in the analysis table.

The lower analysis table uses one row per observation:

| Column | Meaning |
| --- | --- |
| Group | Editable category label; repeated labels belong to one group |
| Value | One finite numeric observation |

Type or paste directly into either column. Blank rows are available for manual entry without a source file. New categories initially follow their first appearance in this table. The **Categories** workspace page provides a category-level preview with the name, position, comparison checkbox, and sample count. Edit a name there to rename the whole category without rewriting observations. Enter a new integer position to move that category in the data and plot order; the reference remains the same and within-category observation order is preserved.

To relabel many observations at once, select their rows in the analysis table, choose an existing category under **Selected data rows to**, and use **Change selected rows**. Alternatively choose `(new group)` and enter **New category name** to create the destination. Moving observations appends them to the destination in their current order; review paired correspondence before running a paired test. Selection is committed when the completed table selection changes, so dragging across a range does not repeatedly rebuild the App while the pointer is still moving. Use **Delete selected rows** to remove only the selected observations; if every observation in a group is deleted, that empty group is removed. **Clear all data** remains the separate full-reset action.

For whole-category batch changes, enter names separated by `|` in **Batch names**, inspect the list, then choose **Rename all in displayed order**. The list must contain exactly one nonempty name per existing category, and names must be unique ignoring case. **Add empty categories** uses the same field to create new destinations before adding observations. These empty categories remain available while other observations are edited or moved; exclude them from comparisons until they contain enough samples.

## Choose The Tests

Choose **Reference category**, then use **Compare** in the category table to include or exclude the other categories. The reference is always included regardless of its Compare checkbox. Removing an explicitly chosen reference disables running until an existing reference is chosen. A category name change follows the selected reference automatically.

One selected method is applied to every selected comparison:

| Choice | Calculation and use |
| --- | --- |
| Independent t-test — Welch | Independent groups without an equal-variance assumption; default |
| Independent t-test — equal variances | Pooled-variance independent test |
| Paired t-test | Row-by-row differences between the reference and each selected comparison group |

The Question dropdown offers two-sided, reference greater than comparison, or reference less than comparison alternatives. Difference direction is always:

```text
reference group minus comparison group
```

Alpha defaults to `0.05`. No multiple-comparison correction is applied. The App reports each requested t-test exactly as configured; whether correction, ANOVA, a mixed model, or another method is scientifically appropriate remains the user's responsibility.

Every selected group needs at least two finite observations. Paired testing additionally requires each comparison group to have the same length as the reference group. Pairing follows displayed row order and is never inferred from a filename, header, or equal length.

## Plot Style

The plot uses the copied completed-result observations, not live editor values. Choose **Mean bars with SD** or **Box plot** without recalculating the tests. Both styles use numeric y-axis ticks, ordinary horizontal x-axis tick labels, and the same annotation geometry. Comparison brackets are legend-excluded annotation lines, allowing Figure Studio to apply its standard reference-line weight independently from data, uncertainty, boundary, and axes strokes. Figure Studio can adjust typography and label presentation after the plot is popped out.

Read the bars as follows:

- one pastel bar per group;
- bar height equal to the group mean;
- dark, capped sample-standard-deviation error bars;
- a zero-anchored y-axis for all-positive or all-negative bars, including after wheel or toolbar zoom;
- black boxed axes on a white background;
- Helvetica labels and no grid;
- stacked brackets between the reference and each successful comparison, at their current display positions;
- significance shorthand on each bracket.

The first four colors are soft green, orange, blue, and yellow; the palette cycles for additional groups. The box style uses the same group colors with subtler fill, dark outlines, whiskers, and medians. When individual values are shown, the box chart's own outlier markers are suppressed so observations are not drawn twice. Optional controls overlay individual values, hide SD bars on bar plots, hide brackets, and edit the title or y-axis label.

Initial limits include bars or boxes, visible individual values, error bars, and significance brackets. Each completed **Run / refresh comparisons** fits the new result family. Moving a category to a new position updates plot order and fits that categorical layout without rerunning statistics. Renaming categories or changing comparison membership keeps the previous result snapshot visible but marks it out of date. **Reset plot view** recomputes that fitted viewport without rerunning the tests or changing project data. Switching between bar and box coordinate grammars also accepts the new style's fitted limits; point, summary, p-value, title, label, and other presentation redraws preserve the user's current zoom.

Right-click a plot and choose **Open axes in new figure** for a standalone MATLAB figure, or use **LabKit ▾ > Copy Main Plots** to copy the current plot page. The popout can be passed to [Figure Studio](../../labkit-core/figure-studio/README.md) for further visual styling without recalculating the tests.

## Results

**Run / refresh comparisons** creates one immutable result snapshot per selected non-reference category. Each row reports:

- comparison and reference labels;
- sample counts;
- group means;
- reference-minus-comparison difference;
- t statistic, degrees of freedom, and exact p-value;
- `NS`, `*`, `**`, `***`, or `****`;
- stable success or failure status.

The thresholds used for the shorthand plot labels are:

| Label | Rule |
| --- | --- |
| `NS` | `p >= alpha` |
| `*` | `p < alpha` |
| `**` | `p < 0.01` |
| `***` | `p < 0.001` |
| `****` | `p < 0.0001` |

The exact p-value remains available in the result table and CSV. Editing groups or test settings afterward does not rewrite the completed family; rerun to create a new family.

## CSV Outputs

**Export group data CSV** writes one group per column and pads unequal groups with blank cells:

```csv
Row,Reference,Treatment 1,Treatment 2
1,1.2,1.8,1.1
2,1.4,1.7,1.2
```

**Export comparison results CSV** writes one row per selected comparison group. Columns are:

```text
Test, Alternative, Alpha, Reference Group, Comparison Group,
N Reference, N Comparison, N Pairs,
Mean Reference, SD Reference, Mean Comparison, SD Comparison,
Difference Reference-Comparison, SE, T, DF, P,
CI Lower, CI Upper, Significance, Status, Message
```

The imported source is never modified or overwritten.

## Programmatic Use

Run a complete first-versus-each family without opening the GUI:

```matlab
groups = struct( ...
    "label", {"Reference", "Treatment 1", "Treatment 2"}, ...
    "values", {[1.2 1.4 1.3], [1.8 1.7 2.0], [1.1 1.2 1.4]});
options = struct( ...
    "method", "welch", ...
    "alternative", "two_sided", ...
    "alpha", 0.05);
results = ttest_wizard.testRun.runGroupTTests(groups, options);
```

[`runGroupTTests`](../../../../reference/api/ttest_wizard/testRun/runGroupTTests.html) returns one canonical [`runTTest`](../../../../reference/api/ttest_wizard/testRun/runTTest.html) result per later group.

The calculation evaluates the selected Student-t tail directly, preserving small representable p-values for large finite statistics. Two-sided values are symmetric under swapping group order. Values below floating-point range can still underflow to zero.

## Assumptions And Limitations

- Observations must share a meaningful measurement unit.
- Independent tests assume independence within and between groups.
- Paired tests use the displayed row order for every reference-versus-comparison pair.
- The App does not infer experimental units, exclusions, independence, biological replication, or the correct statistical model.
- No multiple-comparison correction, ANOVA, nonparametric test, regression, or mixed model is performed.
- Plot shorthand does not replace the exact p-value or establish scientific importance.

## Related Documentation

- [Statistics Apps](../README.md)
- [Scientific CSV Exchange](../../../../develop/data-design/scientific-csv.md)
- [Figure Studio](../../labkit-core/figure-studio/README.md)
- [App Framework](../../../../develop/framework/README.md)
