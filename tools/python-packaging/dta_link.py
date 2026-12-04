"""Explicit public-DTA link adapter for the supported Gamry DTA items."""
from math import nan
from pathlib import Path
import re

import numpy as np

from dta_tables import _number, cvct_sections, detect_type, detection_lines, select_section, table_sections

from chrono import Chrono, detect, phase, gap, timed_window
from matlab_subset import clone, vector
from matlab_values import Cell, NumericalError, StructVector, Text, Unsupported


def get_column(curve, name, *, matlab_shape=False):
    if not isinstance(name, str):
        raise Unsupported("DTA column names must be scalar text")
    requested = name.casefold()
    if "columns" in curve:
        column = next((data for label, data in curve["columns"].items()
                       if label.casefold() == requested), None)
        if column is not None:
            column = vector(column)
    else:
        try:
            index = next((i for i, label in enumerate(curve["headers"])
                          if label.casefold() == requested), None)
            column = curve["data"][:, index] if index is not None else None
        except KeyError as error:
            raise NumericalError(f"Unrecognized field name {error}.",
                                 identifier="MATLAB:nonExistentField") from error
        except IndexError as error:
            raise NumericalError("DTA column index exceeds the data dimensions.",
                                 identifier="MATLAB:badsubscript") from error
    if column is None:
        return np.empty((0, 0) if matlab_shape else 0)
    return column.reshape(-1, 1).copy() if matlab_shape else column


def get_main_curve(tables):
    if isinstance(tables, dict):
        tables = (tables,)
    elif isinstance(tables, np.ndarray) and not tables.size:
        tables = ()
    try:
        for table in tables:
            if table["name"].strip().casefold() in ("curve", "curve1"):
                return table, True, f"Using table: {table['name']}"
        for table in tables:
            headers = table["columns"] if "columns" in table else table["headers"]
            if {"t", "vf", "im"} <= {label.casefold() for label in headers}:
                return table, True, f"Using table: {table['name']}"
    except KeyError as error:
        raise NumericalError(f"Unrecognized field name {error}.",
                             identifier="MATLAB:nonExistentField") from error
    return {}, False, "Main transient table not found."


def detect_pulses(time, current, metadata=None, mode=None):
    arrays = [np.asarray(value) for value in (time, current)]
    if any(array.dtype.kind not in "bifu" or array.ndim > 2
           or (array.ndim == 2 and array.size and 1 not in array.shape) for array in arrays):
        raise Unsupported("Pulse detection requires real numeric time and current vectors")
    time, current = (array.ravel(order="F") for array in arrays)
    if len(time) != len(current):
        raise NumericalError("Time and current vectors must have identical lengths.")
    metadata = {} if metadata is None else metadata
    if not isinstance(metadata, dict):
        raise Unsupported("Pulse metadata must be a scalar struct")
    step_records = metadata.get("steps", {})
    if isinstance(step_records, dict) and "idx" in step_records:
        step_records = (step_records,)
    if isinstance(step_records, (StructVector, tuple)):
        steps = {i: {key: row[key] for key in "IVT"} for i, row in enumerate(step_records, 1)}
    else:
        steps = {int(key.removeprefix("s")): value for key, value in step_records.items()}
    if isinstance(mode, dict):
        mode = mode.get("mode", "metadata_first")
    if mode is None or (isinstance(mode, np.ndarray) and not mode.size):
        mode = "metadata_first"
    if not isinstance(mode, str):
        raise Unsupported("Pulse mode must be scalar text or an options struct")
    mode = {"metadata_first": "Metadata first, then auto", "metadata_only": "Metadata only",
            "current_only": "Auto from Im only"}.get(mode, mode)
    trace = Chrono("", (), time, (), current, steps, metadata.get("area_cm2", nan))
    try:
        pulse, method, message = detect(trace, mode)
    except ValueError as error:
        pulse = {"pre": timed_window(nan, nan), "cath": phase(nan, nan, nan),
                 "gap": gap(nan, nan), "anod": phase(nan, nan, nan),
                 "post": timed_window(nan, nan)}
        method, message = "-", str(error)
    return {**pulse, "ok": method != "-", "method": method, "message": message}, message


