"""Target implementation of the biosignal recording contract for numeric text, ACQ and supported MAT data."""
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
from numbers import Real
from pathlib import Path
import re
import struct

import numpy as np

from matlab_subset import (Cell, NumericalError, StructVector, Text, clone, make_unique_strings,
                           make_valid_name, name_length_max, nan, str2double, strip_text)


OPTIONS = {"headerLine", "hasHeader", "timeColumn", "timeUnit", "signalColumns", "fallbackFs",
           "timeRepair", "gapFactor", "useFirstNumericColumnAsTime", "resampleUniform"}
ATTEMPT_FIELDS = ("format", "ok", "message")
UNITS = (("milliseconds", "ms", "msec", "millisecond", 1e-3),
         ("microseconds", "us", "usec", "microsecond", 1e-6),
         ("nanoseconds", "ns", "nsec", "nanosecond", 1e-9))


def channel_records(recording):
    if not isinstance(recording, dict) or "signals" not in recording:
        raise NumericalError("Recording must be a biosignal recording struct.",
                             identifier="labkit:biosignal:InvalidRecording")
    signals = recording["signals"]
    return [signals] if isinstance(signals, dict) else signals


def list_channels(recording):
    return Cell(str(signal["displayName"]) for signal in channel_records(recording))


def get_channel(recording, channel):
    signals = channel_records(recording)
    if not signals:
        raise NumericalError("Recording does not contain numeric biosignal channels.",
                             identifier="labkit:biosignal:NoChannels")
    if isinstance(channel, Real) and not isinstance(channel, (bool, np.bool_)):
        if not 1 <= channel <= len(signals) or int(channel) != channel:
            raise NumericalError("Channel index is out of range.", identifier="labkit:biosignal:InvalidChannelIndex")
        return clone(signals[int(channel) - 1])
    if not isinstance(channel, str):
        raise NumericalError("Channel must be an index, character vector, or scalar string.",
                             identifier="labkit:biosignal:InvalidChannel")
    for field in ("displayName", "name"):
        for signal in signals:
            if signal[field] == channel:
                return clone(signal)
    raise NumericalError(f"Unknown biosignal channel: {channel}.", identifier="labkit:biosignal:UnknownChannel")


def read_recording(filepath, options=None):
    if options is None:
        options = {}
    if not isinstance(options, dict) or options.keys() - OPTIONS:
        raise NumericalError("Expected supported recording options.", identifier="labkit:biosignal:InvalidOptions")
    if not isinstance(filepath, str):
        raise NumericalError("Filepath must be a character vector or scalar string.",
                             identifier="labkit:biosignal:InvalidFilepath")
    filepath = str(filepath)
    path = Path(filepath)
    extension = path.suffix.lower()
    recording = dict(type=Text("biosignalRecording"), version=1, sourcePath=filepath,
                     name=Text(path.name), signals=StructVector(), metadata={})
    info = dict(extension=Text(extension), bytes=nan, detectedFormat=Text("unknown"), resolvedFormat=Text("unknown"))
    status = dict(ok=False, message=Text(""), kind=Text("unknown"), filepath=filepath, format=Text("unknown"),
                  fallbackUsed=False, attempts=StructVector(fields=ATTEMPT_FIELDS), fileInfo=info)
    if not path.is_file():
        status["message"] = Text("File not found.")
        return recording, status
    status["kind"] = Text(extension)
    try:
        info["bytes"] = path.stat().st_size
        if extension == ".acq":
            info["detectedFormat"] = status["format"] = Text("biopac_acq")
            signals, metadata = read_acq(path, info["bytes"], options)
        elif extension == ".mat":
            signals, metadata = read_mat_recording(path, options, info)
            status["format"] = metadata["sourceKind"]
        elif extension in {".csv", ".tsv", ".txt"}:
            info["detectedFormat"] = status["format"] = Text("delimited_text")
            signals, metadata = read_numeric_text(path, options)
        else:
            raise ValueError(f"The Python biosignal reader does not support {extension or 'extensionless'} files.")
    except (OSError, ValueError, csv.Error, InvalidOperation) as error:
        status["format"] = info["detectedFormat"]
        status["message"] = Text(str(error))
        if status["format"] != "unknown":
            status["attempts"].append(dict(format=status["format"], ok=False, message=status["message"]))
        return recording, status
    info["resolvedFormat"] = status["format"]
    status.update(ok=True, kind=Text(extension[1:] if extension in {".acq", ".mat"} else "table"))
    status["attempts"].append(dict(format=status["format"], ok=True, message=Text("")))
    metadata.update(detectedFormat=status["format"], importFallbackUsed=False,
                    importAttempts=status["attempts"], fileInfo=info)
    recording.update(signals=signals, metadata=metadata)
    return recording, status


