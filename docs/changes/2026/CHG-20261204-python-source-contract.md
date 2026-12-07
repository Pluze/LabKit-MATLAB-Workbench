# Check App source contracts for both deployment targets

```labkit-change
id: CHG-20261204-python-source-contract
date: 2026-12-04
type: feat
compatibility: compatible
component: repository
```

## Why

An App can satisfy MATLAB's general language rules while depending on behavior unavailable in a Python package. The MATLAB source guard needs to remain usable in Base MATLAB. The Python compiler needs to communicate unsupported App constructs before delivery, with enough information for an independent developer to make the repair.

An independent App passed Preflight and archive verification, then failed at runtime when updating a named table variable. The source was valid in MATLAB. That failure established the need to test actual callback and data compositions from the delivered package in addition to source admission. Unknown combinations are a reason to add a shared regression at the failing boundary.

## What changed

Codecheck checks App source ownership, including the entrypoint and Definition layout. Python preflight uses the production parser, declaration evaluator and linker to check the selected Apps and target. It resolves fixed symbols and private helpers, checks facade requirements and asset ownership, and reports unsupported source with source locations where available. Source path lookup reports case mismatches on both case-sensitive and case-insensitive filesystems.

## Impact

App developers can check individual external roots or a combined package selection and resolve diagnostics at the owning source. App changes can reuse existing language and SDK capabilities without adding App names to the compiler. CI checks the public App inventory and exercises isolated packages. Independent and native-reference fixtures validate the shared contract and its evolution.

## Compatibility and limits

Build-time acceptance covers source, linkage, and target requirements. Data-dependent correctness, graphics interaction, and platform behavior require the corresponding workflow tests. Codecheck and Python preflight are separate executables with complementary checks.

[Codecheck](../../develop/tools/codecheck.md) · [Python deployment source contract](../../develop/app-authoring/python-deployment.md)
