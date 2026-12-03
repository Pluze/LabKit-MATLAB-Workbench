"""Value-level LabKit SDK contracts for generated MATLAB calls."""
from numbers import Real

import numpy as np

from dta_tables import detect_type, get_curve_xy
from matlab_subset import NumericalError, StructVector


def invalid(message):
    raise NumericalError(f"labkit:app:contract:InvalidValue: {message}")


def empty_records():
    return StructVector()


def source_record(id, role, path):
    if not all(isinstance(value, str) and value for value in (id, role, path)):
        invalid("Source id, role and path must be nonempty scalar text.")
    return {"id": id, "role": role, "path": path}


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