def input_item(trace):
    return {"curve": {"name": "Curve", "columns": {
        "Pt": trace.sample, "T": trace.time, "Vf": trace.voltage, "Im": trace.current}},
            "meta": {"area_cm2": trace.area,
                     "steps": {f"s{index}": values for index, values in trace.steps.items()}}}


def _chrono_item(filepath, opts):
    lines = detection_lines(filepath)
    sections = table_sections(lines, 3)
    if not sections:
        raise ValueError("No numeric TABLE section was parsed from this DTA file.")
    tables = StructVector()
    logs = Cell([f"Parsing DTA: {filepath}"])
    metadata = {"filepath": filepath, "area_cm2": nan, "sampleTime_s": nan}
    steps = {}
    for row in lines:
        if len(row) < 3:
            continue
        key, value = row[0].strip(), _number(row[2])
        if not np.isfinite(value):
            continue
        field = {"AREA": "area_cm2", "SAMPLETIME": "sampleTime_s"}.get(key.upper())
        if field:
            metadata[field] = value
        if step := re.fullmatch(r"([IVT])STEP([0-9]+)", key):
            kind, index = step.groups()
            steps.setdefault(int(index), {})[kind] = value
    has_current = any("I" in step for step in steps.values())
    has_voltage = any("V" in step for step in steps.values())
    control = "current" if has_current else "voltage" if has_voltage else "unknown"
    metadata.update(controlMode=Text(control), steps=StructVector(
        {"idx": index, **{key: steps[index].get(key, nan) for key in "IVT"}} for index in sorted(steps)))
    if has_current or has_voltage:
        logs.append(f"Found {len(steps)} {'ISTEP' if has_current else 'VSTEP'}/TSTEP step(s).")
    elif steps:
        logs.append(f"Found {len(steps)} step(s) with timing only.")
    else:
        logs.append("No ISTEP/TSTEP or VSTEP/TSTEP sequence found.")
    for name, headers, units, rows in sections:
        data = np.asarray(rows)
        tables.append(dict(name=name, headers=Cell(headers), units=Cell(units or [""] * len(headers)),
                           data=data, numericMask=np.any(~np.isnan(data), axis=0)))
        logs.append(f"Table {name} parsed: {len(rows)} rows x {len(headers)} cols.")
    logs = Cell(logs)
    curve, ok, message = get_main_curve(tables)
    if not ok:
        raise ValueError(message)
    time, voltage, current, point = (get_column(curve, key) for key in ("T", "Vf", "Im", "Pt"))
    if not (time.size == voltage.size == current.size):
        raise ValueError("Arrays have incompatible sizes for this operation.")
    if not point.size:
        point = np.arange(time.size)
    valid = np.flatnonzero(np.isfinite(time) & np.isfinite(voltage) & np.isfinite(current))
    if valid.size < 2:
        raise ValueError("Not enough valid T/Vf/Im data points.")
    _, first = np.unique(time[valid], return_index=True)
    keep = valid[np.sort(first)]
    time, voltage, current, point = (values[keep] for values in (time, voltage, current, point))
    mode = opts.get("pulseOptions", opts.get("pulseMode", "Metadata first, then auto"))
    pulse, pulse_message = detect_pulses(time, current, metadata, mode)
    return dict(type=Text("chrono"), filepath=filepath, name=Path(filepath).name, meta=metadata,
                tables=tables, logmsg=logs, controlMode=Text(control), curve=curve, t_s=time,
                Vf_V=voltage, Im_A=current, pt=point, n=len(time), message=message, alignTime_s=nan,
                tAligned_s=np.array([]), analysis={}, pulse=pulse, pulseMessage=pulse_message)


