# Author Apps for Python deployment

```labkit-page
id: develop-app-python-deployment
type: task
audience: app-developer
summary: Author and check LabKit MATLAB App source for optional Python deployment.
```

[Development index](../README.md) | [App development](app-development.md) | [Architecture](architecture.md) | [Release process](../release.md)

Use the same MATLAB App source for the MATLAB and Python targets. The builder evaluates the current MATLAB declarations and translates reachable App functions and supported source-linked LabKit functions. Register new scientific facades with the MATLAB requirements check and declare a compatible range in the App. The Python linker discovers each facade through its MATLAB version metadata. The archive records the declaration hash and the hashes of linked SDK source files. The resulting Python is an App payload built from the selected source closure.

The Python runtime renders the shared layout and appearance declarations, dispatches callbacks, and supplies platform services such as dialogs, graphics, and device access. After changing a formula, label, or layout value within the supported contract, rebuild the App to pick up the MATLAB source change. A new control, graphics behavior, or language construct can require new target support. Check the exact calls with preflight, then compare a representative interaction and result in the rebuilt archive against MATLAB.

If a complete workflow cannot be translated at reasonable cost, keep the App available in MATLAB and omit it from Python distribution. Report the failed Preflight. Never branch to a reduced declaration or omit controls to make the check pass.

## Source contract

| Area | Source convention |
| --- | --- |
| App identity | Give the owning folder one `labkit_*_app.m` entrypoint and one package `definition.m`. Keep the declared entrypoint, primary function, and filename consistent. Use the public Definition and layout constructors. Supply the required Definition metadata, with an `X.Y.Z` App version and a valid `YYYY-MM-DD` update date. A missing display name defaults to the App title. |
| Dependencies | Use fixed calls and handle references so the compiler can resolve them. Keep private helpers in the owning caller's `private` folder and declare the public LabKit facades and their compatibility ranges in Definition. |
| Product behavior | Declare bindings, events, callbacks and renderer factories through the SDK. Keep scientific decisions and export semantics in the App. Use public context and interaction operations for platform behavior. |
| Numeric and cell data | Make row, column, matrix, and empty shapes explicit where they affect results. Use MATLAB indexing and reshape semantics in App code. Preserve cell contents, and account for column-major order when expanding a matrix of cells or indexing an array linearly. |
| Text and records | Keep string and character-vector roles explicit. Use named fields for App state and use tables when the workflow depends on named columns. Exercise the actual types, shapes, and missing values that will pass through callbacks, views, and exports. |
| Platform and archives | Keep bundled resources inside the owning App. Compile against the intended target and dependency profile. Select `--mat-objects` when the workflow needs supported MATLAB object archives. Check native graphics, device libraries, and file formats with the delivered package. |

These conventions apply across Apps. The executable boundary is the compiler for the selected sources and target. A language construct or SDK component can compile while a particular data type, shape, archive property, or platform workflow still needs runtime validation.

## Language and capability boundaries

| Area | Use in a portable App |
| --- | --- |
| Calls and control flow | Use fixed package calls, private helpers, local functions, and supported function handles. Preflight checks reachable branches, loops, exception handling, argument blocks, named options, and requested output counts. Keep every product action reachable on both targets. A platform service can use an equivalent delivery mechanism. For example, a fixed base-workspace result export writes the same named variable to a MAT file in Python. |
| Array semantics | Preserve MATLAB dimensions, one-based indices, column-major linear order, and the distinction between matrix and elementwise operators. Validate empty and missing data alongside ordinary arrays. Use the public facade where the operation already has a documented scientific contract. |
| Data values | Use scalar struct App state. Omitted `CreateState` starts with an empty struct. The App defines its fields, including whether it uses project and session fields. Pass domain values and explicit records across callbacks and renderers. Verify shapes, cell indexing, text forms, table columns, and archive types against the actual workflow. Platform resources enter the App through shared SDK or facade contracts. |
| UI and graphics | Express product structure with Definition and layout nodes. Keep render-time data in the prepared model and bind events through public SDK signatures. Graphics operations need a linked implementation for their specific axes, inputs, and options. |
| Files and devices | Resolve assets within the App source root. Preflight checks the selected dependency profile, while package tests verify import and export formats, target initialization, and device diagnostics. Check device availability through its public facade. |

