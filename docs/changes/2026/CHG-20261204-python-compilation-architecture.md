# Compile LabKit MATLAB Apps for a shared Python runtime

```labkit-change
id: CHG-20261204-python-compilation-architecture
date: 2026-12-04
type: feat
compatibility: compatible
component: repository
```

## Why

LabKit needed a delivery target for users without a MATLAB installation. A native port demonstrated that the target could reproduce CIC, but keeping a second copy of each App would require synchronizing scientific decisions, callbacks, and UI behavior. Executing MATLAB to export a declaration proved useful for comparison, while a source evaluator made the build independent of MATLAB. The accepted design limits compatibility to the language and public capabilities used by LabKit Apps.

The native CIC port served as a comparison for scientific and interaction parity. App-specific runtime routes and a broad fixed runtime payload were useful for early probes but duplicated behavior or pulled in capabilities outside the selected closure. The delivered path uses the same declarative SDK and linker for each App and derives payload membership from actual references. Extending this design calls for a target implementation of the public contract and workflow evidence for that target.

## What changed

The compiler parses MATLAB source, evaluates the product declaration, and links the reachable functions, callbacks, renderers, and assets. Generated Python uses shared SDK implementations for layout, state, events, snapshots, and graphics. Public scientific facades either link shared MATLAB implementations or use target adapters tested against the published behavior. Shared runtime modules own numerical operations, data types, filesystem, and platform services according to their behavior. A package includes the optional capabilities its App code reaches.

## Impact

Fix App behavior in its owning MATLAB source and regenerate the package. Fix target-wide differences in shared compiler, SDK, or runtime code. An independent App can build from its own source root using the same public SDK and compiler as repository Apps. The synthetic Force Impulse workflow verified that changes to defaults, callbacks, results, a private helper, a formula, and an asset could be regenerated without adding a compiler rule.

## Compatibility and limits

The supported source contract is narrower than general MATLAB execution. Native GUI, MAT and FIG data formats, and device operations depend on target capability. Scientific and interaction parity are established by workflow. Near-tied Focus Stack indices can differ due to floating-point convolution roundoff.

[App architecture](../../develop/app-authoring/architecture.md) · [Python deployment source contract](../../develop/app-authoring/python-deployment.md)
