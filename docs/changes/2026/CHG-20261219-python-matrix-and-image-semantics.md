# Preserve matrix pages, transparency and callback results in Python packages

```labkit-change
id: CHG-20261219-python-matrix-and-image-semantics
date: 2026-12-19
type: feat
compatibility: compatible
component: repository
```

## Why

An unsupported array operation could block a complete workflow. A linked call could also change a row into a column, composite away an alpha channel or request a value from a callback that only reports progress.

## What changed

The shared compiler and runtime handle page rotation and multiplication, column-major indexing, static calls, requested output counts, explicit random streams and selected matrix, contour and graph operations. PNG reads with three outputs preserve separate color and transparency values.

## Impact

App authors can use these operations in the same MATLAB entry and verify the generated archive with the same input. A failed source check remains visible until the required capability is implemented.

## Compatibility and limits

Only the documented input forms are supported. For example, contour extraction accepts binary planes at half intensity and the linked eigensolver expects Hermitian matrices. Successful linking does not establish numerical or workflow equivalence. See [Python deployment](../../develop/app-authoring/python-deployment.md).
