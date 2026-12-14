"""Numerical algorithms linked by translated MATLAB calls."""
from math import isfinite, prod
from numbers import Real

import numpy as np

from matlab_dimensions import first_nonsingleton_axis, matlab_shape
from matlab_numeric_values import floating_spacing, real_double_matrix
from matlab_subset import named_arguments
from matlab_values import AnonymousFunction, MISSING, NumericalError, Unsupported, invoke_anonymous, vector


def gradient(value, *, outputs):
    data = np.asarray(value)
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


def mesh_grid(x, y):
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
        grid = np.asarray(values)
        if grid.ndim != 2:
            raise NumericalError("Interpolation requires a matrix.")
        rows, columns = grid.shape
        x, y = np.arange(1, columns + 1), np.arange(1, rows + 1)
        outside = fill[0] if fill else np.nan
    elif len(args) == 7:
        x, y, values, x_query, y_query, method, outside = args
    else:
        raise Unsupported("interp2 requires linear interpolation on an explicit or unit grid")
    if method != "linear" or not isinstance(outside, Real):
        raise Unsupported("interp2 currently links bilinear coordinates with scalar extrapolation")
    x, y = (np.asarray(axis, dtype=float).ravel(order="F") for axis in (x, y))
    grid = np.asarray(values)
    if (grid.shape != (y.size, x.size) or grid.dtype.kind not in "iuf" or
            any(axis.size < 2 or not np.isfinite(axis).all() or not np.all(np.diff(axis) > 0)
                for axis in (x, y))):
        raise NumericalError("Interpolation requires a matrix and two increasing sample axes.")
    qx, qy = np.asarray(x_query), np.asarray(y_query)
    if qx.shape != qy.shape:
        raise Unsupported("interp2 query grids must have matching shapes")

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
    above = blend(grid[rows, cols], grid[rows, cols + 1], wx)
    below = blend(grid[rows + 1, cols], grid[rows + 1, cols + 1], wx)
    result = np.where(valid_x & valid_y, blend(above, below, wy), outside)
    return result.item() if not result.ndim else result


def cumulative_max(value, dimension=None, missing=None):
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
    coordinates = np.unravel_index(indices.astype(np.intp) - 1, sizes, order="F")
    return tuple(coordinate + 1 for coordinate in coordinates)


def convolve_same(value, kernel, shape):
    data = np.asarray(value)
    weights = np.atleast_2d(kernel)
    if shape == "full" and data.ndim == weights.ndim == 2:
        padded = np.pad(data, [(n - 1, n - 1) for n in weights.shape])
        windows = np.lib.stride_tricks.sliding_window_view(padded, weights.shape)
        return np.einsum("ijmn,mn->ij", windows, weights[::-1, ::-1])
    if (shape != "same" or data.ndim != 2 or weights.ndim != 2
            or not weights.size or data.dtype.kind not in "iuf" or weights.dtype.kind not in "iuf"):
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



def minimize_bounded(objective, lower, upper, options=None):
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
        evaluate(lower)
        return lower
    # +Inf can reject a model candidate. Brent's interpolation can temporarily
    # subtract two such scores while recovering with a golden-section step.
    with np.errstate(invalid="ignore"):
        result = minimize_scalar(evaluate, bounds=(lower, upper), method="bounded",
                                 options={"xatol": tolerance, "maxiter": 500})
    if not result.success or not np.isfinite(result.fun):
        raise NumericalError("fminbnd did not resolve a finite minimum")
    return result.x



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
