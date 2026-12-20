# Preserve complex double columns during horizontal concatenation

```labkit-change
id: CHG-20261220-complex-columns
date: 2026-12-20
type: fix
compatibility: compatible
component: repository
```

## Why

A least-squares fit can combine planar coordinates with real weights. The Python runtime rejected this combination even when every operand had MATLAB class double.

## What changed

The shared row constructor accepts real and complex double matrices together and retains the imaginary parts. The matrix probe checks both signs and rejection of mixed precision.

## Impact

Rebuilt Python packages can construct the design matrix used to align multiple fragments.

## Compatibility and limits

Matrices must have compatible heights. This change does not add mixed-precision complex promotion.