def read_acq(path, file_bytes, options):
    """Read uncompressed big-endian BIOPAC ACQ revision 133 waveform frames."""
    with path.open("rb") as stream:
        def read_at(offset, count):
            if offset < 0 or offset + count > file_bytes:
                raise ValueError(f"Incomplete BIOPAC ACQ section at byte {offset}.")
            stream.seek(offset)
            chunk = stream.read(count)
            if len(chunk) != count:
                raise ValueError(f"Incomplete BIOPAC ACQ section at byte {offset}.")
            return chunk

        def number(offset, form):
            return struct.unpack(">" + form, read_at(offset, struct.calcsize(">" + form)))[0]

        def block_end(start, minimum, length_offset=0):
            size = number(start + length_offset, "i")
            if not minimum <= size <= file_bytes - start:
                raise ValueError(f"Invalid BIOPAC ACQ header length at byte {start}.")
            return start + size

        def text(offset, width):
            return Text(strip_text(read_at(offset, width).split(b"\0", 1)[0].decode("utf-8")))

        revision = number(2, "I")
        if revision != 133:
            raise ValueError("BIOPAC ACQ requires big-endian revision 133.")
        cursor = block_end(0, 2400, 6)
        channel_count = number(10, "h")
        interval = number(16, "d") / 1000
        if channel_count < 1 or not np.isfinite(interval) or interval <= 0 or not np.isfinite(1 / interval):
            raise ValueError("Invalid BIOPAC ACQ channel count or sample interval.")
        if number(972, "i") != 0:
            raise ValueError("Compressed BIOPAC ACQ recordings are unsupported.")
        padding = number(2398, "h")
        if not 0 <= padding <= (file_bytes - cursor) // 40:
            raise ValueError("Invalid BIOPAC ACQ padding count.")
        for _ in range(padding):
            cursor = block_end(cursor, 40)
        if channel_count > (file_bytes - cursor) // 154:
            raise ValueError("BIOPAC ACQ channel headers exceed the file size.")

        channels = []
        for channel in range(1, channel_count + 1):
            next_header = block_end(cursor, 154)
            label = text(cursor + 6, 40) or Text(f"Channel {channel}")
            channels.append((label, text(cursor + 68, 20), number(cursor + 88, "i"),
                             number(cursor + 92, "d"), number(cursor + 100, "d"), number(cursor + 152, "h")))
            cursor = next_header
        samples = channels[0][2]
        if any(channel[2] < 1 for channel in channels) or not np.isfinite((samples - 1) * interval):
            raise ValueError("BIOPAC ACQ requires a positive channel sample count and finite duration.")
        if any(count != samples or divider != 1 for _, _, count, _, _, divider in channels):
            raise ValueError("BIOPAC ACQ requires equal channel lengths and a sample divider of 1.")

        type_offset = block_end(cursor, 4)
        types = struct.iter_unpack(">hh", read_at(type_offset, 4 * channel_count))
        formats = []
        for (width, code), (_, _, _, scale, offset, _) in zip(types, channels, strict=True):
            if (width, code) == (2, 2):
                if not np.isfinite(scale) or not np.isfinite(offset):
                    raise ValueError("Invalid BIOPAC ACQ integer calibration.")
                formats.append(">i2")
            elif width == 8 and code in (0, 1):
                formats.append(">f8")
            else:
                raise ValueError("Unsupported BIOPAC ACQ channel sample type or width.")
        waveform = type_offset + 4 * channel_count
        dtype = np.dtype([(f"ch{index}", form) for index, form in enumerate(formats)])
        if samples > (file_bytes - waveform) // dtype.itemsize:
            raise ValueError("BIOPAC ACQ waveform is truncated.")
        stream.seek(waveform)
        frames = np.fromfile(stream, dtype=dtype, count=samples)
        if len(frames) != samples:
            raise ValueError("BIOPAC ACQ waveform is truncated.")

    enabled = sampling_enabled(options)
    gap_factor(options)
    timing = sampling_info(enabled, samples)
    timing["nominalIntervalSeconds"] = interval
    time = np.arange(samples, dtype=float)[:, None] * interval
    names = Counter(channel[0] for channel in channels)
    signals = StructVector()
    for index, (name, unit, _, scale, offset, _) in enumerate(channels):
        values = frames[f"ch{index}"].astype(float)
        if formats[index] == ">i2":
            with np.errstate(over="ignore", invalid="ignore"):
                values = values * scale + offset
        display = Text(f"{name} #{index + 1}") if names[name] > 1 else name
        fields = dict(sourceKind=Text("biopac_acq"), sourceColumn=index + 1,
                      sampleIntervalSeconds=interval, startSample=0, samplingNormalization=timing.copy())
        signals.append(dict(type=Text("biosignalSignal"), name=name, displayName=display, sourceName=Text(""),
                            time=time.copy(), values=fill_samples(values)[:, None], fs=1 / interval,
                            unit=unit, metadata=fields))
    return signals, dict(sourceKind=Text("biopac_acq"), revision=revision,
                         samplingNormalization=recording_sampling(timing, channel_count, True))


