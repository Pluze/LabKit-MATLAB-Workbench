"""Shared tab-delimited Gamry DTA table framing for the experimental target."""
from math import isfinite, isnan
from pathlib import Path

import numpy as np

from matlab_values import Cell, NumericalError, Unsupported


def get_curve_xy(curve, x_selection, y_selection):
    if not isinstance(curve, dict) or not all(isinstance(value, str) for value in (x_selection, y_selection)):
        raise Unsupported("getCurveXY requires a curve structure and two scalar text selectors")
    empty = np.empty((0, 0))
    headers, data = curve.get("headers"), curve.get("data")
    if headers is None or data is None or not np.size(headers) or not np.size(data):
        return empty, empty.copy(), "", ""
    if not isinstance(headers, Cell) or not isinstance(data, np.ndarray) or data.ndim != 2:
        raise Unsupported("getCurveXY requires a cell header vector and numeric matrix")
    if data.dtype.kind not in "iuf":
        raise Unsupported("getCurveXY requires real numeric curve data")
    try:
        x_index, y_index = headers.index(x_selection), headers.index(y_selection)
    except ValueError:
        return empty, empty.copy(), "", ""
    if max(x_index, y_index) >= data.shape[1]:
        raise NumericalError("Curve header index exceeds the available data columns")
    x, y = data[:, x_index], data[:, y_index]
    paired = ~(np.isnan(x) | np.isnan(y))
    return x[paired, None], y[paired, None], str(headers[x_index]), str(headers[y_index])


