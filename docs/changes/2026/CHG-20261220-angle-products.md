# Link radian tangents and single-precision matrix products

```labkit-change
id: CHG-20261220-angle-products
date: 2026-12-20
type: feat
compatibility: compatible
component: repository
```

## Why

Plane correction needs the tangent of a camera angle. Image segmentation multiplies color samples by a single-precision matrix. The compiler lacked the first operation and the linked runtime rejected the second.

## What changed

The common Python translator and runtime support elementwise radian tangents of single and double values, including complex angles, and products of two compatible real single matrices.

## Impact

Rebuilt Python packages can apply the same camera projection and color normalization operations as the MATLAB source.

## Compatibility and limits

The new matrix case requires two dimensions and matching inner sizes. The tangent operation does not support integer arrays. Rebuild existing archives to use these operations.
