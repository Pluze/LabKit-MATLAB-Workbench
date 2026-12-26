# Link camera and rotation arithmetic

```labkit-change
id: CHG-20261220-angle-products
date: 2026-12-20
type: feat
compatibility: compatible
component: repository
```

## Why

Plane correction needs the tangent of a camera angle. Image segmentation multiplies color samples by a single-precision matrix. Exact rotations also use powers of a complex scalar. Each operation needs shared runtime support.

## What changed

The common Python translator and runtime support elementwise radian tangents of single and double values, including complex angles, products of two compatible real single matrices and nonnegative integer powers of complex scalars. Elementwise extrema with a double scalar preserve a real single array’s precision. Three-dimensional slice assignments inside a cell write the modified tensor back to that cell. Grid interpolation accepts the MATLAB matrix shape of a reduced color tensor on both unit and explicit axes. A non-singleton third dimension is still rejected. Linear vector assignment visits multidimensional indices in the same column-major order as the replacement values.

## Impact

Rebuilt Python packages can apply the same camera projection and color normalization operations as the MATLAB source.

## Compatibility and limits

Complex scalar powers exclude negative and fractional exponents. The new matrix case requires two dimensions and matching inner sizes. The tangent operation does not support integer arrays. Rebuild existing archives to use these operations.
