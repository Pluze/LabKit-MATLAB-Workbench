"""Convert MAT object values using the optional, locked mat-io backend."""
from datetime import UTC, datetime, timedelta
import warnings
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from matio import load_from_mat, save_to_mat
from matio.utils.matclass import EmptyMatStruct, MatlabOpaque, MatConvertWarning, MatReadError
from matio.utils.matconvert import convert_mat_to_py, convert_py_to_mat
from matio.utils.matheaders import read_mat_header
import numpy as np
import pandas as pd

from matlab_datetime import DateTimeColumn, DateTimeValue, MissingDateTimes, datetime_column
from mat_archive import mat_value, mat_write_value
from matlab_dimensions import matlab_shape
from matlab_table import Table, Timetable
from matlab_values import Cell, CellRows, NumericalError, StructVector, Text, Unsupported, cell_spread


class DatetimeMetadataRequired(Unsupported):
    """The default backend decoder discarded datetime zone and format."""


def archive_timezone(zone):
    if not zone:
        return None
    if zone == "UTC":
        return UTC
    try:
        return ZoneInfo(zone)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise Unsupported(f"MAT datetime uses an unavailable time zone: {zone}") from error


def decode_datetime(value):
    props = value.properties
    if value.type_system != "MCOS" or not isinstance(props, dict):
        raise Unsupported("Unsupported MAT datetime representation")
    data = props["data"]
    zone = props["tz"].item() if props["tz"].size else ""
    display = props["fmt"].item() if props["fmt"].size else "dd-MMM-uuuu HH:mm:ss"
    if data.ndim != 2 or data.shape[1] != 1:
        raise Unsupported("MAT datetime import requires column data")
    timezone = archive_timezone(zone)
    if data.dtype.kind not in "fc" or np.isinf(data).any():
        raise Unsupported("MAT datetime import requires finite times or NaT")
    epoch = datetime(1970, 1, 1, tzinfo=UTC if zone else None)
    stamps = []
    for number in data[:, 0]:
        if np.isnan(number.real):
            stamps.append(None)
            continue
        fraction, millis = np.modf(number.real)
        micros = int(millis) * 1000 + round((fraction + number.imag) * 1000)
        stamp = epoch + timedelta(microseconds=micros)
        stamps.append(stamp.astimezone(timezone) if timezone is not None else stamp)
    column = DateTimeColumn(tuple(stamps), zone, display)
    return column[0] if column.shape == (1, 1) else column


def convert(value, *, byte_order=None):
    if isinstance(value, MatlabOpaque):
        if value.classname == "datetime":
            return decode_datetime(value)
        if value.classname == "string" and value.type_system == "MCOS":
            return convert(convert_mat_to_py(value.properties, "string", byte_order=byte_order))
        raise Unsupported(f"Unlinked MAT object class {value.classname}")

    if isinstance(value, EmptyMatStruct):
        if value.shape == (1, 1):
            return {}
        if value.size == 0:
            return StructVector(column=value.shape[1] == 1)
        raise Unsupported("Nonempty fieldless struct arrays are not linked")
    if isinstance(value, pd.DataFrame):
        if not value.index.equals(pd.RangeIndex(len(value))):
            raise Unsupported("MAT tables with explicit row names are not linked")
        table = Table()
        for name, column in value.items():
            if isinstance(column.dtype, pd.StringDtype):
                if column.isna().any():
                    raise Unsupported("Missing MAT table strings are not linked")
                table[name] = np.asarray(column, dtype=str)
            elif column.dtype.kind == "O":
                table[name] = Cell(convert(item, byte_order=byte_order) for item in column)
            elif column.dtype.kind in "biuf":
                table[name] = column.to_numpy()
            else:
                raise Unsupported("Unlinked MAT table column type")
        return table
    if isinstance(value, np.ndarray):
        if value.dtype.kind == "M":
            raise DatetimeMetadataRequired("MAT datetime requires the original time zone metadata")
        if value.dtype.names:
            records = [{name: convert(item[name], byte_order=byte_order) for name in value.dtype.names}
                       for item in value.ravel(order="F")]
            if value.shape == (1, 1):
                return records[0]
            if value.ndim != 2 or value.size and 1 not in value.shape:
                raise Unsupported("Only MAT structure vectors are linked")
            return StructVector(records, fields=value.dtype.names, column=value.shape[1] == 1)
        if value.dtype.kind == "O":
            if value.ndim != 2:
                raise Unsupported("Only two-dimensional MAT cell arrays are linked")
            rows, columns = value.shape
            items = [convert(item, byte_order=byte_order) for item in value.ravel(order="F")]
            if not items or rows == 1 or columns == 1:
                return Cell(items, shape=value.shape)
            return CellRows((items[row::rows] for row in range(rows)), shape=value.shape)
        if value.dtype.kind == "T":
            if not all(isinstance(item, str) for item in value.flat):
                raise Unsupported("Missing MAT string elements are not linked")
            if value.shape == (1, 1):
                return Text(value.item())
            return np.asarray(value.tolist(), dtype=str).reshape(value.shape)
        if value.dtype.kind == "U" and value.shape == (1,):
            return value.item()
    return mat_value(value)


