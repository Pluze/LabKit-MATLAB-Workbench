"""Decode the supported MAT object values through the optional mat-io backend."""
from matio import load_from_mat
from matio.utils.matclass import EmptyMatStruct, MatReadError
import numpy as np

from matlab_subset import NumericalError, StructVector, Text, Unsupported, mat_value


def convert(value):
    if isinstance(value, EmptyMatStruct):
        if value.shape == (1, 1):
            return {}
        if value.size == 0:
            return StructVector(column=value.shape[1] == 1)
        raise Unsupported("Nonempty fieldless struct arrays are not linked")
    if isinstance(value, np.ndarray):
        if value.dtype.names and value.size == 1:
            return {name: convert(value.flat[0][name]) for name in value.dtype.names}
        if value.dtype.kind == "T":
            if not all(isinstance(item, str) for item in value.flat):
                raise Unsupported("Missing MAT string elements are not linked")
            if value.size == 1:
                return Text(value.item())
            return np.asarray(value.tolist(), dtype=str).reshape(value.shape)
        if value.dtype.kind == "U" and value.shape == (1,):
            return value.item()
    return mat_value(value)


def read_mat_objects(path, variables):
    try:
        result = load_from_mat(path, variable_names=list(variables))
    except (OSError, MatReadError, ValueError, TypeError, IndexError, KeyError) as error:
        raise NumericalError("Unable to decode objects in the selected MAT file.") from error
    return {name: convert(result[name]) for name in variables if name in result}
