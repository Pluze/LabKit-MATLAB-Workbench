# Route required CI by validation impact

```labkit-change
id: CHG-20261207-validation-impact-routing
date: 2026-12-07
type: perf
compatibility: compatible
component: repository
```

## Why

Launcher and other isolated MATLAB edits could trigger every MATLAB and Python platform. The binary App-or-full route did not capture catalog ownership, facade consumers, or the source actually used in Python packages.

## What changed

Required CI combines MATLAB, Python, and documentation evidence independently. MATLAB uses the same changed-path catalog as local validation. Scientific facade changes include the definition and workflow tests of Apps that declare them. Python uses the packager's linked source and facade requirements, with a separate route for cross-platform runtime, device and distribution changes.

## Impact

Bounded changes run fewer unrelated jobs and report their selected evidence. Repository policy and CI Gate still apply to every PR.

## Compatibility and limits

Unknown impact falls back to full validation. A missing declared MATLAB test remains a validation error. Interactive devices and native manual checks retain their existing validation boundaries.

[Testing guide](../../develop/testing.md)
