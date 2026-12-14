"""MATLAB numeric storage classes and value conversions for target adapters."""
from decimal import Decimal, ROUND_HALF_UP
from numbers import Real

import numpy as np

from matlab_values import Cell, NumericalError, Unsupported, char_units


def logical_array(value):
    if isinstance(value, (Cell, dict)):
        raise NumericalError("Value cannot be converted to logical.", identifier="MATLAB:invalidConversion")
    values = char_units(value) if type(value) is str else np.asarray(value)
    if values.dtype.kind == "c":
        raise NumericalError("Complex values cannot be converted to logical.", identifier="MATLAB:nologicalcomplex")
    if values.dtype.kind not in "bifu":
        raise NumericalError("Value cannot be converted to logical.", identifier="MATLAB:invalidConversion")
    if values.dtype.kind == "f" and np.isnan(values).any():
        raise NumericalError("NaN values cannot be converted to logical.", identifier="MATLAB:nologicalnan")
    result = values.astype(bool)
    return result[()] if result.ndim == 0 else result


NUMERIC_DTYPES = {
    "double": np.dtype("float64"), "single": np.dtype("float32"),
    "int8": np.dtype("int8"), "uint8": np.dtype("uint8"),
    "int16": np.dtype("int16"), "uint16": np.dtype("uint16"),
    "int32": np.dtype("int32"), "uint32": np.dtype("uint32"), "uint64": np.dtype("uint64"),
}


def typecast(value, target):
    data = np.asarray(value, dtype=float) if type(value) in (int, float) else np.asarray(value)
    if (data.dtype not in NUMERIC_DTYPES.values() or not isinstance(target, str)
            or target not in NUMERIC_DTYPES or data.ndim > 2
            or (data.ndim == 2 and data.size and min(data.shape) != 1)):
        raise Unsupported("typecast requires a supported real numeric vector and class")
    dtype = NUMERIC_DTYPES[target]
    if data.nbytes % dtype.itemsize:
        raise NumericalError("Input byte count must be divisible by the output element size",
                             identifier="MATLAB:typecast:notMultipleInputElements")
    result = np.frombuffer(data.tobytes(order="F"), dtype=dtype).copy()
    if result.size == 1:
        return result[0]
    if data.ndim == 2 and data.shape[1] == 1 and data.shape[0] != 1:
        return result.reshape(-1, 1)
    return result.reshape(1, -1)


def swapbytes(value):
    data = np.asarray(value, dtype=float) if type(value) in (int, float) else np.asarray(value)
    if data.dtype not in NUMERIC_DTYPES.values():
        raise Unsupported("swapbytes requires a supported real numeric array")
    result = data.byteswap()
    return result[()] if result.ndim == 0 else result


def is_integer(value):
    return isinstance(value, (np.ndarray, np.integer)) and value.dtype.kind in "iu"


def class_of_numeric(value):
    if isinstance(value, (bool, np.bool_)):
        return "logical"
    if type(value) in (int, float):
        return "double"
    if isinstance(value, (np.ndarray, np.generic)):
        if value.dtype.kind == "b":
            return "logical"
        for name, dtype in NUMERIC_DTYPES.items():
            if value.dtype == dtype:
                return name
    raise Unsupported("class currently links supported real numeric and logical classes")


def cast_numeric(value, target):
    if isinstance(target, str) and target == "logical":
        return logical_array(value)
    data = char_units(value) if type(value) is str else np.asarray(value)
    if not isinstance(target, str) or target not in NUMERIC_DTYPES or data.dtype.kind not in "bifu":
        raise Unsupported("cast requires real data and a supported numeric class")
    dtype = NUMERIC_DTYPES[target]
    if dtype == np.dtype("uint64"):
        if data.dtype.kind == "f":
            rounded = round_scalar(data.astype(float))
            overflow = rounded >= float(2**64)
            safe = np.where(np.isfinite(rounded) & ~overflow, np.maximum(0, rounded), 0).astype(dtype)
            data = np.where(overflow, np.iinfo(dtype).max, safe)
        elif data.dtype.kind == "i":
            data = np.maximum(0, data)
    elif dtype.kind in "iu":
        bounds = np.iinfo(dtype)
        data = np.clip(data.astype(float), bounds.min, bounds.max)
        fraction, integral = np.modf(np.where(np.isnan(data), 0, data))
        data = integral + np.where(np.abs(fraction) >= .5, np.sign(fraction), 0)
    result = data.astype(dtype)
    return result[()] if result.ndim == 0 else result


def cast_like(value, prototype):
    return cast_numeric(value, class_of_numeric(prototype))


def real_double_matrix(value):
    data = np.atleast_2d(value)
    if data.ndim != 2 or data.dtype.kind not in "if" or data.dtype == np.dtype("float32"):
        raise Unsupported("Expected a real double matrix")
    return data.astype(float, copy=False)


def round_scalar(value, digits=None):
    if isinstance(value, np.ndarray) and digits is not None:
        return np.vectorize(lambda item: round_scalar(item, digits), otypes=[float])(value)
    if isinstance(value, np.ndarray) and value.dtype.kind in "fiu" and digits is None:
        if value.dtype.kind != "f":
            return value.copy()
        result = value.copy()
        mask = np.isfinite(value)
        integral = np.trunc(value[mask])
        result[mask] = integral + np.copysign(np.abs(value[mask] - integral) >= 0.5, value[mask])
        return result
    if not isinstance(value, Real):
        raise Unsupported("round currently links one real scalar")
    if not np.isfinite(value):
        return value
    if digits is not None:
        if not isinstance(digits, Real) or int(digits) != digits or abs(digits) > 15:
            raise Unsupported("Only integer decimal precision from -15 to 15 is linked")
        return float(round_decimal(value, int(digits)))
    integral = np.trunc(value)
    return integral + np.copysign(float(abs(value - integral) >= 0.5), value)

def round_decimal(value, digits):
    decimal = Decimal(str(value))
    factor = Decimal(1).scaleb(-digits)
    if decimal.adjusted() >= 16 - digits:
        return decimal
    return decimal.quantize(factor, rounding=ROUND_HALF_UP)


def floating_spacing(value="double"):
    if isinstance(value, str):
        if value not in ("single", "double"):
            raise NumericalError("eps requires single or double.")
        return np.finfo(np.float32 if value == "single" else np.float64).eps
    data = np.asarray(value)
    if data.dtype == np.dtype(int):  # Untyped integer literals represent MATLAB doubles.
        data = data.astype(np.float64)
    if data.dtype not in (np.dtype("float32"), np.dtype("float64")):
        raise NumericalError("eps requires a single or double input.")
    info = np.finfo(data.dtype)
    # Clamp zero and subnormals to the spacing of the smallest normal value.
    _, power = np.frexp(data)
    exponent = np.where(data == 0, info.minexp, np.maximum(power - 1, info.minexp))
    spacing = np.ldexp(np.ones_like(data), exponent - info.nmant)
    result = np.where(np.isfinite(data), spacing, np.nan)
    return result[()] if result.ndim == 0 else result
