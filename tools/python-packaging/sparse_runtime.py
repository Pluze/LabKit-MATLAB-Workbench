"""Sparse MATLAB operators. Indices at the call boundary are one-based."""
from array import array
from collections import defaultdict

import numpy as np
from scipy import sparse as sp
from scipy.sparse import linalg as la

from matlab_values import NumericalError, Unsupported


def sparse(*args):
    if len(args) == 1:
        return sp.csc_matrix(np.atleast_2d(args[0]))
    if len(args) == 2:
        return sp.csc_matrix(dimensions(*args))
    if len(args) not in (3, 5):
        raise Unsupported("Expected sparse matrix dimensions or coordinate triplets")
    i, j, values = np.broadcast_arrays(*(np.ravel(arg, order="F") for arg in args[:3]))
    if any(np.any(v < 1) or np.any(v != np.floor(v)) for v in (i, j)):
        raise NumericalError("Sparse indices must be positive integers")
    size = dimensions(*args[3:]) if len(args) == 5 else (int(i.max(initial=0)), int(j.max(initial=0)))
    result = sp.csc_matrix((values.astype(float), (i.astype(int)-1, j.astype(int)-1)), shape=size)
    result.eliminate_zeros()
    return result


def dimensions(m, n):
    if any(v < 0 or int(v) != v for v in (m, n)):
        raise NumericalError("Expected nonnegative integer dimensions")
    return int(m), int(n)


def full(value):
    return value.toarray() if sp.issparse(value) else value


def speye(m, n=None):
    return sp.eye(*dimensions(m, m if n is None else n), format="csc")


def spdiags(values, offset, m, n):
    m, n = dimensions(m, n)
    if np.size(offset) != 1 or int(offset) != offset:
        raise Unsupported("Expected a single diagonal offset")
    d = int(offset)
    length = max(0, min(m + min(d, 0), n - max(d, 0)))
    start = max(0, d if m >= n else -d)
    data = np.ravel(full(values), order="F")
    return sp.diags(data[start:start+length], d, shape=(m, n), format="csc")


def kron(a, b):
    if sp.issparse(a) or sp.issparse(b):
        return sp.kron(a, b, format="csc")
    return np.kron(a, b)


def diag(a, offset=0):
    value = np.asarray(offset)
    if (value.size != 1 or value.dtype.kind not in "iuf" or not np.isfinite(value.item())
            or int(value.item()) != value.item()):
        raise NumericalError("Expected one signed diagonal index")
    k = int(value.item())
    if sp.issparse(a):
        if 1 in a.shape:
            # Build directly from stored entries, including implicit zeros.
            v = a.tocoo()
            pos = v.row + v.col
            size = max(a.shape) + abs(k) if min(a.shape) else abs(k)
            return sp.csc_matrix((v.data, (pos + max(-k, 0), pos + max(k, 0))), shape=(size, size))
        return sp.csc_matrix(a.diagonal(k)[:, None]) if a.shape != (0, 0) else a.copy()
    a = np.asarray(a)
    if a.ndim > 2:
        if any(size != 1 for size in a.shape[2:]):
            raise NumericalError("Expected a vector or matrix for diag", identifier="MATLAB:diag:firstInputMustBe2D")
        a = a.reshape(a.shape[:2])
    if a.ndim < 2 or 1 in a.shape:
        return np.diag(a.ravel(), k)
    return np.diag(a, k)[:, None].copy() if a.shape != (0, 0) else a.copy()


def ichol(matrix, options):
    """Left-looking incomplete Cholesky, dropping by input column one-norm."""
    if options.get("type") != "ict" or set(options) - {"type", "droptol"}:
        raise Unsupported("Expected incomplete Cholesky with threshold dropping")
    a = matrix.tocsc()
    n = a.shape[0]
    threshold = float(options.get("droptol", 0)) * np.asarray(abs(a).sum(axis=0)).ravel()
    # Store each retained entry once. Pending rows point into the CSC
    # arrays and can be released as soon as their pivot has been used.
    rows = [[] for _ in range(n)]
    indices, values, pointers = array("i"), array("d"), [0]
    for j in range(n):
        work = defaultdict(float)
        for k in range(a.indptr[j], a.indptr[j+1]):
            if a.indices[k] >= j:
                work[a.indices[k]] = a.data[k]
        for k, pos in rows[j]:
            ljk = values[pos]
            for offset in range(pos, pointers[k+1]):
                work[indices[offset]] -= values[offset] * ljk
        rows[j].clear()
        if work[j] <= 0:
            raise NumericalError("Nonpositive pivot in incomplete Cholesky factorization")
        pivot = np.sqrt(work.pop(j))
        indices.append(j)
        values.append(pivot)
        for i, v in sorted(work.items()):
            if v and abs(v) >= threshold[j]:
                entry = v / pivot
                rows[i].append((j, len(indices)))
                indices.append(i)
                values.append(entry)
        pointers.append(len(indices))
    return sp.csc_matrix((values, indices, pointers), shape=a.shape)


def iterative(solver, matrix, rhs, tolerance, iterations, first=None, second=None, start=None):
    preconditioner = None
    solves = []
    for factor in (first, second):
        if factor is not None and (sp.issparse(factor) or np.size(factor)):
            if sp.issparse(factor) and factor.nnz == factor.shape[0] and np.all(factor.diagonal()):
                solves.append(lambda v, d=factor.diagonal(): v / d)
            else:
                # Preserve triangular factors without fill from column reordering.
                factor = sp.csc_matrix(factor)
                triangular = (sp.triu(factor, 1).nnz == 0 or sp.tril(factor, -1).nnz == 0)
                if triangular:
                    solves.append(la.splu(factor, permc_spec="NATURAL", diag_pivot_thresh=0).solve)
                else:
                    solves.append(la.factorized(factor))
    if solves:
        def apply(v):
            for solve in solves:
                v = solve(v)
            return v
        preconditioner = la.LinearOperator(matrix.shape, matvec=apply, dtype=float)
    x, info = solver(matrix, np.ravel(full(rhs)), x0=None if start is None else np.ravel(start),
                     M=preconditioner, rtol=float(tolerance), atol=0, maxiter=int(iterations))
    return x[:, None], (0 if info == 0 else 1 if info > 0 else 4)


def pcg(*args):
    return iterative(la.cg, *args)


def bicgstab(*args):
    return iterative(la.bicgstab, *args)


def spfun(function, matrix):
    from matlab_values import invoke_handle
    result = matrix.copy()
    result.data = np.ravel(invoke_handle(function, 1, result.data[:, None]))
    result.eliminate_zeros()
    return result


def dmperm(matrix, *, outputs):
    # A structurally symmetric matrix with nonzero diagonal admits the
    # identity matching. Irreducible diagonal blocks are graph components.
    pattern = sp.csr_matrix(matrix, dtype=bool)
    if (pattern.shape[0] != pattern.shape[1] or not pattern.diagonal().all()
            or (pattern != pattern.T).nnz):
        raise Unsupported("dmperm requires a symmetric pattern and full diagonal")
    count, labels = sp.csgraph.connected_components(pattern, directed=False)
    order = (np.argsort(labels, kind="stable") + 1).astype(float)[None, :]
    boundaries = np.cumsum(np.r_[1, np.bincount(labels, minlength=count)])[None, :].astype(float)
    return (order, order.copy(), boundaries, boundaries.copy())[:outputs]
