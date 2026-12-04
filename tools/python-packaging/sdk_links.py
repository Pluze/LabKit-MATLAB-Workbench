"""Value-level LabKit SDK contracts for generated MATLAB calls."""
from numbers import Real
from pathlib import Path

import numpy as np

from dta_tables import detect_type, get_curve_xy
from matlab_subset import (AnonymousFunction, Cell, NestedFunction, NumericalError, StructVector, Table, Text, Unsupported,
                           cell_spread, convolve_same, file_parts, interpolate_grid, invoke_nested, is_float,
                           read_image, string_array, write_image)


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


def list_biosignal_channels(recording):
    from biosignal_link import list_channels

    return list_channels(recording)


def get_biosignal_channel(recording, channel):
    from biosignal_link import get_channel

    return get_channel(recording, channel)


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


def image_read_files(paths, opts=None):
    defaults = dict(Normalize=True, AllowEmpty=True, ValidateExtensions=True, RequireExisting=True)
    if opts is None:
        opts = {}
    if not isinstance(opts, dict) or isinstance(opts, Table) or opts.keys() - (defaults.keys() | {"progressFcn"}):
        raise NumericalError("Invalid image read options.", identifier="labkit:image:InvalidOptions")
    flags = {}
    for name, default in defaults.items():
        value = np.asarray(opts.get(name, default))
        if value.size != 1 or value.dtype.kind not in "biuf" or np.isnan(value.item()):
            raise NumericalError(f"{name} must be a logical scalar.", identifier="labkit:image:InvalidOptions")
        flags[name] = bool(value.item())
    callback = opts.get("progressFcn")
    if isinstance(callback, np.ndarray) and not callback.size:
        callback = None
    if callback is not None and not (isinstance(callback, NestedFunction)
                                     or isinstance(callback, AnonymousFunction) and callback.arity == 1):
        raise NumericalError("progressFcn must be a function handle when provided.",
                             identifier="labkit:image:InvalidOptions")

    if isinstance(paths, str):
        raw_paths = [paths]
    elif isinstance(paths, Cell):
        raw_paths = cell_spread(paths)
    elif isinstance(paths, np.ndarray) and (paths.dtype.kind == "U" or not paths.size):
        raw_paths = paths.ravel(order="F")
    else:
        raise NumericalError("Image paths must be char, string, or a cell array.",
                             identifier="labkit:image:InvalidPaths")
    if not all(isinstance(path, str) for path in raw_paths):
        raise NumericalError("Image paths must be text.", identifier="labkit:image:InvalidPaths")
    paths = [Text(path.strip()) for path in raw_paths if path.strip()]
    if not paths and not flags["AllowEmpty"]:
        raise NumericalError("Select at least one image file.", identifier="labkit:image:NoPaths")
    if flags["ValidateExtensions"]:
        supported = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
        for path in paths:
            if Path(path).suffix.lower() not in supported:
                raise NumericalError(f"Unsupported image file type: {path}", identifier="labkit:image:UnsupportedImageFile")

    def report(stage, index, path, name):
        progress = dict(stage=Text(stage), index=index, count=len(paths), path=path, name=name)
        if isinstance(callback, AnonymousFunction):
            callback.function(progress)
        elif isinstance(callback, NestedFunction):
            invoke_nested(callback, 0, progress)

    records = StructVector(fields=("path", "name", "image"), column=True)
    for index, path in enumerate(paths, 1):
        if flags["RequireExisting"] and not Path(path).is_file():
            raise NumericalError(f"Image file does not exist: {path}", identifier="labkit:image:ImageFileNotFound")
        name = image_display_name(path)
        report("beforeRead", index, path, name)
        image = read_image(path)
        if flags["Normalize"]:
            image = np.clip(ensure_rgb(image_to_double(image)), 0, 1)
        records.append(dict(path=path, name=name, image=image))
        report("afterRead", index, path, name)
    return records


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


