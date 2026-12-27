# Preserve camera, array and rotation calculations in Python packages

```labkit-change
id: CHG-20261220-angle-products
date: 2026-12-20
type: feat
compatibility: compatible
component: repository
```

## Why

Photograph rectification and matching depend on both geometry and array layout. A dropped imaginary coordinate, a transposed index or a rounded intensity can move a cut and change the chosen neighbor. The shared translator and runtime implement these MATLAB operations so an App can use one source workflow for both targets.

## What changed

The runtime preserves complex coordinates through repetition, column iteration, indexing, page assignment, multiplication and dense linear solves. It supports radian tangents, integer powers of complex scalars, symmetric matrix square roots, single precision matrix products and clipping, and interpolation on a plane obtained by reducing a color tensor. Opposite query vectors sample a Cartesian grid while preserving the precision of the image.

Explicit dimension queries, concatenation, logical arithmetic, products, moving medians, diagonal offsets and grouped extrema follow MATLAB dimension order. Scalar ranges keep their MATLAB storage class, including empty rows. Ordinary whole-number bounds produce double values. Index positions from `find` and `ind2sub` are double, while the values selected by `find` keep their class. Scalar indexing follows the shape of repeated numeric subscripts and preserves explicit rows. Single-pixel inputs support page reads and writes. Two-subscript reads flatten each selector in column order before taking the Cartesian product, including repeated rows or columns of a numeric or logical scalar. Page extrema retain one-based positions, and row and column concatenation ignore trailing singleton axes left by reductions. Cumulative products and sums preserve the scan dimension and saturate integer prefixes before the next operation. Indexed growth preserves the destination class. A single subscript extends a scalar along a row, while two subscripts specify the axis of growth. The first field assignment can create a scalar structure from an empty numeric, logical or cell array. Formatted output distinguishes console character counts from file byte counts.

## Impact

Rebuilding a package lets the original source carry measurements from the camera through layout and report progress on the available console. Package authors can check supported shapes, precisions and errors in the Python packaging guide.

## Compatibility and limits

Dense matrix left division covers nonsingular square and full-column-rank tall double systems. The matrix half power requires finite real symmetric input with nonnegative eigenvalues. Negative and fractional powers of complex scalar bases and integer tangent inputs remain unsupported. A non-singleton third dimension cannot serve as a two-dimensional interpolation grid. Existing archives retain their bundled runtime.
