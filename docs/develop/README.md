# Develop LabKit

```labkit-page
id: develop
type: landing
audience: app-developer
summary: Build or extend Apps, work on shared code, test changes, maintain documentation, use source tools, and prepare releases.
```

Start with an [existing App](../use/apps/README.md) to see the workflow. If you need a different result, decide how much of that workflow you want to own.

## From a Script to a Desktop App

1. **Read and analyze data.** The [Gamry reader](libraries/dta/README.md) returns frequency in Hz and impedance magnitude in ohms for EIS scans. A batch script can use those arrays directly. The [biosignal library](libraries/biosignal/README.md) supports channel selection, filtering, event alignment, and segment measurements.
2. **Give a colleague an interface.** The [trace viewer tutorial](app-authoring/complete-app.md) connects a file reader, plot, and export action. You supply the calculation, units, validation rules, and results. The [App SDK](framework/README.md) provides layout, callback dispatch, dialogs, and session logging.
3. **Choose where the App lives.** Public Apps live under `apps/`. For an independent App, point `LABKIT_PRIVATE_APP_ROOTS` at your own repository. Keep source, data policy, tests, and release history there. [Private Apps](private-apps.md) explains discovery and packaging without a fork. Check [dependency ranges](framework/compatibility/contracts.md) and rerun your workflows when upgrading LabKit.
4. **Deliver the result.** Launch natively in MATLAB or [package selected Apps](tools/deployment.md). For a Python build, follow the [CIC preflight example](app-authoring/python-deployment.md#check-the-intended-build), build the ZIP, and compare the extracted workflow with MATLAB. The compiler supports a subset of MATLAB and LabKit calls. New controls and file types may require target-specific work.

## Improve the Shared Project

[Follow a scientific change](app-authoring/architecture.md#from-requirement-to-release) to see how maintainers and coding agents use the same contracts and verification tools. To propose a format, correction, or workflow, [describe the expected result](https://github.com/Pluze/LabKit-MATLAB-Workbench/blob/main/.github/SUPPORT.md) with units and a minimal synthetic example. Keep laboratory records and private implementation details out of public reports.

## Choose A Development Task

| Task | Page |
| --- | --- |
| Understand repository and package ownership | [Architecture](app-authoring/architecture.md) |
| Create or refactor an App | [App development](app-authoring/app-development.md) and [complete App tutorial](app-authoring/complete-app.md) |
| Check App source for optional Python deployment | [Python deployment](app-authoring/python-deployment.md) |
| Use or extend the App SDK | [App Framework](framework/README.md) |
| Work with reusable image, thermal, DTA, RHS, biosignal, Mark-10, or NI-DMM code | [Public API reference](../reference/README.md) and its linked module guides |
| Exchange simple scientific tables or gradually improve an App CSV export | [Scientific CSV exchange](data-design/scientific-csv.md) |
| Work with an ignored private App repository | [Private Apps](private-apps.md) |
| Select tests, GUI checks, or CI scope | [Testing](testing.md) |
| Call source-checkout packaging, profiling, codecheck, or documentation tools | [Developer tools](tools/README.md) |
| Maintain documentation sources and the generated site | [Documentation system](documentation.md) |
| Choose versions, tags, release notes, and assets | [Release process](release.md) |

For function arguments and return values, see [Reference](../reference/README.md). To understand an earlier design decision, see [Changes](../changes/README.md).
