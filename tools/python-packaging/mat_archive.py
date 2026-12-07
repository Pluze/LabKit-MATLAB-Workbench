"""Named MAT inventories, loading and atomic writes for the Python target."""
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zlib import error as CompressionError

import numpy as np

from matlab_dimensions import matlab_shape
from matlab_values import Cell, NumericalError, StructVector, Unsupported, cell_spread


def mat_value(value):
    if type(value) is not np.ndarray:
        raise Unsupported("MAT variable type is outside the linked value subset")
    if value.dtype.names is not None:
        if value.size != 1:
            raise Unsupported("MAT loading currently links scalar structures")
        record = value.flat[0]
        return {key: mat_value(record[key]) for key in value.dtype.names}
    if value.dtype.kind in "bifu":
        return value[0, 0] if value.shape == (1, 1) else value
    if value.dtype.kind == "U" and value.ndim == 2 and value.shape[0] <= 1:
        return "".join(value.flat)
    raise Unsupported("MAT variable type is outside the linked value subset")


def mat_path(filename):
    path = Path(filename)
    return path if path.suffix else path.with_suffix(".mat")


def mat_directory(mode, filename):
    from scipy.io import whosmat
    from scipy.io.matlab import MatReadError

    if mode != "-file" or not isinstance(filename, str):
        raise Unsupported("MAT inventory requires -file and a scalar MAT path")
    try:
        entries = whosmat(mat_path(filename), appendmat=False)
    except NotImplementedError as error:
        raise NumericalError("This MAT file format is unsupported by the Python reader.") from error
    except (OSError, MatReadError, ValueError, CompressionError) as error:
        raise NumericalError("Unable to read the selected MAT file.") from error
    # SciPy exposes the MAT v5 object workspace as an internal pseudo-variable.
    return sorted((name, shape, kind) for name, shape, kind in entries if name != "__function_workspace__")


def mat_inventory(mode, filename):
    names = sorted({name for name, _, _ in mat_directory(mode, filename)})
    return Cell(names, shape=(len(names), 1))


def mat_details(mode, filename, *variables):
    if not all(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name)
               for name in variables):
        raise Unsupported("MAT details supports explicit variable names")
    return StructVector(({"name": str(name), "size": np.asarray(shape), "class": str(kind)}
                         for name, shape, kind in mat_directory(mode, filename)
                         if not variables or name in variables),
                        fields=("name", "size", "class"), column=True)


def load_mat(filename, *variables):
    import warnings

    from scipy.io import loadmat
    from scipy.io.matlab import MatReadError

    if not isinstance(filename, str) or not variables or not all(
            isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name)
            for name in variables):
        raise Unsupported("load currently requires a MAT path and explicit variable names")
    path = mat_path(filename)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", np.exceptions.ComplexWarning)
            result = loadmat(path, variable_names=variables, matlab_compatible=True, appendmat=False)
    except NotImplementedError as error:
        raise NumericalError("This MAT file format is unsupported by the Python reader.") from error
    except np.exceptions.ComplexWarning as error:
        raise Unsupported("Complex MAT values are not linked") from error
    except (OSError, MatReadError, ValueError, CompressionError) as error:
        raise NumericalError("Unable to read the selected MAT file.") from error
    unsupported = None
    converted = {}
    try:
        converted = {name: mat_value(result[name]) for name in variables if name in result}
    except Unsupported as error:
        unsupported = error
    pending = [name for name in variables if name not in converted]
    if not pending:
        return converted
    try:
        from mat_objects import read_mat_objects
    except ModuleNotFoundError as error:
        if error.name not in ("mat_objects", "matio"):
            raise
        if unsupported is not None:
            raise unsupported from error
        return converted
    converted.update(read_mat_objects(path, pending))
    return {name: converted[name] for name in variables if name in converted}


def mat_write_value(value):
    if type(value) is str and all(ord(letter) <= 0xffff for letter in value):
        return value
    if isinstance(value, (bool, np.bool_)):
        return np.bool_(value)
    if type(value) in (int, float):
        return float(value)
    if isinstance(value, (np.ndarray, np.number)):
        data = np.asarray(value)
        # The target also uses int64 for untyped MATLAB literals and indices.
        # Until those representations are distinguished, refuse ambiguous arrays.
        if data.dtype.kind in "bifu" and data.dtype != np.dtype("int64"):
            return data.reshape(matlab_shape(data))
    if isinstance(value, Cell):
        data = np.empty(value.shape, dtype=object, order="F")
        for index, item in enumerate(cell_spread(value)):
            data.ravel(order="F")[index] = mat_write_value(item)
        return data
    if type(value) is dict and value and all(
            isinstance(key, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", key) for key in value):
        return {key: mat_write_value(item) for key, item in value.items()}
    raise NumericalError("MAT export cannot preserve the class or shape of this value.",
                         identifier="labkit:python:UnsupportedMatValue")


def save_mat_fields(filename, variables):
    if not isinstance(variables, dict) or not all(
            isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", name)
            for name in variables):
        raise NumericalError("MAT export requires a scalar struct of valid variable names.")
    save_mat(filename, variables)


def save_mat(filename, variables):
    from scipy.io import savemat

    if not isinstance(filename, str) or not filename or "\x00" in filename:
        raise NumericalError("MAT export requires a file path.")
    path = Path(filename)
    if not path.suffix:
        path = path.with_suffix(".mat")
    writer = None
    try:
        contents = {name: mat_write_value(value) for name, value in variables.items()}
    except NumericalError as error:
        try:
            from mat_objects import write_mat_objects
        except ModuleNotFoundError as missing:
            if missing.name not in ("mat_objects", "matio"):
                raise
            raise error from missing
        writer = write_mat_objects
    if writer is None:
        write_mat_file(path, lambda temporary: savemat(temporary, contents, appendmat=False, long_field_names=True))
    else:
        write_mat_file(path, lambda temporary: writer(temporary, variables))


def write_mat_file(path, write):
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
        write(temporary)
        temporary.replace(path)
    except (OSError, ValueError, OverflowError) as error:
        raise NumericalError("Unable to write the selected MAT file.") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