def read_mat_recording(path, options, info):
    from scipy.io import loadmat, whosmat
    from scipy.io.matlab import MatReadError
    from zlib import error as CompressionError

    numeric_types = {"double", "single", "logical", "int8", "uint8", "int16", "uint16",
                     "int32", "uint32", "int64", "uint64"}
    required = {"data", "isi", "isi_units", "labels", "units"}
    info["detectedFormat"] = Text("unknown_mat")
    try:
        with path.open("rb") as stream:
            try:
                entries = whosmat(stream)
            except TypeError as error:
                raise ValueError("Unable to inspect MAT variables. MATLAB objects need an object-capable reader.") from error
            names = {name for name, _, _ in entries}
            if any(kind in {"opaque", "object", "unknown"} for _, _, kind in entries):
                raise ValueError("MAT recordings containing MATLAB objects need an object-capable reader.")
            candidates = [name for name, shape, kind in entries
                          if kind in numeric_types and len(shape) == 2 and np.prod(shape) > 1]
            biopac = required <= names
            if biopac:
                info["detectedFormat"] = Text("biopac_mat")
                selected = required | ({"start_sample"} & names)
            elif len(candidates) == 1:
                selected = candidates
            else:
                raise ValueError("Numeric MAT fallback requires exactly one nonscalar numeric array.")
            stream.seek(0)
            contents = loadmat(stream, variable_names=tuple(selected), chars_as_strings=False)
            if not set(selected) <= contents.keys():
                raise ValueError("MAT recording is missing a selected variable.")
    except NotImplementedError as error:
        raise ValueError("MAT v7.3 (HDF5) requires a separate reader.") from error
    except (MatReadError, CompressionError) as error:
        raise ValueError("Unable to read the selected biosignal MAT file.") from error

    variable = Text("data" if biopac else candidates[0])
    values = contents[variable]
    if values.ndim != 2 or not values.size or values.dtype.kind not in "biuf":
        raise ValueError("MAT waveform data must be a nonempty real numeric matrix.")
    if not biopac and 1 in values.shape:
        values = values.reshape(-1, 1, order="F")
    count = values.shape[1]
    kind = Text("biopac_mat" if biopac else "numeric_mat")
    common = dict(sourceKind=kind, sourceVariable=variable)
    if biopac:
        labels, units = mat_text_rows(contents["labels"]), mat_text_rows(contents["units"])
        if len(labels) != count or len(units) != count:
            raise ValueError("BIOPAC labels and units must contain one row per data channel.")
        isi = contents["isi"]
        if isi.size != 1 or isi.dtype.kind not in "iuf" or not np.isfinite(isi.item()) or isi.item() <= 0:
            raise ValueError("BIOPAC isi must be a finite positive scalar.")
        unit = mat_text_rows(contents["isi_units"])
        if len(unit) != 1:
            raise ValueError("BIOPAC isi_units must contain one time unit.")
        token = re.sub("[^a-z]", "", unit[0].lower())
        scales = {"s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1}
        for full, short, alternative, singular, factor in UNITS:
            scales.update(dict.fromkeys((full, short, alternative, alternative + "s", singular), factor))
        if token not in scales:
            raise ValueError(f"Unsupported BIOPAC sample-interval unit: {unit[0]}.")
        interval = float(isi.item()) * scales[token]
        if interval <= 0 or not np.isfinite((len(values) - 1) * interval):
            raise ValueError("BIOPAC sample interval cannot produce a finite recording clock.")
        start = contents.get("start_sample", np.array(0))
        common.update(sampleIntervalSeconds=interval, startSample=start.item() if start.size == 1
                      and start.dtype.kind in "iuf" and np.isfinite(start.item()) else 0)
        labels = [label or f"Channel {index}" for index, label in enumerate(labels, 1)]
        source = Text("")
    else:
        rate = options.get("fallbackFs")
        interval = 1 / rate if isinstance(rate, Real) and np.isfinite(rate) and rate > 0 else 1
        common["timeSource"] = Text("synthetic_sample_index")
        labels = [variable] if count == 1 else [f"Column {index}" for index in range(1, count + 1)]
        units = [""] * count
        source = variable if count > 1 else Text("")

    raw_clock = np.arange(len(values), dtype=float) * interval
    data = np.column_stack([fill_samples(values[:, index].astype(float)) for index in range(count)])
    time, data, fs, timing = normalize_samples(raw_clock, data, options)
    repeated = Counter(labels)
    signals = StructVector()
    for index, (name, unit) in enumerate(zip(labels, units, strict=True)):
        base = f"{source} / {name}" if source else name
        display = f"{base} #{index + 1}" if repeated[name] > 1 else base
        signals.append(dict(type=Text("biosignalSignal"), name=Text(name), displayName=Text(display),
                            sourceName=source, unit=Text(unit), time=time[:, None].copy(),
                            values=data[:, index:index + 1].copy(), fs=fs,
                            metadata={**common, "sourceColumn": index + 1, "samplingNormalization": timing.copy()}))
    return signals, dict(sourceKind=kind, samplingNormalization=recording_sampling(timing, count, is_uniform(np.diff(time))))


def mat_text_rows(data):
    if data.dtype.kind == "U" and data.ndim == 2:
        return [strip_text("".join(row)) for row in data]
    if data.dtype.kind == "O":
        labels = []
        for item in data.ravel(order="F"):
            if not isinstance(item, np.ndarray) or item.dtype.kind != "U" or item.ndim != 2 or item.shape[0] > 1:
                raise ValueError("BIOPAC labels and units must be text rows.")
            labels.append(strip_text("".join(item.flat)))
        return labels
    raise ValueError("BIOPAC labels and units must be text rows.")


def read_numeric_text(path, options):
    opts = {key: value for key, value in options.items() if not isinstance(value, np.ndarray) or value.size}
    header = opts.get("headerLine", 1)
    if (not isinstance(header, Real) or not np.isfinite(header) or header < 1 or int(header) != header
            or not isinstance(opts.get("hasHeader", True), (bool, np.bool_)) or not opts.get("hasHeader", True)):
        raise ValueError("The Python biosignal reader requires a positive header line and a named numeric table.")
    header = int(header)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if any(next(stream, "").strip() for _ in range(header - 1)):
            raise ValueError("Recording preambles are not supported by the Python numeric text reader.")
        header_text = next(stream, "")
        delimiter = "\t" if path.suffix.lower() == ".tsv" or "\t" in header_text else ","
        names = next(csv.reader([header_text], delimiter=delimiter, strict=True), [])
        if not names or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_ ,()./\-]*", name.strip()) for name in names):
            raise ValueError("Expected a named numeric table with an ASCII column header.")
        names = make_unique_strings(Cell(make_valid_name(name) for name in names), Cell(), name_length_max)
        rows = [row for row in csv.reader(stream, delimiter=delimiter, strict=True) if any(token.strip() for token in row)]
    if not rows:
        raise ValueError("The input table is empty.")
    if any(len(row) != len(names) for row in rows):
        raise ValueError("The Python biosignal reader requires equally sized delimited rows.")
    values = np.asarray([[str2double(token) for token in row] for row in rows])
    numeric = np.isfinite(values).sum(axis=0) >= max(2, (len(rows) + 1) // 2)
    time_column, source = time_column_for(names, values, numeric, opts)
    time, unit, repair = read_time(rows, values, names, time_column, opts)
    choice = opts.get("signalColumns")
    selected = (set(range(len(names))) if choice is None else
                {column_index(names, item) for item in np.asarray(choice, dtype=object).ravel()})
    columns = [index for index in range(len(names)) if index in selected and index != time_column and numeric[index]]
    if not columns:
        raise ValueError("No numeric signal columns were found in table file.")
    samples = np.stack([fill_samples(values[:, index]) for index in columns], axis=1)
    time, samples, fs, sampling = normalize_samples(time, samples, opts)
    timing = dict(sourceKind=Text("table"), timeColumn=Text(names[time_column] if time_column is not None else ""),
                  timeUnit=Text(unit), timeSource=Text(source), timeRepair=repair)
    channels = StructVector(dict(type=Text("biosignalSignal"), sourceName=Text("table"), name=Text(names[index]),
                                 displayName=Text(names[index]), time=time[:, None].copy(), values=samples[:, col:col+1].copy(),
                                 fs=fs, unit=Text(""), metadata={**timing, "samplingNormalization": sampling.copy()})
                            for col, index in enumerate(columns))
    total = recording_sampling(sampling, len(channels), is_uniform(np.diff(time)))
    return channels, {**timing, "importHeaderLine": header, "importHasHeader": True, "samplingNormalization": total}


def recording_sampling(sampling, channel_count, uniform):
    total = dict(enabled=sampling["enabled"], uniform=uniform, channelCount=channel_count,
                 resampledChannelCount=channel_count * sampling["resampled"])
    for key in ("compressedGapCount", "removedNonfiniteTimeCount", "removedDuplicateTimeCount"):
        total[key] = channel_count * sampling[key]
    return total


def column_index(names, value):
    if isinstance(value, Real) and not isinstance(value, bool) and 1 <= value <= len(names) and int(value) == value:
        return int(value) - 1
    if isinstance(value, str):
        if value in names:
            return names.index(value)
        folded = [name.casefold() for name in names]
        if value.casefold() in folded:
            return folded.index(value.casefold())
    raise ValueError("Requested recording column was not found.")


def time_column_for(names, values, numeric, options):
    if "timeColumn" in options:
        return column_index(names, options["timeColumn"]), "explicit"
    for index, (name, valid) in enumerate(zip(names, numeric, strict=True)):
        token = name.lower().replace("_", "")
        if valid and (any(term in token for term in ("time", "seconds", "millisecond", "microsecond", "nanosecond"))
                      or token in {"t", "sec", "secs", "ms", "msec", "us", "usec", "ns"}):
            return index, "name_inference"
    if len(names) > 1 and names[0].casefold() == "i0":
        return 0, "i0_first_column"
    if (len(names) > 1 and len(values) > 1 and names[0].lower().startswith("var") and numeric[0]
            and np.isfinite(values[:, 0]).all() and np.all(np.diff(values[:, 0]) > 0)):
        return 0, "implicit_first_column"
    if options.get("useFirstNumericColumnAsTime", False):
        for index, valid in enumerate(numeric):
            if valid and np.isfinite(values[:, index]).all():
                return index, "explicit_first_numeric_column"
    return None, "synthetic_sample_index"


def read_time(rows, values, names, time_column, options):
    repair = dict(originalNonmonotonicCount=0, repairedBackwardCount=0, largeGapCount=0, nominalDt=nan)
    fallback = options.get("fallbackFs")
    fallback_valid = isinstance(fallback, Real) and np.isfinite(fallback) and fallback > 0
    if time_column is None:
        if fallback_valid:
            return np.arange(len(values), dtype=float) / fallback, "sample_index_at_fallback_fs", repair
        return np.arange(len(values), dtype=float), "sample_index", repair
    raw = values[:, time_column].copy()
    finite = np.flatnonzero(np.isfinite(raw))
    if len(finite) < 2:
        raise ValueError("Time column must contain at least two finite values.")
    if len(finite) == len(raw):
        ticks = [Decimal(row[time_column].strip()) for row in rows]
        raw = np.array([float(value - ticks[0]) for value in ticks])
    else:
        raw -= raw[finite[0]]
    name = names[time_column].lower().replace("_", "")
    explicit = str(options.get("timeUnit", "")).lower()
    unit, scale = "seconds", 1.0
    for label, short, alternative, long, factor in UNITS:
        if (explicit in {label, short, alternative, long} or not explicit
                and (name.endswith(short) or long in name or name == "i0" and short == "ms")):
            unit, scale = label, factor
            break
    time = raw * scale
    if str(options.get("timeRepair", "auto")).lower() in {"off", "none"}:
        return time, unit, repair
    fallback_dt = 1 / fallback if fallback_valid else 1.0
    nominal = nominal_dt(time, fallback_dt)
    dt = np.diff(time[finite])
    original = np.diff(time)
    repair.update(originalNonmonotonicCount=int(np.count_nonzero(original <= 0)),
                  repairedBackwardCount=int(np.count_nonzero(dt <= 0)),
                  largeGapCount=int(np.count_nonzero(original > gap_factor(options) * nominal)), nominalDt=nominal)
    time[finite] = np.r_[0, np.cumsum(np.where(dt > 0, dt, nominal))]
    return time, unit, repair


def fill_samples(values):
    ids = np.arange(len(values))
    finite = np.isfinite(values)
    if finite.all():
        return values
    x, y = ids[finite], values[finite]
    if len(x) < 2:
        return np.full(len(values), y[0] if len(x) else 0.0)
    result = np.interp(ids, x, y)
    left, right = ids < x[0], ids > x[-1]
    for edge, endpoint, neighbor in ((left, 0, 1), (right, -1, -2)):
        result[edge] = y[endpoint] + (ids[edge] - x[endpoint]) * (y[neighbor] - y[endpoint]) / (x[neighbor] - x[endpoint])
    return result


def nominal_dt(time, fallback=nan):
    steps = np.diff(time)
    good = steps[np.isfinite(steps) & (steps > 0)]
    return float(np.median(good)) if good.size else fallback


def gap_factor(options):
    factor = options.get("gapFactor", 20)
    if not isinstance(factor, Real) or not np.isfinite(factor) or factor <= 0:
        raise ValueError("gapFactor must be a finite positive scalar.")
    return factor


def is_uniform(steps):
    if len(steps) < 2:
        return True
    dt = np.median(steps)
    return bool(dt > 0 and np.all(np.abs(steps - dt) <= max(1e-12, dt * 1e-6)))


def sampling_enabled(options):
    enabled = options.get("resampleUniform", True)
    if not isinstance(enabled, (bool, np.bool_)):
        raise ValueError("resampleUniform must be a logical scalar.")
    return bool(enabled)


def sampling_info(enabled, count):
    return dict(enabled=enabled, applied=False, resampled=False, method=Text("none"),
                nominalIntervalSeconds=nan, inputSampleCount=count, outputSampleCount=count, compressedGapCount=0,
                removedNonfiniteTimeCount=0, removedDuplicateTimeCount=0, reordered=False, maxTimingDeviationSeconds=nan)


def normalize_samples(time, samples, options):
    enabled = sampling_enabled(options)
    factor = gap_factor(options)
    dt = nominal_dt(time)
    fallback = options.get("fallbackFs")
    fs = 1 / dt if np.isfinite(dt) else fallback if isinstance(fallback, Real) and fallback > 0 else nan
    count = len(time)
    info = sampling_info(enabled, count)
    if not enabled:
        return time, samples, fs, info
    finite = np.flatnonzero(np.isfinite(time))
    order = np.argsort(time[finite], kind="stable")
    sorted_rows = finite[order]
    _, first = np.unique(time[sorted_rows], return_index=True)
    chosen = sorted_rows[first]
    time, samples = time[chosen], samples[chosen]
    info.update(applied=bool(len(time)), outputSampleCount=len(time), removedNonfiniteTimeCount=count - len(finite),
                removedDuplicateTimeCount=len(finite) - len(time), reordered=not np.array_equal(order, np.arange(len(order))))
    cleaned = len(time) != count or info["reordered"]
    info["resampled"] = cleaned
    if len(time) < 2:
        return np.zeros_like(time), samples, fs, info
    dt = nominal_dt(time)
    steps = np.diff(time)
    deviation = np.abs(steps - dt)
    gaps = np.flatnonzero(steps > factor * dt) + 1
    if gaps.size or np.any(deviation > max(1e-12, dt * 1e-6)):
        chunks = []
        for group in np.split(np.arange(len(time)), gaps):
            segment = time[group] - time[group[0]]
            if len(group) == 1:
                chunks.append(samples[group])
                continue
            count = int(np.floor(segment[-1] / dt + 1e-9)) + 1
            target = np.arange(count) * dt if count >= 2 else [0, segment[-1]]
            chunks.append(np.stack([np.interp(target, segment, channel, left=nan, right=nan)
                                    for channel in samples[group].T], axis=1))
        samples = np.concatenate(chunks, axis=0)
        info["resampled"] = True
    info.update(method=Text("linear_segmented"), nominalIntervalSeconds=dt, outputSampleCount=len(samples),
                compressedGapCount=len(gaps), maxTimingDeviationSeconds=float(deviation.max()))
    return np.arange(len(samples)) * dt, samples, 1 / dt, info
