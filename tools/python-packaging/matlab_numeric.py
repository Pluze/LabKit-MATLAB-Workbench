"""Numerical algorithms linked by translated MATLAB calls."""
from itertools import combinations as choose
from math import comb, isfinite, prod
from numbers import Real

import numpy as np

from matlab_dimensions import first_nonsingleton_axis, matlab_shape
from matlab_numeric_values import floating_spacing, real_double_matrix
from matlab_subset import named_arguments
from matlab_values import AnonymousFunction, cell_literal_rows, MISSING, NumericalError, Unsupported, invoke_anonymous, vector


def tangent(value):
    """Elementwise tangent in radians, preserving MATLAB floating-point class."""
    # Plain integer literals have MATLAB class double. Typed integers do not.
    data = np.asarray(float(value) if type(value) is int else value)
    if data.dtype not in (np.float32, np.float64, np.complex64, np.complex128):
        raise Unsupported("tan requires single or double angles in radians")
    return np.tan(data)


def gradient(value, *, outputs):
    data = numeric_pages(value)
    if data.ndim > 2 or data.dtype.kind not in "fc":
        raise Unsupported("gradient requires a floating-point vector or two-dimensional matrix")
    if not data.size:
        change = np.zeros_like(data)
        return change if outputs == 1 else (change, change.copy())
    if data.ndim < 2 or 1 in data.shape:
        if outputs == 2:
            raise NumericalError("gradient of a vector returns one output")
        if data.size == 1:
            return np.zeros_like(data)
        return np.gradient(data, axis=first_nonsingleton_axis(data.shape))
    dx = np.gradient(data, axis=1)
    if outputs == 1:
        return dx
    return dx, np.gradient(data, axis=0)


def color_triplets(image):
    data = np.atleast_2d(image)
    if data.ndim not in (2, 3) or data.shape[-1] != 3 or data.dtype.kind != "f":
        raise Unsupported("Expected floating-point color triplets")
    if not np.all(np.isfinite(data)) or np.any((data < 0) | (data > 1)):
        raise Unsupported("Color triplets must be finite values in [0, 1]")
    return data


def rgb_to_hsv(image):
    data = color_triplets(image)
    red, green, blue = np.moveaxis(data, -1, 0)
    value = data.max(axis=-1)
    spread = value - data.min(axis=-1)
    scale = np.where(spread == 0, 1, spread)
    hue = np.select([value == red, value == green],
                    [(green - blue) / scale, 2 + (blue - red) / scale],
                    default=4 + (red - green) / scale)
    saturation = np.divide(spread, value, where=value != 0, out=np.zeros_like(value))
    return np.stack((np.mod(hue / 6, 1), saturation, value), axis=-1).astype(data.dtype)


def hsv_to_rgb(image):
    data = color_triplets(image)
    hue, saturation, value = np.moveaxis(data, -1, 0)
    sector = (hue * 6)[..., None]
    offsets = np.array([5, 3, 1], dtype=data.dtype)
    distance = np.mod(sector + offsets, 6)
    chroma = np.clip(np.minimum(distance, 4 - distance), 0, 1)
    return (value[..., None] * (1 - saturation[..., None] * chroma)).astype(data.dtype)


def mesh_grid(x, y=None):
    if y is None:
        y = x
    axes = [np.asarray(axis).ravel(order="F") for axis in (x, y)]
    if any(axis.dtype.kind not in "iuf" for axis in axes):
        raise Unsupported("meshgrid currently links two real coordinate vectors")
    return tuple(np.meshgrid(*axes))


def fill_missing(value, method, option, boundary):
    if (method, option, boundary) != ("linear", "EndValues", "nearest"):
        raise Unsupported("fillmissing links linear vector interpolation with nearest endpoints")
    data = np.asarray(value)
    if not data.ndim:
        return value
    flat = vector(value)
    missing = np.isnan(flat)
    known = ~missing
    result = flat.copy()
    if missing.any() and known.any():
        positions = np.arange(len(flat))
        result[missing] = np.interp(positions[missing], positions[known], flat[known])
    return result.reshape(data.shape)


def in_polygon(x, y, vertices_x, vertices_y):
    x, y = np.asarray(x), np.asarray(y)
    vx, vy = np.asarray(vertices_x), np.asarray(vertices_y)
    if x.shape != y.shape or vx.size != vy.size or not all(
            part.dtype.kind in "iuf" for part in (x, y, vx, vy)):
        raise NumericalError("Polygon coordinates must be paired real arrays")
    if not all(np.isfinite(vertices).all() for vertices in (vx, vy)):
        raise Unsupported("inpolygon currently links one finite vertex loop")
    flat_x, flat_y = x.ravel(), y.ravel()
    winding = np.zeros(x.size, dtype=np.int32)
    boundary = np.zeros(x.size, dtype=bool)
    vertices = np.column_stack((vx.ravel(order="F"), vy.ravel(order="F"))).astype(float)
    for (x1, y1), (x2, y2) in zip(vertices, np.roll(vertices, -1, axis=0), strict=True):
        candidates = np.flatnonzero((min(y1, y2) <= flat_y) & (flat_y <= max(y1, y2)))
        px, py = flat_x[candidates], flat_y[candidates]
        horizontal = (x2 - x1) * (py - y1)
        vertical = (y2 - y1) * (px - x1)
        cross = horizontal - vertical
        # The cross-product error scales with the two products being subtracted.
        tolerance = 4 * np.finfo(float).eps * (np.abs(horizontal) + np.abs(vertical))
        boundary[candidates] |= (np.abs(cross) <= tolerance) & (min(x1, x2) <= px) & (px <= max(x1, x2))
        if y1 < y2:
            winding[candidates] += (py < y2) & (cross > 0)
        elif y2 < y1:
            winding[candidates] -= (py < y1) & (cross < 0)
    return ((winding != 0) | boundary).reshape(x.shape)


