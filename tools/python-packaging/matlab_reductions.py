"""Array and vector reductions with MATLAB result and dimension semantics."""
from numbers import Real
from operator import add, mul

import numpy as np

from matlab_dimensions import aligned_operands, first_nonsingleton_axis, matlab_shape
from matlab_values import Unsupported, vector


def median(value, dimension=None, mode=None):
    if dimension is None and np.ndim(value) >= 2 and 1 not in np.shape(value):
        dimension = first_nonsingleton_axis(np.shape(value)) + 1
    if isinstance(dimension, Real):
        if mode not in (None, "omitnan", "includenan"):
            raise Unsupported(f"Unsupported median mode: {mode}")
        data = np.atleast_2d(value)
        reduce = np.nanmedian if mode == "omitnan" else np.median
        return reduce(data, axis=reduction_axis(data, dimension), keepdims=True)
    if dimension is not None:
        if mode is not None:
            raise Unsupported("Explicit median mode requires a numeric dimension")
        mode = dimension
    values = vector(value)
    if mode == "omitnan":
        values = values[~np.isnan(values)]
    elif mode not in (None, "includenan"):
        raise Unsupported(f"Unsupported median mode: {mode}")
    return np.median(values) if values.size else np.nan


def sample_variance(value, normalization=0, dimension=None):
    data = np.asarray(value)
    if normalization not in (0, 1):
        raise Unsupported("Expected normalization 0 or 1")
    if dimension is not None or data.ndim > 1 and 1 not in data.shape:
        data = np.atleast_2d(data)
        axis = (first_nonsingleton_axis(data.shape) if dimension is None else
                None if dimension == "all" else reduction_axis(data, dimension))
        count = data.size if axis is None else data.shape[axis]
        return np.var(data, axis=axis, ddof=int(normalization == 0 and count > 1), keepdims=axis is not None)
    values = vector(value)
    if not len(values) or not np.all(np.isfinite(values)):
        return np.nan
    return np.var(values, ddof=int(normalization == 0 and len(values) > 1))


def sample_std(value, normalization=0, dimension=None):
    return np.sqrt(sample_variance(value, normalization, dimension))


def trapz(x, y):
    return np.trapezoid(vector(y), vector(x))


def extremum(value, other, option, mode, omit, include):
    data = np.asarray(value)
    if data.dtype.kind not in "bifu":
        raise Unsupported("Extrema require real numeric or logical arrays")
    if isinstance(other, str) and option is None:
        other, option = None, other
    if other is not None and np.size(other):
        if option is not None or mode is not None:
            raise Unsupported("Unsupported elementwise extrema options")
        # A MATLAB numeric literal is a double scalar. Converting it to
        # a NumPy array first must not promote the single array operand.
        if (data.ndim == 0 and (type(value) in (int, float) or data.dtype == np.float64)
                and np.asarray(other).dtype == np.float32):
            data = data.astype(np.float32)
        if (np.ndim(other) == 0 and (type(other) in (int, float) or np.asarray(other).dtype == np.float64)
                and data.dtype == np.float32):
            other = np.float32(other)
        return omit(*aligned_operands(data, other))
    if option == "all" and mode in (None, "omitnan", "omitmissing", "includenan", "includemissing"):
        reducer = include if mode in ("includenan", "includemissing") else omit
        return reducer.reduce(data, axis=None).item() if data.size else data
    axis = first_nonsingleton_axis(data.shape)
    if isinstance(option, Real):
        if data.ndim < 2:
            data = np.atleast_2d(data)
        axis, option = reduction_axis(data, option), mode
    elif mode is not None:
        raise Unsupported("Extrema mode requires an explicit dimension")
    if option not in (None, "omitnan", "omitmissing", "includenan", "includemissing"):
        raise Unsupported("Unsupported extrema reduction option")
    if data.ndim == 0 or data.shape[axis] == 0:
        return data.item() if data.ndim == 0 else data
    reducer = include if option in ("includenan", "includemissing") else omit
    result = reducer.reduce(data, axis=axis, keepdims=data.ndim >= 2)
    return result.item() if result.size == 1 and data.ndim < 3 else result


def minimum(value, other=None, option=None, mode=None):
    return extremum(value, other, option, mode, np.fmin, np.minimum)


def maximum(value, other=None, option=None, mode=None):
    return extremum(value, other, option, mode, np.fmax, np.maximum)


def scan_axis(shape, dim, name):
    if dim is None:
        return first_nonsingleton_axis(shape)
    argument = np.asarray(dim)
    if argument.size != 1 or argument.dtype.kind not in "biuf":
        raise Unsupported(f"{name} requires a positive integer dimension")
    dimension = argument.item()
    if not np.isfinite(dimension) or dimension < 1 or int(dimension) != dimension:
        raise Unsupported(f"{name} requires a positive integer dimension")
    return int(dimension) - 1


def indexed_extremum(value, placeholder=None, dimension=None, *, high=False):
    data = np.asarray(value)
    if data.dtype.kind not in "bifu" or (dimension is not None and np.size(placeholder)):
        raise Unsupported("Indexed extrema link real numeric or logical arrays with an optional dimension")
    shape = matlab_shape(value)
    axis = scan_axis(shape, dimension, "Indexed extrema")
    if axis >= len(shape):
        return data.reshape(shape).copy(), np.ones(shape)
    if shape[axis] == 0:
        empty = data if dimension is None else data.reshape(shape)
        return empty.copy(), np.empty(empty.shape, dtype=float)

    shaped = data.reshape(shape)
    reducer = np.fmax if high else np.fmin
    extremum = reducer.reduce(shaped, axis=axis, keepdims=True)
    # Equality locates the first tie, including signed zeros. For an all-NaN
    # slice every comparison is false and argmax returns its first position.
    positions = np.argmax(shaped == extremum, axis=axis, keepdims=True)
    selected = np.take_along_axis(shaped, positions, axis=axis)
    if dimension is None and selected.size == 1 and len(shape) == 2:
        return selected[0, 0], float(positions[0, 0] + 1)
    result_shape = matlab_shape(selected)
    return selected.reshape(result_shape), positions.reshape(result_shape).astype(float) + 1


