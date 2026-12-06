"""Table value storage and column semantics shared by Python target adapters."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from numbers import Real

import numpy as np

from matlab_datetime import DateTimeColumn, DateTimeValue, MissingDateTimes, datetime_column
from matlab_values import Cell, NumericalError, StructVector, Text, Unsupported, cell_spread


def is_table_column(column):
    return isinstance(column, DateTimeColumn) or isinstance(column, (np.ndarray, Cell)) and np.ndim(column) == 1


def table_column_storage(column):
    if isinstance(column, (DateTimeValue, MissingDateTimes)):
        return datetime_column((column,))
    if isinstance(column, (Text, Real, np.bool_)):
        return np.atleast_1d(column)
    if isinstance(column, np.ndarray) and column.ndim == 2 and column.shape[1] == 1:
        return column[:, 0]
    return column


class TableColumn(np.ndarray):
    """A stored vector read as a MATLAB table column."""


class Table(dict):
    def __getitem__(self, key):
        if key == "Properties":
            return {"VariableNames": Cell(self.keys())}
        column = super().__getitem__(key)
        return column.view(TableColumn) if isinstance(column, np.ndarray) else column

    def __setitem__(self, key, column):
        column = table_column_storage(column)
        if not is_table_column(column):
            raise Unsupported("Table column must be a supported vector")
        if self and len(column) != len(next(iter(self.values()))):
            raise Unsupported("Table column length must match existing rows")
        super().__setitem__(key, column)


def propose_table_edit(table, row, col, value):
    proposed = deepcopy(table)
    name = tuple(proposed)[col]
    column = proposed[name]
    previous = table[name][row]
    if isinstance(column, np.ndarray):
        if column.dtype.kind == "U":
            column = column.astype(np.promote_types(column.dtype, np.asarray(value).dtype))
            previous, value = Text(previous), Text(value)
        elif column.dtype == np.dtype("int64"):
            # Uncast numeric literals currently use int64 storage in the target.
            column = column.astype(float)
            previous = float(previous)
        if column.dtype.kind == "f":
            value = parse_table_float(value)
        elif column.dtype.kind in "iu":
            try:
                numeric = Decimal(value)
            except InvalidOperation as error:
                raise ValueError("Enter a numeric table value.") from error
            bounds = np.iinfo(column.dtype)
            bounded = min(max(numeric, int(bounds.min)), int(bounds.max)) if not numeric.is_nan() else Decimal(0)
            value = int(bounded.to_integral_value(rounding=ROUND_HALF_UP))
        column[row] = value
        proposed[name] = column
        if column.dtype.kind != "U":
            value = column[row]
            if column.dtype.kind == "b":
                previous, value = bool(previous), bool(value)
    else:
        if isinstance(previous, Text):
            value = Text(value)
        elif isinstance(previous, Real) and not isinstance(previous, bool):
            value = parse_table_float(value)
        column[row] = value
    return previous, value, proposed


def parse_table_float(value):
    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Enter a numeric table value.") from error


class Timetable(Table):
    def __init__(self, times, columns):
        super().__init__(columns)
        self.times = times
        self.properties = {
            "DimensionNames": Cell(["Time", "Variables"]),
            "VariableUnits": Cell([""] * len(self)),
            "Description": "",
            "UserData": np.empty((0, 0)),
        }

    def __getitem__(self, key):
        return self.properties if key == "Properties" else super().__getitem__(key)


def struct_to_table(value):
    if isinstance(value, StructVector):
        fields, records = value.fields, value
    elif isinstance(value, dict) and not isinstance(value, Table):
        fields, records = tuple(value), (value,)
    else:
        raise Unsupported("struct2table requires a scalar structure or structure vector")
    columns = []
    for name in fields:
        values = [record[name] for record in records]
        if not values:
            column = np.array([], dtype=float)
        elif all(isinstance(item, Text) for item in values):
            column = np.asarray(values, dtype=str)
        elif all(isinstance(item, (bool, np.bool_)) for item in values):
            column = np.asarray(values, dtype=bool)
        elif all(isinstance(item, Real) and not isinstance(item, (bool, np.bool_)) for item in values):
            column = np.asarray(values, dtype=float)
        elif isinstance(value, StructVector) and len(value) > 1 and all(type(item) is str for item in values):
            column = Cell(values, shape=(len(values), 1))
        else:
            raise Unsupported(f"struct2table does not link the values of field {name!r}")
        columns.append((name, column))
    return Table(columns)


def table_to_array(value):
    if not isinstance(value, Table):
        raise NumericalError("table2array requires a table.")
    if not value:
        return np.empty((0, 0))
    columns = tuple(value.values())
    if not all(isinstance(column, np.ndarray) and column.ndim == 1 for column in columns):
        raise Unsupported("table2array requires linked array-valued variables")
    kinds = {column.dtype.kind for column in columns}
    if kinds == {"U"} or len({column.dtype for column in columns}) == 1 and kinds <= {"b", "i", "u", "f"}:
        return np.column_stack(columns)
    if all(column.dtype in (np.dtype(bool), np.dtype(np.intp), np.dtype(float)) for column in columns):
        # The compiler uses native-width integers for untyped MATLAB indices
        # and ranges. Mixed default-class numeric table values remain doubles.
        return np.column_stack(columns).astype(float, copy=False)
    raise Unsupported("table2array does not link these mixed variable classes")


def table_variable_positions(names, selector):
    if isinstance(selector, Cell):
        selector = cell_spread(selector)
    data = np.asarray(selector)
    if data.ndim > 2 or data.ndim == 2 and 1 not in data.shape:
        raise NumericalError("Expected a vector of table variables")
    flat = data.ravel(order="F")
    if data.dtype.kind == "U":
        try:
            return [names.index(name) for name in flat]
        except ValueError as error:
            raise NumericalError("Unknown table variable") from error
    if data.dtype.kind == "b" and flat.size == len(names):
        return np.flatnonzero(flat).tolist()
    if data.dtype.kind in "iuf" and np.all(np.isfinite(flat) & (flat == np.floor(flat))
                                           & (flat >= 1) & (flat <= len(names))):
        return (flat.astype(np.intp) - 1).tolist()
    raise NumericalError("Invalid table variable selector")


def table_height(value):
    if not isinstance(value, Table):
        raise Unsupported("height requires a supported table")
    return len(next(iter(value.values()), ()))