Snapshot options accept `Name=Value` and literal name/value pairs. `ColumnEditable` takes a logical scalar or a logical row and must match the explicit headings when the row contains multiple flags. A numeric literal in this option fails Preflight at its source location.

For editable table snapshots, use a cell array or a named table with scalar editable cells. Named table columns support real numerics, logicals, strings and scalar cell values. Declare an `OnCellEdited` callback. Preflight validates edit flags and callback ownership declared on `layout.dataTable`. A presenter that enables editing dynamically also needs the callback on its target. The proposed `TableCellEdit.Data` preserves the table's variable names and column storage, including when the displayed headings differ. The App owns whether to accept the edit and how to update state. Editable timetables and editable datetime columns remain outside this target contract.

A supported operation can still reject a particular argument form. For example, a function name alone does not establish support for every option, result class, graphics object, or serialized data type. The [packaging manual](../../../tools/python-packaging/README.md) documents implemented cases and their verification commands.

## Check the intended build

Run `buildtool codecheck` from the LabKit checkout in MATLAB for the repository's MATLAB source rules. Run the Python preflight from a shell at the checkout root with uv installed. The checks share the App source contract. MATLAB Codecheck runs within Base MATLAB, and Python preflight uses the same compiler and linker as packaging.

```sh
export UV_PROJECT_ENVIRONMENT="$(mktemp -d "${TMPDIR:-/tmp}/labkit-build.XXXXXX")/venv"
export PYTHONDONTWRITEBYTECODE=1
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --check-source --each --app labkit_CIC_app
```

For an independent checkout, replace `--app labkit_CIC_app` with `--app-root /path/to/owning-app-folder`. Repeat either option to check several Apps. Add `--with-runtime` for a host-matched embedded target and `--mat-objects` for the MATLAB-object profile. For a shared archive, also run the selected check with `--each` omitted so the builder validates the combined selection. Keep private source, reports, and packages in the authorized workspace.

The independent check prints one JSON result per App. Inspect `diagnostic` for a failed result and use `phase`, `location`, `code`, and `symbol` when provided. Resolve parse and declaration failures at the reported source. Fix invalid or incompatible facade requirements at the requirements declaration. An unlinked call requires a supported expression or a shared target implementation with tests. Regenerate the package from MATLAB sources after correcting the issue.

### Diagnose a failed source check

Reproduce the first diagnostic with the same package profile. Identify the distinct operation, argument forms, output counts and data classes required by reachable callers. A large number of calls can share one missing implementation. A single call can also require several contracts. For example, reading an image into three outputs needs separate pixel, palette and transparency values. Comparing the displayed picture alone misses lost transparency.

For a shared implementation, link a small MATLAB probe and compare its outputs and error cases against native results. Run the original App check again to locate the next unsupported operation. Keep source linkage, archive construction and workflow equivalence separate in the evidence. If a complete translation is impractical, document the remaining semantic gaps, attempted implementations, verification cost and evidence needed for reconsideration. Distribution eligibility does not change the result of a failed source check.

For an interactive check, use **Package Checked** with a Python target in the MATLAB Launcher. The session log shows each source check before packaging starts. The final archive is produced through the same compiler and packaging path as the CLI.

## Verify behavior in the delivery environment

Build the same selection without `--check-source --each` and extract the ZIP outside the source tree. Run `launcher.py --check` with the intended Python or pass `--check` to the included platform script. Open the App through the same root entry without that flag. For a scientific workflow, compare representative inputs, parameter changes, errors, and exports with the MATLAB run. Check field names, units, shapes, and values. Use independent reference results when validating a scientific computation. For release archives, use the native platform rehearsal described in the [release process](../release.md).

Check the extracted App against the native MATLAB window in the light appearance at a comfortable width and a narrower width. Exercise view changes, data loading, validation and recovery, and any editing the App exposes. Compare which controls are available, how plots and legends fit, and what happens after a resize, a cancelled edit, or a reopened project. For interactive plots, check the committed selection and the visible instructions as well as the exported data.