def interpolate_grid(*args):
    if len(args) in (5, 6) and not isinstance(args[3], str):
        args = (*args, "linear", np.nan) if len(args) == 5 else (*args, np.nan)
    if len(args) in (4, 5):
        values, x_query, y_query, method, *fill = args
        outside = fill[0] if fill else np.nan
    elif len(args) == 7:
        x, y, values, x_query, y_query, method, outside = args
    else:
        raise Unsupported("interp2 requires linear interpolation on an explicit or unit grid")
    if method not in ("linear", "nearest") or not isinstance(outside, Real):
        raise Unsupported("interp2 currently links bilinear coordinates with scalar extrapolation")
    # A channel reduction can leave trailing singleton axes in storage.
    # Leading or interior singleton axes still participate in MATLAB size.
    grid = np.asarray(values)
    shape = matlab_shape(grid)
    if len(shape) != 2:
        raise NumericalError("Interpolation requires a matrix.")
    grid = grid.reshape(shape)
    if len(args) != 7:
        rows, columns = shape
        x, y = np.arange(1, columns + 1), np.arange(1, rows + 1)
    x, y = (np.asarray(axis, dtype=float).ravel(order="F") for axis in (x, y))
    if (grid.shape != (y.size, x.size) or grid.dtype.kind not in "iuf" or
            any(axis.size < 2 or not np.isfinite(axis).all() or not np.all(np.diff(axis) > 0)
                for axis in (x, y))):
        raise NumericalError("Interpolation requires a matrix and two increasing sample axes.")
    qx, qy = np.asarray(x_query), np.asarray(y_query)
    if (qx.dtype == np.float32) != (qy.dtype == np.float32):
        raise NumericalError("Interpolation query coordinates must have matching precision.")
    sx, sy = matlab_shape(qx), matlab_shape(qy)
    if sx != sy:
        # Opposite vector orientations request a grid, with X along columns.
        # A scalar and a vector also describe a one-row or one-column grid.
        if len(sx) != 2 or len(sy) != 2 or not (sx[0] == sy[1] == 1 or sx[1] == sy[0] == 1):
            raise NumericalError("Expected matching query arrays or opposite query vectors.")
        qx, qy = qx.reshape(1, -1), qy.reshape(-1, 1)
    elif qx.shape != qy.shape:
        qx, qy = qx.reshape(sx), qy.reshape(sy)

    def intervals(axis, query):
        lower = np.clip(np.searchsorted(axis, query, side="right") - 1, 0, axis.size - 2)
        weight = (query - axis[lower]) / (axis[lower + 1] - axis[lower])
        valid = (query >= axis[0]) & (query <= axis[-1])
        return lower, weight, valid

    def blend(first, last, weight):
        with np.errstate(invalid="ignore", over="ignore"):
            mixed = (1 - weight) * first + weight * last
        return np.where(weight == 0, first, np.where(weight == 1, last, mixed))

    cols, wx, valid_x = intervals(x, qx)
    rows, wy, valid_y = intervals(y, qy)
    if method == "nearest":
        sampled = grid[rows + (wy >= .5), cols + (wx >= .5)]
        result = np.where(valid_x & valid_y, sampled, outside)
    else:
        above = blend(grid[rows, cols], grid[rows, cols + 1], wx)
        below = blend(grid[rows + 1, cols], grid[rows + 1, cols + 1], wx)
        result = np.where(valid_x & valid_y, blend(above, below, wy), outside)
    if grid.dtype.kind == "f":
        result = result.astype(grid.dtype, copy=False)
    return result[()] if not result.ndim else result


def cumulative_min(value, dimension=None, missing=None):
    return cumulative_max(value, dimension, missing, minimum=True)


def cumulative_max(value, dimension=None, missing=None, *, minimum=False):
    data = np.asarray(value)
    if data.dtype.kind not in "biuf":
        raise Unsupported("cummax requires real numeric or logical input")
    if isinstance(dimension, str) and missing is None:
        dimension, missing = None, dimension
    shape = matlab_shape(value)
    if dimension is None:
        axis = first_nonsingleton_axis(shape)
    elif isinstance(dimension, Real) and np.isfinite(dimension) and dimension >= 1 and int(dimension) == dimension:
        axis = int(dimension) - 1
    else:
        raise Unsupported("cummax requires a positive integer dimension")
    if missing not in (None, "omitnan", "includenan"):
        raise Unsupported("cummax requires omitnan or includenan")
    if axis < len(shape):
        if minimum:
            operation = np.minimum if missing == "includenan" else np.fmin
        else:
            operation = np.maximum if missing == "includenan" else np.fmax
        data = operation.accumulate(data.reshape(shape), axis=axis)
    return data.reshape(np.shape(value))[()]


def convolve_vector(value, kernel, shape="full"):
    data, weights = np.asarray(value), np.asarray(kernel)
    if (shape not in ("full", "same", "valid") or any(
            item.ndim > 2 or item.ndim == 2 and 1 not in item.shape or item.dtype.kind not in "iuf"
            for item in (data, weights))):
        raise Unsupported("conv requires real vectors and the full, same or valid shape")
    dtype = np.float32 if np.dtype("float32") in (data.dtype, weights.dtype) else float
    if shape == "valid" and (not weights.size or data.size < weights.size):
        result = np.empty(0, dtype=dtype)
    elif not data.size or not weights.size:
        return np.empty(0)
    else:
        mode = "valid" if shape == "valid" else "full"
        result = np.convolve(data.ravel().astype(dtype, copy=False),
                             weights.ravel().astype(dtype, copy=False), mode=mode)
    if shape == "same":
        start = weights.size // 2
        result = result[start:start + data.size]
    # Full convolution follows the longer input in MATLAB R2025a,
    # with equal lengths following the second input.
    oriented = weights if shape == "full" and weights.size >= data.size else data
    return result[:, None] if oriented.ndim == 2 and oriented.shape[1] == 1 else result


