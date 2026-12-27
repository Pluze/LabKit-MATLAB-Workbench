"""MATLAB dimensions for target data values."""
import numpy as np

from matlab_datetime import DateTimeColumn, MissingDateTimes
from matlab_table import TableColumn
from matlab_values import Cell, StructVector, Unsupported, strlength


def matlab_shape(value):
    if isinstance(value, (Cell, StructVector, DateTimeColumn, MissingDateTimes)):
        return value.shape
    if type(value) is str:
        return (1, strlength(value)) if value else (0, 0)
    shape = np.shape(value)
    if not shape:
        return (1, 1)
    if len(shape) == 1:
        return (shape[0], 1) if isinstance(value, TableColumn) else (1, shape[0])
    while len(shape) > 2 and shape[-1] == 1:
        shape = shape[:-1]
    return shape


def first_nonsingleton_axis(shape):
    return next((axis for axis, size in enumerate(shape) if size != 1), 0)


def aligned_operands(left, right):
    """Expand from the first MATLAB dimension, with absent trailing axes of size one."""
    if not np.ndim(left) or not np.ndim(right) or np.shape(left) == np.shape(right):
        return left, right
    a, b = matlab_shape(left), matlab_shape(right)
    rank = max(len(a), len(b))
    a += (1,) * (rank - len(a))
    b += (1,) * (rank - len(b))
    if not all(x == y or x == 1 or y == 1 for x, y in zip(a, b, strict=True)):
        raise Unsupported("Array dimensions must match or be singleton")
    return np.reshape(left, a), np.reshape(right, b)