def image_resize_to_fit(image, *pairs, **named):
    defaults = {"maxheight": np.inf, "maxwidth": np.inf, "allowupscale": False, "method": "bilinear"}
    if len(pairs) % 2:
        raise NumericalError("Expected resize options as name/value pairs.")
    seen = set()
    for name, value in (*zip(pairs[::2], pairs[1::2], strict=True), *named.items()):
        key = name.lower() if isinstance(name, str) else ""
        if key not in defaults or key in seen:
            raise NumericalError(f"Unsupported or repeated image resize option: {name}.")
        defaults[key] = value
        seen.add(key)
    height, width, upscale, method = (defaults[key] for key in defaults)
    if any(not isinstance(value, Real) or isinstance(value, (bool, np.bool_)) or not value > 0
           for value in (height, width)):
        raise NumericalError("Image resize limits must be positive numeric scalars.")
    if not isinstance(upscale, (Real, np.bool_)) or np.isnan(upscale):
        raise NumericalError("AllowUpscale must be a logical scalar.")
    if not isinstance(method, str) or method.lower() not in ("bilinear", "nearest"):
        raise NumericalError('Method must be "bilinear" or "nearest".', identifier="labkit:image:InvalidResizeMethod")
    data = np.asarray(image)
    if data.ndim > 3 or data.dtype.kind not in "biuf":
        raise Unsupported("Image resizing requires a real numeric or logical image.")
    if not data.size:
        return data.copy(), 1.
    data = np.atleast_2d(data)
    rows, columns = data.shape[:2]
    scale = min(height / rows, width / columns)
    if not upscale:
        scale = min(scale, 1.)
    if not np.isfinite(scale) or scale <= 0:
        scale = 1.
    if abs(scale - 1) < np.finfo(float).eps:
        return data.copy(), scale
    target_rows, target_columns = (max(1, int(np.floor(extent * scale + .5))) for extent in (rows, columns))
    y = np.linspace(0, rows - 1, target_rows)
    x = np.linspace(0, columns - 1, target_columns)
    if method.lower() == "nearest":
        result = data[np.ix_(np.floor(y + .5).astype(int), np.floor(x + .5).astype(int))]
    else:
        qx, qy = np.meshgrid(x, y)
        planes = data if data.ndim == 3 else data[:, :, None]
        resized = []
        for plane in np.moveaxis(planes, 2, 0):
            values = plane.astype(float)
            if rows == 1:
                values = np.repeat(values, 2, axis=0)
            if columns == 1:
                values = np.repeat(values, 2, axis=1)
            resized.append(interpolate_grid(np.arange(values.shape[1]), np.arange(values.shape[0]),
                                            values, qx, qy, "linear", np.nan))
        result = np.stack(resized, axis=2) if data.ndim == 3 else resized[0]
        if data.dtype.kind in "biu":
            result = np.copysign(np.floor(np.abs(result) + .5), result)
            limits = (0, 1) if data.dtype.kind == "b" else (np.iinfo(data.dtype).min, np.iinfo(data.dtype).max)
            result = np.clip(result, *limits)
        result = result.astype(data.dtype)
    return result, scale


def image_mean_filter(image, window):
    data = np.atleast_2d(np.asarray(image))
    if data.ndim > 3 or data.dtype.kind not in "biuf" or not isinstance(window, Real) or not np.isfinite(window):
        raise Unsupported("Mean filtering requires a real image and finite scalar window.")
    if not data.size:
        return data.astype(float)
    width = max(1, int(np.floor(window + .5)))
    row_kernel = np.ones((1, width))
    column_kernel = np.ones((width, 1))

    def filter_sum(plane):
        return convolve_same(convolve_same(plane.astype(float), row_kernel, "same"), column_kernel, "same")

    count = filter_sum(np.ones(data.shape[:2]))
    if data.ndim == 2:
        return filter_sum(data) / np.maximum(count, np.finfo(float).eps)
    return np.stack([filter_sum(plane) / np.maximum(count, np.finfo(float).eps)
                     for plane in np.moveaxis(data, 2, 0)], axis=2)


def image_to_double(image, image_type=None):
    if image_type is not None and (
            not isinstance(image_type, str) or image_type.lower() != "indexed"):
        raise NumericalError('The optional image type must be "indexed".',
                             identifier="labkit:image:im2double:InvalidImageType")
    data = np.asarray(image)
    if data.dtype.kind == "b" or is_float(data) and data.dtype.kind != "c":
        return data.astype(float)
    if data.dtype in (np.dtype("uint8"), np.dtype("uint16")):
        values = data.astype(float)
        return values + 1 if image_type is not None else values / np.iinfo(data.dtype).max
    if data.dtype == np.dtype("int16"):
        limits = np.iinfo(data.dtype)
        return (data.astype(float) - limits.min) / (limits.max - limits.min)
    raise NumericalError("Unsupported image class.", identifier="labkit:image:im2double:UnsupportedClass")


def ensure_rgb(image):
    data = np.asarray(image)
    if data.dtype.kind not in "bifu" or data.ndim > 3:
        raise NumericalError("Expected a real grayscale or color image.")
    if not data.size:
        return data.copy()
    data = np.atleast_2d(data)
    if data.ndim == 2:
        data = data[:, :, None]
    if data.shape[2] == 1:
        return np.repeat(data, 3, axis=2)
    if data.shape[2] == 2:
        raise NumericalError("Image data must have one, three, or more than three channels.",
                             identifier="labkit:image:ensureRgb:InvalidChannelCount")
    return data[:, :, :3].copy()


def rgb_to_gray(image):
    data = np.atleast_2d(np.asarray(image))
    if not (is_float(data) and data.dtype.kind != "c" or
            data.dtype in (np.dtype("uint8"), np.dtype("uint16"), np.dtype("int16"))):
        raise NumericalError("Expected supported real numeric RGB data.")
    if data.ndim not in (2, 3) or data.shape[-1] != 3:
        raise NumericalError("Input must be an M-by-N-by-3 RGB image or an M-by-3 colormap.",
                             identifier="labkit:image:rgb2gray:InvalidShape")
    # ITU-R BT.601 weights match the public MATLAB facade.
    red, green, blue = np.moveaxis(data.astype(float), -1, 0)
    gray = 0.2989 * red + 0.5870 * green + 0.1140 * blue
    if not is_float(data):
        gray = np.copysign(np.floor(np.abs(gray) + 0.5), gray).astype(data.dtype)
    elif data.dtype.kind == "f":
        gray = gray.astype(data.dtype)
    return np.repeat(gray[:, None], 3, axis=1) if data.ndim == 2 else gray


def image_display_name(path):
    value = string_array(path)
    if isinstance(value, np.ndarray):
        if value.size != 1:
            raise NumericalError("displayName expects one path value.", identifier="labkit:image:InvalidPath")
        value = Text(value.item())
    _, stem, extension = file_parts(value)
    return Text(stem + extension or value.strip())