def next_power_exponent(value):
    data = np.asarray(value)
    if data.dtype.kind not in "iuf" or not np.isfinite(data).all():
        raise Unsupported("nextpow2 requires finite real values")
    if data.dtype.kind in "iu" and (np.any(data > 2**53) or np.any(data < -2**53)):
        raise Unsupported("nextpow2 integer input exceeds exact double precision")
    fraction, exponent = np.frexp(np.abs(data.astype(float)))
    result = (exponent - (fraction == .5)).astype(float)
    return result[()]


def fft_values(value, length=None, dimension=None, *, inverse=False):
    data = np.asarray(value)
    if data.ndim > 2 or data.dtype.kind not in "biufc":
        raise Unsupported("FFT requires a numeric vector or matrix")
    data = np.atleast_2d(data)
    if dimension is None:
        axis = next((i for i, extent in enumerate(data.shape) if extent != 1), 0)
    elif isinstance(dimension, Real) and dimension in (1, 2):
        axis = int(dimension) - 1
    else:
        raise Unsupported("fft currently supports dimensions 1 and 2")
    if length is None or isinstance(length, np.ndarray) and not length.size:
        length = data.shape[axis]
    if not isinstance(length, Real) or not np.isfinite(length) or int(length) != length or length < 0:
        raise NumericalError("FFT length must be a nonnegative integer.")
    if length == 0:
        shape = list(data.shape)
        shape[axis] = 0
        return np.empty(shape, dtype=complex)
    transform = np.fft.ifft if inverse else np.fft.fft
    return transform(data, n=int(length), axis=axis)


def ifft_values(value, length=None, dimension=None):
    return fft_values(value, length, dimension, inverse=True)


def filter_values(numerator, denominator, value, initial=None):
    from scipy.signal import lfilter

    data = np.atleast_2d(value)
    coefficients = [np.atleast_1d(array) for array in (numerator, denominator)]
    if (data.ndim != 2 or data.dtype.kind not in "biufc"
            or any(c.ndim > 2 or (c.ndim == 2 and 1 not in c.shape)
                   or not c.size or c.dtype.kind not in "biufc" or not np.isfinite(c).all()
                   for c in coefficients)):
        raise Unsupported("filter requires numeric matrices and finite coefficient vectors")
    b, a = (c.ravel(order="F") for c in coefficients)
    if a[0] == 0:
        raise NumericalError("The first denominator coefficient must be nonzero.")
    dtype = np.result_type(data, a, b)
    if dtype.kind in "biu":
        dtype = np.dtype(float)
    if not data.size:
        return data.astype(dtype)
    axis = next((i for i, extent in enumerate(data.shape) if extent != 1), 0)
    if initial is None or (isinstance(initial, np.ndarray) and not initial.size):
        return lfilter(b.astype(dtype), a.astype(dtype), data.astype(dtype), axis=axis)
    state = np.asarray(initial)
    if (1 not in data.shape or state.ndim > 2 or (state.ndim == 2 and 1 not in state.shape)
            or state.size != max(a.size, b.size) - 1 or state.dtype.kind not in "biufc"):
        raise Unsupported("filter initial conditions require one state vector for a signal vector")
    dtype = np.result_type(dtype, state)
    state_shape = list(data.shape)
    state_shape[axis] = state.size
    output, _ = lfilter(b.astype(dtype), a.astype(dtype), data.astype(dtype), axis=axis,
                        zi=state.astype(dtype).reshape(state_shape, order="F"))
    return output


def fft_matrix(value, *dimensions, inverse=False):
    data = np.asarray(value)
    if data.ndim > 2 or data.dtype.kind not in "biufc":
        raise Unsupported("Two-dimensional FFT requires a numeric matrix")
    data = np.atleast_2d(data)
    shape = dimensions or data.shape
    if len(shape) != 2 or any(not isinstance(n, Real) or not np.isfinite(n) or int(n) != n or n < 0
                              for n in shape):
        raise NumericalError("FFT matrix dimensions must be nonnegative integers.")
    shape = tuple(map(int, shape))
    if not all(shape):
        return np.empty(shape, dtype=complex)
    transform = np.fft.ifft2 if inverse else np.fft.fft2
    return transform(data, s=shape, axes=(0, 1))


def complex_values(real, imaginary=None):
    a = np.asarray(real)
    b = np.asarray(0.0 if imaginary is None else imaginary)
    if a.dtype.kind not in "iuf" or b.dtype.kind not in "iuf":
        raise Unsupported("complex requires real numeric components")
    if a.size != 1 and b.size != 1 and matlab_shape(a) != matlab_shape(b):
        raise NumericalError("Components must have equal dimensions or be scalar")
    dtype = np.complex64 if np.float32 in (a.dtype, b.dtype) else np.complex128
    result = np.empty((b if a.size == 1 and b.size != 1 else a).shape, dtype=dtype)
    result.real = a.item() if a.size == 1 else a.reshape(result.shape)
    result.imag = b.item() if b.size == 1 else b.reshape(result.shape)
    return result


def integer_vector(value):
    data = np.asarray(value)
    if (not data.size or data.dtype.kind not in "iuf" or data.ndim > 2
            or (data.ndim == 2 and min(data.shape) > 1)
            or not np.isfinite(data).all() or (data != np.floor(data)).any()):
        raise NumericalError("Expected a nonempty integer vector")
    return tuple(map(int, data.flat))


def numeric_pages(value):
    data = np.asarray(value)
    if data.dtype.kind not in "biufc":
        raise Unsupported("Expected numeric or logical data")
    return data.reshape(matlab_shape(value))


def dimension_grid(*values, outputs):
    vectors = [numeric_pages(v).ravel(order="F") for v in values]
    if len(vectors) == 1:
        vectors *= max(2, outputs)
    grids = np.meshgrid(*vectors, indexing="ij")
    return grids[0] if outputs == 1 else tuple(grids)


