# Preserve pixel coordinates and single precision in image mask calculations

```labkit-change
id: CHG-20261220-linear-subscripts
date: 2026-12-20
type: fix
compatibility: compatible
component: repository
```

## Why

On the locked Python runtime, converting a long column of distinct linear indices could repeat coordinates after the first block. This truncated large masks even when image import preserved every pixel. Background normalization also failed on two single-precision matrices.

## What changed

The shared Python implementation of `ind2sub` extracts each coordinate in column-major order by integer division and remainder. Matrix tests compare the full coordinate arrays for two and three dimensions. Right division of two real single matrices now preserves their precision for a nonsingular square divisor with matching columns.

## Impact

Rebuilt Python packages preserve distinct locations when extracting large connected regions, including transparent puzzle fragments. They can normalize foreground colors using single precision.

## Compatibility and limits

The supported input domain, one-based indexing and output shapes are unchanged. Existing archives require rebuilding to include this correction.
