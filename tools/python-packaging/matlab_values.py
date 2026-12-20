"""Core MATLAB value types, character dimensions, and catchable diagnostics."""
from dataclasses import dataclass
from itertools import chain
import re

import numpy as np


class NumericalError(ValueError):
    """A target error eligible for a MATLAB catch block."""

    def __init__(self, message, *, identifier=None, causes=()):
        if identifier is None:
            tagged = re.fullmatch(r"([A-Za-z]\w*(?::[A-Za-z]\w*)+): (.*)", message, re.DOTALL)
            identifier, message = tagged.groups() if tagged else ("", message)
        self.identifier = identifier
        self.message = message
        self.causes = causes
        super().__init__(f"{identifier}: {message}" if identifier else message)

    def __getitem__(self, field):
        if field == "identifier":
            return Text(self.identifier)
        if field == "message":
            return Text(self.message)
        if field == "cause":
            shape = (len(self.causes), 1) if self.causes else (0, 0)
            return Cell(self.causes, shape=shape)
        raise Unsupported(f"Unlinked MATLAB exception field {field!r}")


class Unsupported(TypeError):
    pass


@dataclass(frozen=True)
class AnonymousFunction:
    function: object
    arity: int
    discard: object = None

    def __deepcopy__(self, memo):
        return self


@dataclass(frozen=True)
class NestedFunction:
    function: object
    outputs: int

    def __deepcopy__(self, memo):
        return self


@dataclass(frozen=True)
class RendererFactory:
    function: object
    arguments: tuple

    def create(self):
        handle = self.function(*self.arguments, _m_nargout=1)
        if not isinstance(handle, NestedFunction) or handle.outputs != 0:
            raise Unsupported("Renderer factory must return a no-output MATLAB function handle")
        return handle.function


def invoke_nested(handle, outputs, *args):
    if not isinstance(handle, NestedFunction):
        raise Unsupported("Expected a compiled nested function handle")
    if outputs > handle.outputs:
        raise NumericalError("Too many output arguments.", identifier="MATLAB:maxlhs")
    result = handle.function(*args, _m_nargout=outputs)
    if outputs == 1 and handle.outputs > 1:
        return result[0]
    return result[:outputs] if 1 < outputs < handle.outputs else result


def invoke_handle(handle, outputs, *args):
    if isinstance(handle, AnonymousFunction):
        if outputs > 1:
            raise NumericalError("Too many output arguments.", identifier="MATLAB:maxlhs")
        if outputs == 0 and handle.discard is not None:
            if len(args) != handle.arity:
                raise NumericalError("Anonymous function received an incorrect number of inputs")
            handle.discard(*args)
            return None
        return invoke_anonymous(handle, *args)
    return invoke_nested(handle, outputs, *args)


def invoke_anonymous(handle, *args):
    if handle.arity != len(args):
        raise NumericalError("Anonymous function received an incorrect number of inputs")
    return handle.function(*args)


class RuntimeHandle:
    """Identity and lifecycle hooks for opaque target runtime resources."""

    def __deepcopy__(self, memo):
        return self

    def __setitem__(self, name, value):
        raise NumericalError("Dot assignment requires a scalar structure or compatible object")

    def is_valid(self):
        raise Unsupported("isvalid requires a supported target handle")

    def delete(self):
        raise Unsupported("delete requires a supported target handle")


class VideoHandle(RuntimeHandle):
    """Reference identity shared by video readers and writers."""

    def delete(self):
        self.close()


class TimerHandle(RuntimeHandle):
    """Reference identity for a target timer."""

    def is_valid(self):
        return not self.deleted


class Text(str):
    """MATLAB scalar string, distinguished from a char row for concatenation."""


text = Text


class Cell(list):
    """A cell vector with an explicit empty and singleton shape."""

    def __init__(self, values=(), *, shape=None):
        super().__init__(values)
        self.shape = shape if shape is not None else ((1, len(self)) if self else (0, 0))


class CellRows(Cell):
    """Rectangular cells stored as equally sized rows."""

    def __init__(self, values=(), *, shape=None):
        super().__init__(values, shape=shape)
        if shape is None:
            self.shape = (len(self), len(self[0]) if self else 0)


def cell_literal_rows(rows):
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise NumericalError("Cell rows must have equal width.", identifier="MATLAB:catenate:dimensionMismatch")
    if width <= 1:
        return Cell(chain.from_iterable(rows), shape=(len(rows), width))
    return CellRows(rows, shape=(len(rows), width))


def cell_spread(value):
    """Expand a cell array in MATLAB linear (column-major) order."""
    if not isinstance(value, Cell):
        raise Unsupported("Comma-separated expansion requires a cell array")
    if isinstance(value, CellRows):
        return list(chain.from_iterable(zip(*value, strict=True)))
    return value


class StructVector(list):
    """A vector of scalar records with parenthesis indexing."""

    def __init__(self, values=(), *, fields=None, column=None, empty_square=None):
        super().__init__(values)
        self.column = getattr(values, "column", False) if column is None else column
        self._fields = tuple(fields) if fields is not None else ()
        self.empty_square = getattr(values, "empty_square", False) if empty_square is None else empty_square

    @property
    def shape(self):
        if not self and self.empty_square:
            return (0, 0)
        return (len(self), 1) if self.column else (1, len(self))

    def __getitem__(self, key):
        if isinstance(key, str):
            if len(self) != 1:
                raise Unsupported("Scalar field access requires exactly one structure record")
            return super().__getitem__(0)[key]
        return super().__getitem__(key)

    @property
    def fields(self):
        return tuple(self[0]) if self else self._fields


MISSING = object()


def char_units(value):
    return np.frombuffer(value.encode("utf-16-le", errors="surrogatepass"), dtype="<u2")


def char_from_units(value):
    return np.asarray(value, dtype="<u2").tobytes().decode("utf-16-le", errors="surrogatepass")


def strlength(value):
    if isinstance(value, str):
        return len(value.encode("utf-16-le", errors="surrogatepass")) // 2
    if isinstance(value, np.ndarray) and value.dtype.kind == "U":
        return np.array([strlength(item) for item in value.flat], dtype=int).reshape(value.shape)
    raise Unsupported("strlength requires a char row or string array")


def vector(value):
    result = np.asarray(value)
    if result.ndim == 2 and 1 in result.shape:
        result = result.ravel(order="F")
    if result.ndim != 1 or result.dtype.kind not in "bifu":
        raise Unsupported("Expected a real numeric vector")
    return result


def is_float(value):
    if isinstance(value, (bool, np.bool_)):
        return False
    if isinstance(value, (int, float, complex, np.floating, np.complexfloating)):
        return True
    if isinstance(value, (np.ndarray, np.integer)):
        dtype = value.dtype
        # Integer-valued MATLAB double literals and their untyped arrays use native int.
        return dtype.kind in "fc" or dtype == np.dtype(int)
    return False