def _eis_item(filepath):
    lines = detection_lines(filepath)
    logs = Cell([f"Parsing DTA: {filepath}"])
    sections = table_sections(lines, 2, table_log=logs)
    if not sections:
        raise ValueError("No numeric TABLE section was parsed from this DTA file.")
    selected = select_section(sections, {"zcurve"}, ("freq", "zreal", "zimag"))
    if selected is None:
        raise ValueError("ZCURVE table not found.")
    tables = StructVector()
    curve = None
    for section in sections:
        name, headers, units, rows = section
        data = np.asarray(rows, dtype=float)
        table = dict(name=name, headers=Cell(headers), units=Cell(units), data=data,
                     numericMask=np.any(~np.isnan(data), axis=0))
        tables.append(table)
        if section is selected:
            curve = table

    metadata = dict(filepath=filepath, tag="", title="", area_cm2=nan)
    for row in lines:
        if len(row) < 3:
            continue
        key, value = row[0].strip().lower(), row[2]
        if key in ("tag", "title"):
            metadata[key] = value
        elif key == "area" and np.isfinite(area := _number(value)):
            metadata["area_cm2"] = area

    mapping = dict(point="Pt", time_s="Time", freq_Hz="Freq", Zreal_ohm="Zreal",
                   Zimag_ohm="Zimag", Zmod_ohm="Zmod", Zphz_deg="Zphz", Idc_A="Idc", Vdc_V="Vdc")
    values = {}
    for field, column in mapping.items():
        data = get_column(curve, column, matlab_shape=True)
        values[field] = data if data.size else np.full((len(curve["data"]), 1), nan)
    values["negZimag_ohm"] = -values["Zimag_ohm"]
    valid = np.logical_or.reduce([np.isfinite(values[field][:, 0])
                                  for field in ("freq_Hz", "Zreal_ohm", "Zimag_ohm", "Zmod_ohm", "Zphz_deg")])
    count = int(np.count_nonzero(valid))
    if count < 2:
        raise ValueError("Not enough valid ZCURVE points.")
    values = {field: data[valid, :] for field, data in values.items()}
    if not np.any(np.isfinite(values["point"])):
        values["point"] = np.arange(count, dtype=float)[:, None]
    frequency = values["freq_Hz"]
    finite_frequency = frequency[np.isfinite(frequency)]
    changes = np.diff(finite_frequency)
    descending = bool(changes.size and np.count_nonzero(changes < 0) >= np.count_nonzero(changes > 0))
    return dict(type=Text("eis"), filepath=filepath, name=Path(filepath).name, meta=metadata,
                tables=tables, logmsg=Cell(logs), curve=clone(curve), zcurve=clone(curve), **values,
                n=count, freqDesc=descending, message=f"Using table: {curve['name']}", analysis={})


def _cvct_item(filepath):
    rate, sections, logs = cvct_sections(filepath)
    if not sections:
        raise ValueError("No CV/CT curve section was parsed from this DTA file.")
    curves = StructVector()
    for name, headers, units, rows in sections:
        data = np.asarray(rows, dtype=float)
        curves.append(dict(name=name, headers=Cell(headers), units=Cell(units), data=data,
                           numericMask=np.any(~np.isnan(data), axis=0)))
    return dict(type=Text("cvct"), filepath=filepath, name=Path(filepath).name, scanRate=rate,
                scanRate_V_per_s=rate, curves=curves, logmsg=Cell(logs, shape=(len(logs), 1)), analysis={})


def load_file(filepath, expected_kind="auto", opts=None):
    if not isinstance(expected_kind, str):
        raise NumericalError("labkit:dta:InvalidKind: Expected kind must be a character vector or scalar string.")
    expected = expected_kind.strip().lower() or "auto"
    if expected not in ("auto", "chrono", "eis", "cvct"):
        raise NumericalError("labkit:dta:InvalidKind: Expected kind must be one of: auto, chrono, eis, cvct.")
    detected, status = detect_type(filepath)
    status["expectedKind"] = Text(expected)
    if status["code"] == "missing_file" or (expected == "auto" and not status["ok"]):
        return StructVector(), status
    if expected != "auto" and status["ok"] and detected != expected:
        status.update(ok=False, code="kind_mismatch", message=f"Expected {expected} DTA, detected {detected}.")
        return StructVector(), status
    kind = detected if expected == "auto" else expected
    if opts is not None and not isinstance(opts, dict):
        raise Unsupported("DTA loadFile expects a scalar options struct")
    try:
        if kind == "chrono":
            item = _chrono_item(filepath, opts or {})
        else:
            item = (_eis_item if kind == "eis" else _cvct_item)(filepath)
    except (ValueError, OSError) as error:
        status.update(ok=False, kind=Text(kind), code="parse_failure", message=str(error))
        return StructVector(), status
    status.update(ok=True, kind=Text(kind), code="ok", message="")
    return item, status