def tokenize(path):
    tokens = [line.strip().split("\t")
              for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not tokens or tokens[0] != ["EXPLAIN"]:
        raise ValueError("Expected Gamry DTA EXPLAIN header")
    return tokens


def positions(tokens):
    return [i for i, row in enumerate(tokens) if len(row) > 1 and row[1] == "TABLE"]


def read_table(tokens, start, stop):
    if stop <= start + 3:
        raise ValueError("Missing DTA table headers, units, or rows")
    headers, units = tokens[start + 1:start + 3]
    width = len(headers)
    if len(set(headers)) != width or len(units) != width:
        raise ValueError("Duplicate headers or mismatched DTA units")
    rows = tokens[start + 3:stop]
    if any(len(row) != width for row in rows):
        raise ValueError("Invalid DTA table row width")
    return {"name": tokens[start][0], "headers": headers, "units": units,
            "data": [tuple(map(float, row)) for row in rows]}


def _source_lines(path):
    return Path(path).read_text(encoding="utf-8-sig").replace("\r", "").split("\n")


def _line_tokens(line):
    return list(filter(None, line.split("\t")))


def detection_lines(path):
    return [row for line in _source_lines(path) if (row := _line_tokens(line))]


def table_sections(lines, width, *, table_log=None):
    return list(_numeric_sections(
        lines, lambda row: len(row) >= width and row[1].lower() == "table", table_log=table_log))


def _number(token):
    try:
        return float(token)
    except ValueError:
        return float("nan")


def _numeric_sections(lines, marker, *, cvct=False, log=None, line_numbers=None, table_log=None):
    starts = [index for index, row in enumerate(lines) if marker(row)]
    if log is not None:
        log.append(f"Detected {len(starts)} CURVE section(s)." if starts else "No CURVE line found.")
    for start, stop in zip(starts, starts[1:] + [len(lines)]):
        name = lines[start][0]
        body = lines[start + 1:stop]
        if log is not None:
            log.append(f"Parsing {name} at line {line_numbers[start]}")
            if body:
                log.append(f"  Header: {', '.join(body[0])}")
        if len(body) < (3 if cvct else 2):
            if log is not None:
                reason = ("no header" if not body else "no unit/data line" if len(body) == 1 else "no data lines")
                log.append(f"  {name} skipped: {reason}.")
            continue
        headers = body[0]
        include_units = all(isnan(_number(token)) for token in body[1])
        if log is not None:
            position = line_numbers[start + 2]
            log.append(f"  Unit line detected at {position}." if include_units else
                       f"  No separate unit line detected; data starts at line {position}.")
        rows = []
        for row in body[1 + include_units:]:
            values = [_number(token) for token in row[:len(headers)]]
            if any(not isnan(value) for value in values):
                rows.append(values + [float("nan")] * (len(headers) - len(values)))
        if log is not None:
            suffix = f"{len(rows)} rows x {len(headers)} cols." if rows else "0 rows."
            log.append(f"  {name} parsed {suffix}")
        if table_log is not None:
            table_log.append(f"Table {name} parsed: {len(rows)} rows x {len(headers)} cols." if rows
                             else f"Table {name} found but no numeric rows.")
        if rows:
            yield name, headers, (body[1] if include_units else [""] * len(headers)), rows


def _scan_rate(lines):
    return next(((index, value / 1000) for index, row in enumerate(lines)
                 if len(row) >= 3 and row[0].lower() == "scanrate"
                 and not isnan(value := _number(row[2]))), (None, float("nan")))


def _is_curve(row):
    return bool(row and row[0].lower().startswith("curve"))


def cvct_sections(path):
    raw = _source_lines(path)
    indexed = [(index, row) for index, line in enumerate(raw, 1) if (row := _line_tokens(line))]
    line_numbers, lines = zip(*indexed) if indexed else ((), ())
    log = [f"Total lines in file: {len(raw)}"]
    rate_index, rate = _scan_rate(lines)
    if rate_index is not None:
        log.append(f"Found SCANRATE at line {line_numbers[rate_index]}: {rate:.6f} V/s")
    sections = list(_numeric_sections(lines, _is_curve, cvct=True, log=log, line_numbers=line_numbers))
    return rate, sections, log


def select_section(tables, preferred, columns):
    return next((table for table in tables if table[0].strip().lower() in preferred),
                next((table for table in tables if set(columns) <= {header.lower() for header in table[1]}), None))


def detect_type(filepath):
    """Value-level adaptation of the public labkit.dta.detectType facade."""
    if not isinstance(filepath, str):
        raise NumericalError("labkit:dta:InvalidFilepath: Filepath must be a character vector or scalar string.")
    status = dict(ok=False, code="unsupported_content", message="", kind="unknown", filepath=filepath)
    path = Path(filepath)
    if not path.is_file():
        status.update(code="missing_file", message=f"File not found: {filepath}")
        return "unknown", status

    def detected(kind):
        return kind, {**status, "kind": kind, "ok": True, "code": "ok"}

    try:
        lines = detection_lines(path)
    except (UnicodeError, OSError) as error:
        status["message"] = f"Could not read DTA file: {error}"
        return "unknown", status

    eis = table_sections(lines, 2)
    if select_section(eis, {"zcurve"}, ("freq", "zreal", "zimag")):
        return detected("eis")
    _, scan_rate = _scan_rate(lines)
    if isfinite(scan_rate) and next(_numeric_sections(lines, _is_curve, cvct=True), None):
        return detected("cvct")
    chrono = table_sections(lines, 3)
    required = ("t", "vf", "im")
    curve = select_section(chrono, {"curve", "curve1"}, required)
    headers = [header.lower() for header in curve[1]] if curve else []
    if set(required) <= set(headers):
        columns = [headers.index(name) for name in required]
        if sum(all(isfinite(row[index]) for index in columns) for row in curve[3]) >= 2:
            return detected("chrono")
    missing_table = "No numeric TABLE section was parsed from this DTA file."
    messages = ["ZCURVE table not found." if eis else missing_table,
                "No CV/CT scan rate found." if not isfinite(scan_rate) else "No CURVE line found.",
                ("Not enough valid T/Vf/Im points." if curve else "Main transient table not found.")
                if chrono else missing_table]
    status["message"] = "Could not detect supported DTA type: " + " | ".join(messages)
    return "unknown", status
