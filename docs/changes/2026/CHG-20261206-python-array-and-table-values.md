# Preserve array and table semantics in Python Apps

```labkit-change
id: CHG-20261206-python-array-and-table-values
date: 2026-12-06
type: fix
compatibility: compatible
component: repository
```

## Why

Portable Apps need to combine array and table operations with the public App SDK. A function could compile and then fail when a valid two-subscript access received a tensor or an editable Snapshot received a named table.

## What changed

Two-subscript tensor reads and existing-element assignments fold trailing dimensions in column-major order. The final subscript evaluates `end` with the folded extent. Editable named table snapshots retain their tabular form in the proposed `TableCellEdit.Data`, including variable names and column types. Display headings remain independent of variable names, and rejected edits preserve the previous data. Snapshot methods accept literal Name-Value pairs alongside MATLAB named argument syntax. Invalid edit flags have the MATLAB contract error, or a source-located Preflight diagnostic when a numeric literal makes the error statically evident. Named table variables retain column orientation in elementwise arithmetic, so a column can be used directly to recompute another variable after an edit. Qt keeps declared or updated row labels when a refresh omits them, including across row-count changes. Layout preflight checks the declaration of edit flags and callback ownership before building the package.

## Impact

Apps can reuse the same indexing and table-edit patterns across both runtimes. An independently authored thermal expansion App exercised editing a named input column and recomputing named scientific outputs. A source-only follow-up added a derived output column and kept the same event and rendering contract.

## Compatibility and limits

The tensor path covers real numeric and logical arrays. Editable named tables support scalar real numeric, logical, string and cell-backed values. Timetables and editable datetime columns with this presentation path remain outside the verified Python target.

[Python deployment source contract](../../develop/app-authoring/python-deployment.md)