def deal_values(*values, outputs):
    if len(values) == 1:
        values *= outputs
    return values[0] if outputs == 1 else values


def combinations(value, count):
    k, = integer_vector(count)
    data = numeric_pages(value)
    if k < 0 or data.ndim != 2 or min(data.shape) > 1:
        raise NumericalError("Expected a vector and nonnegative integer count")
    if data.size == 1:
        n, = integer_vector(value)
        return float(comb(n, k))
    return np.array(list(choose(data.flat, k)), dtype=data.dtype).reshape(comb(data.size, k), k)


def upper_triangle(value, offset=0):
    data = numeric_pages(value)
    diagonal, = integer_vector(offset)
    if data.ndim != 2:
        raise Unsupported("triu requires a matrix")
    return np.triu(data, diagonal)


def page_product(left, *rest):
    if len(rest) == 1:
        rest = ("none", rest[0], "none")
    left_mode, right, right_mode = rest
    def operand(value, mode):
        data = np.moveaxis(numeric_pages(value), (0, 1), (-2, -1))
        if mode == "none":
            return data
        if mode not in ("transpose", "ctranspose"):
            raise Unsupported("Unsupported page transpose mode")
        result = data.swapaxes(-1, -2)
        return result.conj() if mode == "ctranspose" else result
    a, b = operand(left, left_mode), operand(right, right_mode)
    # MATLAB aligns higher page dimensions from the third axis outwards.
    rank = max(a.ndim, b.ndim)
    def expand(data):
        return data.reshape(data.shape[:-2] + (1,) * (rank - data.ndim) + data.shape[-2:])
    return np.moveaxis(expand(a) @ expand(b), (-2, -1), (0, 1))


def page_inverse(value):
    data = np.moveaxis(numeric_pages(value), (0, 1), (-2, -1))
    return np.moveaxis(np.linalg.inv(data), (-2, -1), (0, 1))


def _window_median(values, axis):
    if values.dtype.kind not in "iu":
        return np.median(values, axis=axis)
    # Integer midpoints round away from zero. Avoid overflow or rounding
    # both neighbors to double before finding the midpoint of int64 data.
    left, right = (len(values) - 1) // 2, len(values) // 2
    middle = np.partition(values, (left, right), axis=axis)
    a, b = middle[left], middle[right]
    midpoint = (a & b) + ((a ^ b) >> 1)
    return midpoint + (((a ^ b) & 1) & (midpoint >= 0))


