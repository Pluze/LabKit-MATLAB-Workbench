"""Value-level LabKit SDK contracts for generated MATLAB calls."""
from numbers import Real
from pathlib import Path

import numpy as np

from dta_tables import detect_type, get_curve_xy
from matlab_subset import string_array, write_image
from matlab_values import Cell, NumericalError, StructVector, Text


def invalid(message):
    raise NumericalError(f"labkit:app:contract:InvalidValue: {message}")


def empty_records():
    return StructVector(fields=("id", "role", "path"), column=True)


def source_record(id, role, path):
    if not all(isinstance(value, str) and value for value in (id, role, path)):
        invalid("Source id, role and path must be nonempty scalar text.")
    return {"id": Text(id), "role": Text(role), "path": Text(path)}


def source_paths(records):
    if isinstance(records, dict):
        records = (records,)
    elif not isinstance(records, StructVector):
        invalid("Source records must contain canonical id, role, and path fields.")
    values = []
    for record in records:
        if (not isinstance(record, dict) or tuple(record) != ("id", "role", "path")
                or not isinstance(record["path"], str) or not record["path"]):
            invalid("Source records must contain canonical id, role, and path fields.")
        values.append(record["path"])
    return np.asarray(values, dtype=str).reshape(-1, 1)


def table_cell_selection(indices):
    cells = np.atleast_2d(indices)
    if (cells.ndim != 2 or cells.shape[1] != 2 or cells.dtype.kind not in "iuf"
            or not np.all(np.isfinite(cells) & (cells >= 1) & (cells == np.floor(cells)))
            or len(np.unique(cells, axis=0)) != len(cells)):
        invalid("TableCellSelection requires unique positive row/column index pairs.")
    return {"type": "TableCellSelection", "CellIndices": cells.astype(float)}


def list_selection(*options, **named):
    if len(options) % 2:
        raise NumericalError("labkit:app:contract:UnknownArgument: Expected option pairs.")
    supplied = {}
    for key, value in [*zip(options[::2], options[1::2]), *named.items()]:
        name = {"Ids": "Ids", "Indices": "Indices"}.get(key) if isinstance(key, str) else None
        if name is None or name in supplied:
            raise NumericalError("labkit:app:contract:UnknownArgument: Unknown or duplicate selection option.")
        supplied[name] = value
    id_values = supplied.get("Ids", ())
    ids = [id_values] if isinstance(id_values, str) else np.asarray(id_values, dtype=object).flatten(order="F").tolist()
    if not all(isinstance(item, str) and item for item in ids) or len(set(ids)) != len(ids):
        invalid("Selection Ids must be unique nonempty text.")
    idx_values = np.asarray(supplied.get("Indices", ()))
    if idx_values.ndim > 2 or (idx_values.ndim == 2 and idx_values.size and idx_values.shape[0] != 1):
        invalid("Selection Indices must be a row.")
    indices = idx_values.ravel().tolist()
    if not all(isinstance(i, Real) and not isinstance(i, bool) and np.isfinite(i)
               and i >= 1 and int(i) == i for i in indices) or len(set(indices)) != len(indices):
        invalid("Selection Indices must be unique positive integers.")
    if ids and indices and len(ids) != len(indices):
        invalid("Selection Ids and Indices must have equal lengths.")
    return {"type": "ListSelection", "Ids": ids, "Indices": [int(i) for i in indices]}


def read_rhs_window(*args):
    from rhs_link import read_window

    return read_window(*args)


def index_rhs_file(filepath):
    from rhs_link import index_file

    return index_file(filepath)


def read_biosignal_recording(*args):
    from biosignal_link import read_recording

    return read_recording(*args)


def load_dta_file(*args):
    from dta_link import load_file

    return load_file(*args)


def get_dta_column(curve, name):
    from dta_link import get_column

    return get_column(curve, name, matlab_shape=True)


def detect_dta_pulses(*args):
    from dta_link import detect_pulses

    return detect_pulses(*args)


def get_main_dta_curve(tables):
    from dta_link import get_main_curve

    return get_main_curve(tables)


def image_write_file(image, path):
    value = string_array(path)
    if isinstance(value, np.ndarray) and value.size == 1:
        value = value.item()
    if not isinstance(value, str) or not value.strip():
        raise NumericalError("Image output path must be a nonempty text scalar.",
                             identifier="labkit:image:InvalidOutputPath")
    try:
        Path(value).parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise NumericalError("Unable to create the image output folder.") from error
    write_image(image, value)