def reduction_axis(value, dim):
    if not isinstance(dim, Real) or not np.isfinite(dim) or not 1 <= dim <= np.ndim(value) or int(dim) != dim:
        raise Unsupported("Reduction requires an existing positive integer dimension")
    return int(dim) - 1


def cumulative(name, value, dim=None):
    """Prefix sums and products, preserving the original MATLAB shape."""
    data = np.asarray(value)
    if data.dtype.kind not in "biufc":
        raise Unsupported(f"{name} requires numeric or logical input")
    shape = matlab_shape(value)
    axis = scan_axis(shape, dim, name)
    if data.dtype.kind == "b":
        data = data.astype(float)
    if axis < len(shape) and shape[axis] > 1:
        data = data.reshape(shape)
        if data.dtype.kind in "iu":
            # Clamp each prefix, including before a later sign change or
            # zero. Python integers preserve intermediates beyond 64 bits.
            limits = np.iinfo(data.dtype)
            combine = add if name == "cumsum" else mul
            bounded = np.frompyfunc(lambda a, b: min(limits.max, max(limits.min, combine(a, b))), 2, 1)
            data = bounded.accumulate(data.astype(object), axis=axis).astype(data.dtype)
        else:
            operation = np.add if name == "cumsum" else np.multiply
            data = operation.accumulate(data, axis=axis)
    return data.reshape(np.shape(value))[()]


def reduction_arguments(value, dim, mode):
    if isinstance(dim, str) and dim != "all" and mode is None:
        dim, mode = None, dim
    if mode not in (None, "omitnan", "includenan"):
        raise Unsupported("Unsupported reduction mode")
    data = np.asarray(value)
    if data.dtype.kind not in "biufc":
        raise Unsupported("Sum, product and mean require numeric or logical arrays")
    if data.dtype.kind in "biu":
        data = data.astype(float)
    shape = matlab_shape(value)
    if dim is None:
        # MATLAB reduces the literal [] to one scalar result.
        shape = (0, 1) if shape == (0, 0) else shape
        axis = first_nonsingleton_axis(shape)
    elif isinstance(dim, str) and dim == "all":
        axis = tuple(range(len(shape)))
    else:
        dimensions = tuple(vector(dim)) if isinstance(dim, np.ndarray) else (dim,)
        if (not dimensions or any(not isinstance(member, Real) or not np.isfinite(member)
                                  or member < 1 or int(member) != member for member in dimensions)
                or len(set(dimensions)) != len(dimensions)):
            raise Unsupported("Reduction dimensions must be unique positive integers")
        axis = tuple(sorted(int(member) - 1 for member in dimensions if member <= len(shape)))
    scalar_result = dim is None or isinstance(dim, str) and dim == "all"
    return data.reshape(shape), axis, mode == "omitnan", scalar_result


def scalar_reduction(result, scalar_result):
    if scalar_result and result.size == 1:
        return result.flat[0]
    return result


def sum_values(value, dim=None, mode=None):
    if hasattr(value, "tocsc") and mode is None:
        axis = first_nonsingleton_axis(value.shape) if dim is None else int(dim)-1
        return np.asarray(value.sum(axis=axis))
    if isinstance(dim, np.ndarray) and dim.shape == (0, 0):
        dim = None
    data, axis, omit, scalar_result = reduction_arguments(value, dim, mode)
    reduce = np.nansum if omit else np.sum
    return scalar_reduction(reduce(data, axis=axis, keepdims=True), scalar_result)


def mean(value, dim=None, mode=None):
    data, axis, omit, scalar_result = reduction_arguments(value, dim, mode)
    if omit:
        total = np.nansum(data, axis=axis, keepdims=True)
        count = np.count_nonzero(~np.isnan(data), axis=axis, keepdims=True)
        result = np.divide(total, count, out=np.full_like(total, np.nan), where=count != 0)
    elif data.size == 0:
        result = np.full_like(np.sum(data, axis=axis, keepdims=True), np.nan)
    else:
        result = np.mean(data, axis=axis, keepdims=True)
    return scalar_reduction(result, scalar_result)


def product(value, dim=None, mode=None):
    data, axis, omit, scalar_result = reduction_arguments(value, dim, mode)
    reduce = np.nanprod if omit else np.prod
    return scalar_reduction(reduce(data, axis=axis, keepdims=True), scalar_result)


def cumulative_trapezoid(x, y):
    t = vector(x)
    data = np.asarray(y)
    axis = first_nonsingleton_axis(data.shape)
    samples = np.moveaxis(data, axis, 0)
    if len(samples) != len(t):
        raise Unsupported("Integration coordinates must match the sample count")
    result = np.zeros_like(samples, dtype=float)
    widths = np.diff(t).reshape((-1,) + (1,) * (samples.ndim - 1))
    result[1:] = np.cumsum(widths * (samples[1:] + samples[:-1]) / 2, axis=0)
    return np.moveaxis(result, 0, axis)