def encode_timetable(value, frame):
    properties = value.properties
    dimensions = cell_spread(properties["DimensionNames"])
    units = cell_spread(properties["VariableUnits"])
    description = properties["Description"]
    if (len(dimensions) != 2 or not all(isinstance(name, str) and name for name in dimensions)
            or len(units) != frame.shape[1] or not all(isinstance(unit, str) for unit in units)
            or not isinstance(description, str)):
        raise Unsupported("MAT timetable metadata requires dimensions, column units and text description")
    # mat-io 1.0.2 uses the index dtype to build a timetable but drops its
    # attributes. Write them into the encoded object and keep duration doubles.
    frame.index = pd.TimedeltaIndex(np.zeros(len(frame), dtype="timedelta64[ns]"), name=dimensions[0])
    result = convert_py_to_mat(frame, "timetable")
    timetable = result.properties["any"][0, 0]
    timetable["dimNames"] = np.asarray([dimensions], dtype=object)
    timetable["varUnits"] = np.asarray([units], dtype=object)
    timetable["arrayProps"]["Description"][0, 0] = str(description)
    timetable["arrayProps"]["UserData"][0, 0] = encode(properties["UserData"])
    timetable["rowTimes"] = MatlabOpaque(
        properties={"millis": value.times[:, None] * 1000, "fmt": "s"},
        classname="duration", type_system="MCOS")
    return result


def encode_datetime(value):
    column = datetime_column((value,))
    archive_timezone(column.zone)
    epoch = datetime(1970, 1, 1, tzinfo=UTC if column.zone else None)
    data = np.full(column.shape, complex(np.nan), dtype=np.complex128)
    for index, stamp in enumerate(column.values):
        if stamp is None:
            continue
        elapsed = stamp - epoch
        micros = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
        whole, remainder = divmod(micros, 1000)
        fractional = remainder / 1000
        rounded = whole + fractional
        # MATLAB stores the rounding residual separately from epoch milliseconds.
        data[index, 0] = complex(rounded, fractional - (rounded - whole))
    zone = np.asarray([column.zone]) if column.zone else np.empty((0, 0), dtype=str)
    display = np.asarray([column.format]) if column.format else np.empty((0, 0), dtype=str)
    return MatlabOpaque(properties={"data": data, "tz": zone, "fmt": display},
                        classname="datetime", type_system="MCOS")


def encode(value):
    if isinstance(value, (DateTimeColumn, DateTimeValue, MissingDateTimes)):
        return encode_datetime(value)
    if isinstance(value, Table):
        columns = {}
        for name, column in value.items():
            if isinstance(column, Cell):
                columns[name] = pd.Series([encode(item) for item in cell_spread(column)], dtype=object)
            elif column.dtype.kind == "U":
                columns[name] = pd.Series(column, dtype="string")
            elif column.dtype.kind in "biuf":
                columns[name] = column
            else:
                raise Unsupported("Unlinked MAT table column type")
        frame = pd.DataFrame(columns)
        return encode_timetable(value, frame) if isinstance(value, Timetable) else frame
    if isinstance(value, Text):
        return np.array([[str(value)]], dtype=np.dtypes.StringDType())
    if isinstance(value, StructVector):
        fields = value.fields
        if not fields:
            raise Unsupported("Fieldless MAT structure vectors are not linked")
        data = np.empty(matlab_shape(value), dtype=[(name, object) for name in fields], order="F")
        for index, item in enumerate(value):
            if item.keys() != set(fields):
                raise Unsupported("MAT structure vector fields must agree")
            data.ravel(order="F")[index] = tuple(encode(item[name]) for name in fields)
        return data
    if type(value) is dict:
        return {key: encode(item) for key, item in value.items()}
    if isinstance(value, Cell):
        data = np.empty(value.shape, dtype=object, order="F")
        for index, item in enumerate(cell_spread(value)):
            data.ravel(order="F")[index] = encode(item)
        return data
    if isinstance(value, (np.ndarray, np.number)):
        data = np.asarray(value)
        if data.dtype.kind == "U":
            shape = matlab_shape(data)
            if not data.size:
                # mat-io 1.0.2 cannot concatenate the empty UTF-16 payload.
                # The native v1 string header retains the full empty shape.
                header = np.asarray([[1, len(shape), *shape]], dtype=np.uint64)
                return MatlabOpaque(properties={"any": header}, classname="string", type_system="MCOS")
            return data.astype(np.dtypes.StringDType()).reshape(shape)
        if data.dtype.kind in "biuf":
            return data.reshape(matlab_shape(data))
    return mat_write_value(value)


def read_mat_objects(path, variables):
    try:
        # The normal loader converts datetime to numpy.datetime64. Retry only
        # affected variables with the original object metadata when needed.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=r"(MATLAB datetime was saved|mat_to_datetime: Ignoring)",
                                    category=MatConvertWarning)
            result = load_from_mat(path, variable_names=list(variables))
        converted = {}
        for name in variables:
            if name not in result:
                continue
            try:
                converted[name] = convert(result[name])
            except DatetimeMetadataRequired:
                raw = load_from_mat(path, variable_names=[name], raw_data=True)
                _, _, byte_order = read_mat_header(path)
                converted[name] = convert(raw[name], byte_order=byte_order)
        return converted
    except (OSError, MatReadError, ValueError, TypeError, IndexError, KeyError, OverflowError) as error:
        raise NumericalError("Unable to decode objects in the selected MAT file.") from error


def write_mat_objects(path, variables):
    try:
        save_to_mat(path, {name: encode(value) for name, value in variables.items()}, version="v7")
    except (OSError, ValueError, TypeError, IndexError, KeyError, NotImplementedError) as error:
        raise NumericalError("Unable to encode objects in the selected MAT file.") from error
