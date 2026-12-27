"""MATLAB file identifiers, byte I/O, and formatted text output."""
from math import isfinite
from numbers import Real
import re
import sys

import numpy as np

from matlab_values import NumericalError, Unsupported, strlength


class FileId(int):
    def __new__(cls, stream):
        result = super().__new__(cls, stream.fileno())
        result.stream = stream
        return result

    def __deepcopy__(self, memo):
        return self


def open_file(path, mode, machine="n", encoding="UTF-8"):
    if (not isinstance(path, str) or mode not in ("r", "w", "wt") or machine != "n"
            or not isinstance(encoding, str) or encoding.casefold() != "utf-8"):
        raise Unsupported("fopen links native byte reads and UTF-8 text writes")
    try:
        stream = open(path, "rb") if mode == "r" else open(path, "w", encoding="utf-8", newline="")
        return FileId(stream)
    except OSError:
        return -1


def close_file(identifier):
    if not isinstance(identifier, FileId):
        raise NumericalError("Invalid file identifier")
    try:
        identifier.stream.close()
    except OSError:
        return -1
    return 0


def file_stream(identifier, access):
    if (not isinstance(identifier, FileId) or identifier.stream.closed
            or not getattr(identifier.stream, access)()):
        raise NumericalError("Invalid file identifier for this operation")
    return identifier.stream


def read_file(identifier, count, precision):
    stream = file_stream(identifier, "readable")
    if (precision not in ("uint8", "*uint8") or not isinstance(count, Real)
            or count < 0 or (count != np.inf and (not isfinite(count) or count != int(count)))):
        raise Unsupported("fread requires a scalar count and uint8 byte precision")
    data = stream.read() if count == np.inf else stream.read(int(count))
    dtype = np.uint8 if precision == "*uint8" else np.float64
    return np.frombuffer(data, dtype=np.uint8).astype(dtype).reshape(-1, 1)


def write_file(identifier, value, precision):
    stream = file_stream(identifier, "writable")
    if precision == "uint8":
        data = np.asarray(value)
        if data.dtype != np.dtype("uint8"):
            raise Unsupported("fwrite uint8 precision requires uint8 data")
        stream.flush()
        return stream.buffer.write(data.tobytes(order="F"))
    if type(value) is not str or precision != "char":
        raise Unsupported("fwrite requires uint8 data or a char row with char precision")
    stream.write(value)
    return strlength(value)


def write_formatted(identifier, *arguments):
    # A leading format string uses standard output. Only file handles
    # carry an encoding; MATLAB counts displayed UTF-16 units separately.
    if isinstance(identifier, str):
        identifier, arguments = 1, (identifier, *arguments)
    console = not isinstance(identifier, FileId) and isinstance(identifier, Real) and identifier in (1, 2)
    if console:
        stream = sys.stdout if identifier == 1 else sys.stderr
        if stream is None:
            raise Unsupported("No console available for formatted output")
    else:
        stream = file_stream(identifier, "writable")
    if not arguments:
        raise NumericalError("Expected a format string")
    template, *values = arguments
    if not isinstance(template, str):
        raise Unsupported("Formatted file output requires scalar text format")
    escapes = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}
    template = re.sub(r"\\([nrt\\])", lambda match: escapes[match[1]], template)
    parts = []
    end = used = 0
    try:
        for match in re.finditer(r"%(?:%|[-+ #0]*\d*(?:\.\d+)?[diufegFEGs])", template):
            literal = template[end:match.start()]
            if "%" in literal:
                raise Unsupported("Unsupported file format conversion")
            parts.append(literal)
            end = match.end()
            spec = match.group()
            if spec == "%%":
                parts.append("%")
                continue
            if used == len(values):
                raise Unsupported("Formatted writing requires one scalar per conversion")
            value = values[used]
            used += 1
            rendered = spec % value
            if spec[-1] in "fegFEG" and isinstance(value, Real) and not np.isfinite(value):
                rendered = re.sub(r"nan|inf", lambda token: "NaN" if token.group().lower() == "nan" else "Inf",
                                  rendered, flags=re.IGNORECASE)
            parts.append(rendered)
        if "%" in template[end:] or used != len(values):
            raise Unsupported("Unsupported file format or extra values")
        formatted = "".join(parts) + template[end:]
        stream.write(formatted)
    except Unsupported:
        raise
    except (OSError, TypeError, ValueError) as error:
        raise NumericalError(str(error)) from error
    return strlength(formatted) if console else len(formatted.encode("utf-8"))