def moving_window(operation, value, width, dimension=None):
    data = numeric_pages(value)
    if dimension is None:
        axis = first_nonsingleton_axis(data.shape)
    else:
        dims = integer_vector(dimension)
        if len(dims) != 1:
            raise NumericalError("Expected one moving dimension")
        axis = dims[0] - 1
    extent = integer_vector(width)
    if len(extent) == 1:
        extent = (extent[0] // 2, (extent[0] - 1) // 2)
    if len(extent) != 2 or min(extent) < 0 or axis < 0:
        raise NumericalError("Invalid moving window or dimension")
    if operation == "movmedian" and data.dtype.kind == "c":
        raise Unsupported("Moving median requires real data")
    if ((operation in ("movsum", "movmean") and data.dtype.kind in "ibu")
            or (operation == "movmedian" and data.dtype.kind == "b")):
        data = data.astype(float)
    if axis >= data.ndim or not data.size:
        return data.copy()
    if data.dtype.kind == "c" and operation in ("movmin", "movmax"):
        raise Unsupported("Complex window extrema are not linked")
    reduction = {"movmean": np.mean, "movmedian": _window_median, "movsum": np.sum,
                 "movmax": np.nanmax, "movmin": np.nanmin}[operation]
    rows = np.moveaxis(data, axis, 0)
    result = np.empty_like(rows)
    before, after = extent
    for i in range(len(rows)):
        result[i] = reduction(rows[max(0, i - before):i + after + 1], axis=0)
    return np.moveaxis(result, 0, axis)


def binary_contours(value, levels):
    """Trace half-pixel isolines of a binary plane in MATLAB contour matrix format."""
    data = numeric_pages(value)
    if (data.ndim != 2 or min(data.shape) < 2 or not np.all((data == 0) | (data == 1))
            or not np.array_equal(np.asarray(levels).ravel(), [.5, .5])):
        raise Unsupported("contourc links binary planes at the half-intensity level")
    # Doubled coordinates give exact edge keys. At a diagonal saddle,
    # keep the two high-valued corners in separate components.
    bits = data.astype(np.uint8)
    cases = bits[:-1, :-1] + 2 * bits[:-1, 1:] + 4 * bits[1:, 1:] + 8 * bits[1:, :-1]
    graph = {}
    for y, x in zip(*np.nonzero((cases != 0) & (cases != 15))):
        code = cases[y, x]
        u, v = 2 * int(x) + 2, 2 * int(y) + 2
        edges = ((u + 1, v), (u + 2, v + 1), (u + 1, v + 2), (u, v + 1))
        if code in (5, 10):
            pairs = ((0, 3), (1, 2)) if code == 5 else ((0, 1), (2, 3))
        else:
            pairs = [tuple(i for i in range(4) if ((code >> i) ^ (code >> ((i + 1) % 4))) & 1)]
        for i, j in pairs:
            a, b = edges[i], edges[j]
            graph.setdefault(a, []).append(b)
            graph.setdefault(b, []).append(a)
    result = []
    # Start open paths at boundary endpoints, closed paths at the lower
    # crossing of the leftmost foreground column.
    for start in sorted(graph, key=lambda p: (len(graph[p]), p[0] % 2, p[0], -p[1])):
        if start not in graph:
            continue
        path = [start]
        last = None
        point = start
        while point in graph:
            neighbors = graph.pop(point)
            forward = [q for q in neighbors if q != last]
            if not forward:
                break
            last, point = point, max(forward)
            path.append(point)
        result.append((.5, len(path)))
        result.extend((x / 2, y / 2) for x, y in path)
    return np.array(result, dtype=float).reshape(-1, 2).T


def matrix_exponential(value):
    from scipy.linalg import expm
    return expm(numeric_pages(value))


def reciprocal_condition(value):
    from scipy.linalg import lapack
    data = numeric_pages(value)
    factor, estimate = lapack.get_lapack_funcs(("getrf", "gecon"), (data,))
    lu, _, info = factor(data)
    if info > 0:
        return 0.0
    result, info = estimate(lu, np.linalg.norm(data, 1))
    if info:
        raise NumericalError("Unable to estimate reciprocal condition")
    return result


def cholesky_upper(value):
    matrix = numeric_pages(value)
    if matrix.ndim != 2 or matrix.dtype.kind not in "fc" or matrix.shape[0] != matrix.shape[1]:
        raise Unsupported("chol requires a floating-point square matrix")
    try:
        return np.linalg.cholesky(matrix.conj().T).conj().T
    except np.linalg.LinAlgError as error:
        raise NumericalError("Matrix must be positive definite") from error


def eigenpairs(value, *, outputs):
    matrix = numeric_pages(value)
    if (matrix.ndim != 2 or matrix.dtype.kind not in "fc" or matrix.shape[0] != matrix.shape[1]
            or not np.array_equal(matrix, matrix.conj().T)):
        raise Unsupported("eig currently links Hermitian matrices")
    values, vectors = np.linalg.eigh(matrix)
    return (vectors, np.diag(values)) if outputs == 2 else values[:, None]


def smallest(value, count, dimension=None, *, outputs):
    return ranked_values(value, count, dimension, outputs, descending=False)


def largest(value, count, dimension=None, *, outputs):
    return ranked_values(value, count, dimension, outputs, descending=True)


def ranked_values(value, count, dimension, outputs, *, descending):
    data = numeric_pages(value)
    k, = integer_vector(count)
    if dimension is None:
        axis = first_nonsingleton_axis(data.shape)
    else:
        dim, = integer_vector(dimension)
        axis = dim - 1
    if k < 0 or axis < 0:
        raise NumericalError("Expected a nonnegative count and a positive dimension")
    if data.dtype.kind not in "iuf":
        raise Unsupported("Expected real numeric values")
    if axis >= data.ndim:
        data = data.reshape(data.shape + (1,) * (axis + 1 - data.ndim))
    keys = data
    if descending:
        keys = -data if data.dtype.kind == "f" else ~data
    order = np.argsort(keys, axis=axis, kind="stable")
    take = order[(slice(None),) * axis + (slice(k),)]
    values = np.take_along_axis(data, take, axis=axis)
    return (values, take.astype(float) + 1) if outputs == 2 else values


def random_stream(algorithm, option, seed):
    seeds = integer_vector(seed)
    if algorithm != "mt19937ar" or option != "Seed" or len(seeds) != 1 or not 0 <= seeds[0] < 2**32:
        raise Unsupported("RandStream links mt19937ar with a scalar uint32-range Seed")
    # Seed zero selects the MT19937 reference initialization in MATLAB.
    return np.random.RandomState(seeds[0] or 5489)


def uniform_samples(stream, *dimensions):
    if not isinstance(stream, np.random.RandomState):
        raise Unsupported("Expected an explicit mt19937ar stream")
    if not dimensions:
        return stream.random_sample()
    sizes = integer_vector(dimensions[0]) if len(dimensions) == 1 else tuple(
        integer_vector(d)[0] for d in dimensions)
    if len(sizes) == 1:
        sizes *= 2
    if min(sizes) < 0:
        raise NumericalError("Expected nonnegative dimensions")
    return stream.random_sample(prod(sizes)).reshape(sizes, order="F")


def integer_samples(stream, bounds, *dimensions):
    limits = integer_vector(bounds)
    if len(limits) == 1:
        limits = (1, limits[0])
    if len(limits) != 2 or limits[1] < limits[0]:
        raise NumericalError("Expected inclusive integer bounds")
    return limits[0] + np.floor(uniform_samples(stream, *dimensions) * (limits[1] - limits[0] + 1))


def random_permutation(stream, count, sample=None):
    n, = integer_vector(count)
    if sample is None:
        values = uniform_samples(stream, 1, n)
        return np.argsort(values, axis=1, kind="stable").astype(float) + 1
    k, = integer_vector(sample)
    if k < 0 or k > n:
        raise NumericalError("Sample size must be between zero and the population")
    # MATLAB uses different sampling paths for full, dense and sparse
    # requests. The number of draws matters to subsequent stream users.
    result = np.zeros(k, dtype=float)
    if k == n and n:
        result[0] = 1
        for i in range(1, k):
            j = int(uniform_samples(stream) * (i + 1))
            result[i], result[j] = result[j], i + 1
    elif 4 * k >= n:
        cursor = 0
        for i in range(k):
            u = uniform_samples(stream)
            while u > (k - i) / (n - cursor):
                probability = (k - i) / (n - cursor)
                u = (u - probability) / (1 - probability)
                cursor += 1
            cursor += 1
            j = int(uniform_samples(stream) * (i + 1))
            result[i], result[j] = result[j], cursor
    else:
        remaining = {}
        for i in range(k):
            j = int(uniform_samples(stream) * (n - i))
            result[i] = remaining.get(j, j) + 1
            remaining[j] = remaining.get(n - i - 1, n - i - 1)
    return result[None, :]


def partition_matrix(value, rows, columns=None, pages=None):
    data = numeric_pages(value)
    if data.ndim > 3 or (data.ndim > 2 and pages is None and columns is not None):
        raise Unsupported("mat2cell requires explicit page dimensions")
    if pages is not None and integer_vector(pages) != (data.shape[2] if data.ndim == 3 else 1,):
        raise Unsupported("mat2cell supports unsplit trailing pages")
    heights = integer_vector(rows)
    widths = (data.shape[1],) if columns is None else integer_vector(columns)
    if min(heights + widths) < 0 or (sum(heights), sum(widths)) != data.shape[:2]:
        raise NumericalError("Partition sizes must be nonnegative and cover each dimension")
    y = np.cumsum((0,) + heights)
    x = np.cumsum((0,) + widths)
    return cell_literal_rows([[data[top:bottom, left:right].copy() for left, right in zip(x, x[1:])]
                              for top, bottom in zip(y, y[1:])])


def permute_dimensions(value, order):
    data = numeric_pages(value)
    axes = integer_vector(order)
    if len(axes) < data.ndim or sorted(axes) != list(range(1, len(axes) + 1)):
        raise NumericalError("Invalid permutation of dimensions")
    padded = data.reshape(data.shape + (1,) * (len(axes) - data.ndim))
    shifted = padded.transpose(tuple(i - 1 for i in axes))
    return shifted.reshape(matlab_shape(shifted)).copy()


def circular_shift(value, shift, dimension=None):
    data = numeric_pages(value)
    shifts = integer_vector(shift)
    if dimension is not None:
        dims = integer_vector(dimension)
        if len(dims) != 1 or dims[0] < 1 or len(shifts) != 1:
            raise NumericalError("Expected a scalar shift and a positive scalar dimension")
        axis = dims[0] - 1
        return data.copy() if axis >= data.ndim else np.roll(data, shifts[0], axis=axis)
    if len(shifts) == 1:
        return np.roll(data, shifts[0], axis=first_nonsingleton_axis(data.shape))
    return np.roll(data, shifts[:data.ndim], axis=tuple(range(min(len(shifts), data.ndim))))


def quarter_turns(value, turns=1):
    data = numeric_pages(value)
    count = np.asarray(turns)
    if (count.size != 1 or count.dtype.kind not in "iuf" or not np.isfinite(count.item())
            or count.item() != int(count.item())):
        raise NumericalError("rot90 requires a finite integer turn count")
    # A one-dimensional runtime value represents a MATLAB row. Rotate each
    # page independently and never return a writable view into the input.
    return np.rot90(data, int(count.item()) % 4, axes=(0, 1)).copy()


def linear_indices(shape, *subscripts):
    dimensions = np.asarray(shape)
    if (dimensions.dtype.kind not in "iuf" or dimensions.size < 2
            or dimensions.ndim > 2 or (dimensions.ndim == 2 and min(dimensions.shape) != 1)
            or not np.isfinite(dimensions).all() or (dimensions < 0).any()
            or (dimensions != np.floor(dimensions)).any()):
        raise NumericalError("sub2ind requires a vector of nonnegative integer sizes")
    sizes = list(map(int, dimensions.flat))
    sizes.extend([1] * (len(subscripts) - len(sizes)))
    sizes[len(subscripts) - 1:] = [prod(sizes[len(subscripts) - 1:])]
    result = 1.0
    stride = 1
    extent = None
    for subscript, size in zip(subscripts, sizes):
        index = np.asarray(subscript)
        if (index.dtype.kind not in "iuf" or not np.isfinite(index).all()
                or (index < 1).any() or (index > size).any() or (index != np.floor(index)).any()):
            raise NumericalError("Subscript out of range")
        if index.size == 1:
            index = index.item()
        else:
            if extent is not None and extent != index.shape:
                raise NumericalError("Subscripts must be scalars or have equal shapes")
            extent = index.shape
            index = index.astype(float)
        result = result + (index - 1) * stride
        stride *= size
    return result


def linear_subscripts(shape, indices, *, outputs):
    dimensions = np.asarray(shape)
    indices = np.asarray(indices)
    if (dimensions.dtype.kind not in "iuf" or dimensions.size != outputs
            or not np.isfinite(dimensions).all() or (dimensions <= 0).any()
            or (dimensions != np.floor(dimensions)).any()):
        raise NumericalError("ind2sub requires a positive integer size for each output")
    sizes = tuple(map(int, dimensions.flat))
    if (indices.dtype.kind not in "iuf" or not np.isfinite(indices).all() or (indices < 1).any()
            or (indices > prod(sizes)).any() or (indices != np.floor(indices)).any()):
        raise NumericalError("ind2sub indices must be integers within the specified dimensions")
    # Peel off MATLAB's fastest dimension first. NumPy 2.4.4 can repeat
    # coordinates after the first iterator block in Fortran-order unravel.
    remaining = indices.astype(np.intp) - 1
    coordinates = []
    for size in sizes:
        remaining, offset = np.divmod(remaining, size)
        coordinates.append(offset.astype(float) + 1)
    return tuple(coordinates)


def convolve_same(value, kernel, shape, separable_shape=None):
    if separable_shape is not None:
        vertical = np.asarray(value).reshape(-1, 1)
        horizontal = np.asarray(kernel).reshape(1, -1)
        return convolve_same(convolve_same(shape, vertical, separable_shape), horizontal, separable_shape)
    data = numeric_pages(value)
    weights = numeric_pages(kernel)
    if shape == "valid" and data.ndim == weights.ndim == 2:
        if any(d < w for d, w in zip(data.shape, weights.shape)):
            return np.empty(tuple(max(0, d - w + 1) for d, w in zip(data.shape, weights.shape)))
        windows = np.lib.stride_tricks.sliding_window_view(data, weights.shape)
        return np.einsum("ijmn,mn->ij", windows, weights[::-1, ::-1])
    if shape == "full" and data.ndim == weights.ndim == 2:
        padded = np.pad(data, [(n - 1, n - 1) for n in weights.shape])
        windows = np.lib.stride_tricks.sliding_window_view(padded, weights.shape)
        return np.einsum("ijmn,mn->ij", windows, weights[::-1, ::-1])
    if (shape != "same" or data.ndim != 2 or weights.ndim != 2
            or not weights.size or data.dtype.kind not in "biuf" or weights.dtype.kind not in "biuf"):
        raise Unsupported("conv2 currently links same-size convolution of real matrices")
    dtype = np.float32 if np.dtype("float32") in (data.dtype, weights.dtype) else float
    if not data.size:
        return np.empty(data.shape, dtype=dtype)
    data, weights = data.astype(dtype, copy=False), weights.astype(dtype, copy=False)
    # A rectangular box kernel is the product of two one-dimensional sums.
    # Preserve conv2's even-width alignment and NaN propagation in each pass.
    if min(weights.shape) > 1 and np.all(weights == 1):
        horizontal = convolve_same(data, weights[:1, :], shape)
        return convolve_same(horizontal, weights[:, :1], shape)
    if not np.isfinite(weights).all():
        return convolve_overlap(data, weights)
    padding = tuple((extent - 1 - extent // 2, extent // 2) for extent in weights.shape)
    pixels = np.pad(data, padding)
    neighborhoods = np.lib.stride_tricks.sliding_window_view(pixels, weights.shape)
    return np.einsum("ijmn,mn->ij", neighborhoods, weights[::-1, ::-1].copy(order="K"))


def convolve_overlap(data, weights):
    # IEEE products apply only to overlapping samples. A padded zero outside
    # the actual input must not turn an infinite weight into an extra NaN.
    result = np.zeros_like(data)
    center = tuple(extent // 2 for extent in weights.shape)
    with np.errstate(invalid="ignore"):
        for index in np.ndindex(weights.shape):
            shift = tuple(offset - mid for offset, mid in zip(index, center, strict=True))
            if any(abs(offset) >= length for offset, length in zip(shift, data.shape, strict=True)):
                continue
            lower = tuple(max(0, offset) for offset in shift)
            upper = tuple(min(length, length + offset)
                          for length, offset in zip(data.shape, shift, strict=True))
            destination = tuple(slice(start, end) for start, end in zip(lower, upper, strict=True))
            source = tuple(slice(start - offset, end - offset)
                           for start, end, offset in zip(lower, upper, shift, strict=True))
            result[destination] += data[source] * weights[index]
    return result


def indexed_rgb(indices, palette):
    values = np.atleast_2d(indices)
    colors = np.asarray(palette)
    if (values.ndim != 2 or values.dtype.kind not in "iuf" or colors.ndim != 2
            or colors.shape[1] != 3 or not len(colors)):
        raise Unsupported("ind2rgb requires a 2-D indexed image and a nonempty three-column map")
    shift = 1 if values.dtype in (np.dtype("uint8"), np.dtype("uint16")) else 0
    clipped = np.clip(values.astype(float) + shift, 1, len(colors))
    if np.any(~np.isfinite(clipped)) or np.any(clipped != np.trunc(clipped)):
        raise NumericalError("Color indices must be integers.")
    return colors[clipped.astype(np.intp) - 1].astype(float)


def beta_arguments(value, a, b):
    if not all(isinstance(item, Real) and isfinite(item) for item in (value, a, b)):
        raise Unsupported("Incomplete beta links finite real scalar inputs")
    if not 0 <= value <= 1 or a <= 0 or b <= 0:
        raise NumericalError("Incomplete beta requires a unit interval value and positive parameters")


def incomplete_beta(value, a, b):
    from scipy.special import betainc

    beta_arguments(value, a, b)
    return betainc(a, b, value)


def inverse_incomplete_beta(probability, a, b):
    from scipy.special import betaincinv

    beta_arguments(probability, a, b)
    return betaincinv(a, b, probability)


OPTIMIZATION_OPTION_NAMES = ("Display", "MaxFunEvals", "MaxIter", "TolX", "TolFun")


def optimization_options(*pairs):
    return {key: value for key, value in named_arguments(pairs, {}, OPTIMIZATION_OPTION_NAMES).items()
            if value is not MISSING}


def simplex_settings(options, dimension):
    if not isinstance(options, dict) or set(options) - set(OPTIMIZATION_OPTION_NAMES):
        raise Unsupported("Invalid linked fminsearch options")
    options = options.copy()
    if options.pop("Display", "off") != "off":
        raise Unsupported("Only silent optimizer display is linked")
    for key, value in options.items():
        if (not isinstance(value, Real) or not np.isfinite(value) or value <= 0
                or key.startswith("Max") and int(value) != value):
            raise Unsupported(f"Invalid linked optimization option {key}")
    budget = 200 * dimension
    return {
        "maxfev": int(options.get("MaxFunEvals", budget)),
        "maxiter": int(options.get("MaxIter", budget)),
        "xatol": options.get("TolX", 1e-4),
        "fatol": options.get("TolFun", 1e-4),
    }


def minimize_simplex(objective, start, options=None):
    from scipy.optimize import minimize

    if not isinstance(objective, AnonymousFunction) or objective.arity != 1:
        raise Unsupported("fminsearch requires a single-argument anonymous objective")
    start = real_double_matrix(start)
    if not start.size or not np.isfinite(start).all():
        raise Unsupported("fminsearch requires finite, nonempty initial values")
    settings = simplex_settings({} if options is None else options, start.size)

    def evaluate(candidate):
        value = np.asarray(invoke_anonymous(objective, candidate.reshape(start.shape, order="F")))
        if value.size != 1 or value.dtype.kind not in "iuf" or not np.isfinite(value.item()):
            raise Unsupported("fminsearch objective must return a finite real scalar")
        return value.item()

    result = minimize(evaluate, start.ravel(order="F"), method="Nelder-Mead", options=settings)
    return result.x.reshape(start.shape, order="F")



def minimize_bounded(objective, lower, upper, options=None, *, outputs=1):
    from scipy.optimize import minimize_scalar

    if not isinstance(objective, AnonymousFunction) or objective.arity != 1:
        raise Unsupported("fminbnd requires a single-argument anonymous objective")
    if not all(isinstance(bound, Real) and np.isfinite(bound) for bound in (lower, upper)) or lower > upper:
        raise NumericalError("fminbnd requires ordered finite scalar bounds")
    options = {} if options is None else options
    if not isinstance(options, dict) or set(options) - {"Display", "TolX"} or options.get("Display", "off") != "off":
        raise Unsupported("fminbnd links silent display and TolX options")
    tolerance = options.get("TolX", 1e-4)
    if not isinstance(tolerance, Real) or not np.isfinite(tolerance) or tolerance <= 0:
        raise Unsupported("fminbnd requires finite positive TolX")

    def evaluate(candidate):
        value = np.asarray(invoke_anonymous(objective, candidate))
        if value.size != 1 or value.dtype.kind not in "iuf" or np.isnan(value.item()):
            raise Unsupported("fminbnd objective requires a real scalar value")
        return value.item()

    if lower == upper:
        score = evaluate(lower)
        return lower if outputs == 1 else (lower, score)
    # +Inf can reject a model candidate. Brent's interpolation can temporarily
    # subtract two such scores while recovering with a golden-section step.
    with np.errstate(invalid="ignore"):
        result = minimize_scalar(evaluate, bounds=(lower, upper), method="bounded",
                                 options={"xatol": tolerance, "maxiter": 500})
    if not result.success or not np.isfinite(result.fun):
        raise NumericalError("fminbnd did not resolve a finite minimum")
    return result.x if outputs == 1 else (result.x, result.fun)



def matrix_rank(value, tolerance=None):
    data = real_double_matrix(value)
    if not np.isfinite(data).all():
        raise NumericalError("rank requires finite matrix entries")
    if tolerance is not None and (
            not isinstance(tolerance, Real) or not np.isfinite(tolerance) or tolerance < 0):
        raise Unsupported("rank requires a finite nonnegative scalar tolerance")
    singular = np.linalg.svd(data, compute_uv=False)
    if not singular.size:
        return 0
    if tolerance is None:
        tolerance = max(data.shape) * floating_spacing(singular[0])
    return int(np.count_nonzero(singular > tolerance))



def fit_polynomial(x, y, degree):
    x, y = vector(x), vector(y)
    if not isinstance(degree, Real) or not np.isfinite(degree) or not 0 <= degree < x.size or int(degree) != degree:
        raise Unsupported("polyfit requires a nonnegative degree below the sample count")
    if x.size != y.size or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise NumericalError("polyfit requires paired finite samples")
    with np.errstate(over="ignore", invalid="ignore"):
        design = np.vander(x.astype(float), int(degree) + 1)
    if not np.isfinite(design).all():
        raise Unsupported("polyfit requires a finite Vandermonde matrix")
    coefficients, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    if rank != design.shape[1]:
        raise Unsupported("Rank-deficient polynomial fitting is not linked")
    return coefficients


def evaluate_polynomial(coefficients, points):
    coefficients = vector(coefficients)
    points = np.asarray(points)
    if not coefficients.size or points.dtype.kind not in "biuf":
        raise Unsupported("polyval requires real inputs and nonempty coefficients")
    return np.polyval(coefficients, points)


def bit_xor(a, b):
    values = [np.asarray(x) for x in (a, b)]
    if any(np.any(x != np.floor(x)) or np.any(x < 0) for x in values):
        raise NumericalError("Expected nonnegative integers")
    dtype = next((x.dtype for x in values if x.dtype.kind == "u"), np.uint64)
    return np.bitwise_xor(*(x.astype(dtype) for x in values))


def bit_and(a, b):
    return np.bitwise_and(np.asarray(a, dtype=np.int64), np.asarray(b, dtype=np.int64))


def binary_digits(values, width=1):
    data = np.ravel(values, order="F")
    width = max(int(width), int(data.max(initial=0)).bit_length())
    return np.asarray([list(format(int(x), f"0{width}b")) for x in data])


def hex_digits(value, width=1):
    return format(int(value), f"0{int(width)}X")


def volume_gradient(data, dx, dy, dz):
    return tuple(np.gradient(data, spacing, axis=axis) if data.shape[axis] > 1 else np.zeros_like(data)
                 for axis, spacing in ((1, dx), (0, dy), (2, dz)))


def permutations(values):
    from itertools import permutations
    return np.array(list(permutations(np.ravel(values, order="F")[::-1])))


def is_sorted(value):
    v = vector(value)
    return np.all(v[:-1] <= v[1:])


def vector_norms(value, order, dimension):
    return np.linalg.norm(np.atleast_2d(value), ord=order, axis=int(dimension)-1, keepdims=True)


def unique_tolerance(value, tolerance, *, ByRows=False, DataScale=None):
    data = np.asarray(value)
    if not ByRows or data.ndim != 2 or DataScale is None or tolerance < 0:
        raise Unsupported("uniquetol links row comparisons with explicit data scale")
    widths = np.broadcast_to(tolerance * np.asarray(DataScale), (data.shape[1],))
    order = np.lexsort(data.T[::-1])
    selected = []
    inverse = np.empty((len(data), 1), dtype=int)
    first = 0
    for i in order:
        while first < len(selected) and data[i, 0] - data[selected[first], 0] > widths[0]:
            first += 1
        for j in range(first, len(selected)):
            if np.all(np.abs(data[i] - data[selected[j]]) <= widths):
                inverse[i] = j + 1
                break
        else:
            selected.append(i)
            inverse[i] = len(selected)
    return data[selected], np.asarray(selected, dtype=int)[:, None] + 1, inverse


def vector_mode(value):
    data = numeric_pages(value)
    if data.ndim > 2 or min(data.shape) > 1 or data.dtype.kind not in "biuf":
        raise Unsupported("mode requires a real numeric vector")
    values, counts = np.unique(data[~np.isnan(data)], return_counts=True)
    return values[np.argmax(counts)] if values.size else np.nan
