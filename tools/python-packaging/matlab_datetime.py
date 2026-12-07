"""MATLAB datetime values and their text and missing-value semantics."""
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from numbers import Real

import numpy as np

from matlab_values import Text, Unsupported


FIXED_DATETIME_FORMATS = {
    "yyyyMMdd_HHmmss": "%Y%m%d_%H%M%S",
    "yyyy-MM-dd HH:mm:ss": "%Y-%m-%d %H:%M:%S",
}


def local_timezone_name():
    from PySide6.QtCore import QTimeZone

    return bytes(QTimeZone.systemTimeZoneId()).decode("ascii")


@dataclass(frozen=True)
class SecondsDuration:
    values: np.ndarray

    def __truediv__(self, divisor):
        if not isinstance(divisor, Real):
            return NotImplemented
        with np.errstate(divide="ignore", invalid="ignore"):
            return SecondsDuration(np.asarray(np.divide(self.values, divisor)))


@dataclass(frozen=True)
class DateTimeValue:
    value: datetime
    format: str

    def __getitem__(self, field):
        names = {"Year": "year", "Month": "month", "Day": "day", "Hour": "hour", "Minute": "minute"}
        if field in names:
            return getattr(self.value, names[field])
        raise Unsupported(f"Unlinked datetime field {field!r}")

    def __sub__(self, other):
        if not isinstance(other, DateTimeValue):
            return NotImplemented
        left, right = self.value, other.value
        if (left.tzinfo is None) != (right.tzinfo is None):
            raise Unsupported("Cannot subtract zoned and unzoned datetime values")
        if left.tzinfo is not None:
            left, right = left.astimezone(UTC), right.astimezone(UTC)
        return SecondsDuration(np.asarray((left - right).total_seconds()))

    def __add__(self, other):
        if not isinstance(other, SecondsDuration):
            return NotImplemented
        if other.values.size != 1 or not np.isfinite(other.values.item()):
            raise Unsupported("Datetime addition requires a finite scalar duration")
        value = self.value
        offset = timedelta(seconds=other.values.item())
        if value.tzinfo is None:
            return DateTimeValue(value + offset, self.format)
        elapsed = value.astimezone(UTC) + offset
        return DateTimeValue(elapsed.astimezone(value.tzinfo), self.format)


@dataclass(frozen=True)
class MissingDateTimes:
    shape: tuple[int, ...]
    zone: str
    format: str


@dataclass(frozen=True)
class DateTimeColumn:
    values: tuple[datetime | None, ...]
    zone: str
    format: str

    @property
    def shape(self):
        return len(self.values), 1

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return (self[index] for index in range(len(self)))

    def __getitem__(self, indices):
        if isinstance(indices, (int, np.integer)):
            stamp = self.values[indices]
            return (MissingDateTimes((1, 1), self.zone, self.format) if stamp is None
                    else DateTimeValue(stamp, self.format))
        if indices.ndim > 2 or indices.ndim == 2 and 1 not in indices.shape:
            raise Unsupported("Datetime indexing currently links scalar and vector indices")
        return DateTimeColumn(tuple(self.values[index] for index in indices.flat), self.zone, self.format)


def datetime_column(values):
    parts = []
    for value in values:
        if isinstance(value, DateTimeColumn):
            parts.append(value)
        elif isinstance(value, DateTimeValue):
            zone = value.value.tzinfo
            parts.append(DateTimeColumn((value.value,), getattr(zone, "key", str(zone)) if zone else "",
                                        value.format))
        elif isinstance(value, MissingDateTimes) and len(value.shape) == 2 and value.shape[1] == 1:
            parts.append(DateTimeColumn((None,) * value.shape[0], value.zone, value.format))
        else:
            raise Unsupported("Datetime concatenation requires datetime scalars or columns")
    first = parts[0]
    if any(part.zone != first.zone for part in parts):
        raise Unsupported("Datetime concatenation requires the same time zone")
    return DateTimeColumn(tuple(stamp for part in parts for stamp in part.values), first.zone, first.format)


def is_not_a_time(value):
    if isinstance(value, DateTimeColumn):
        return np.asarray([stamp is None for stamp in value.values], dtype=bool).reshape(value.shape)
    if isinstance(value, MissingDateTimes):
        return True if value.shape == (1, 1) else np.ones(value.shape, dtype=bool)
    if is_datetime(value):
        return False
    raise Unsupported("isnat requires a linked datetime value")


def is_datetime(value):
    return isinstance(value, (date, DateTimeValue, DateTimeColumn, MissingDateTimes))


def calendar_date_text(value):
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{value.day:02d}-{months[value.month - 1]}-{value.year:04d}"


def workbook_date_text(value):
    if not isinstance(value, date) or isinstance(value, datetime) and value.tzinfo is not None:
        raise Unsupported("Only timezone-free workbook dates are linked")
    result = calendar_date_text(value)
    if isinstance(value, datetime) and (value.hour or value.minute or value.second or value.microsecond):
        result += f" {value.hour:02d}:{value.minute:02d}:{value.second:02d}"
    return result


def datetime_string(value):
    if isinstance(value, DateTimeColumn):
        strings = [None if stamp is None else datetime_string(DateTimeValue(stamp, value.format))
                   for stamp in value.values]
        return np.asarray(strings, dtype=object if None in strings else str).reshape(value.shape)
    if isinstance(value, MissingDateTimes):
        return None if value.shape == (1, 1) else np.full(value.shape, None, dtype=object)
    if isinstance(value, DateTimeValue):
        stamp = value.value
        if value.format in FIXED_DATETIME_FORMATS:
            return Text(stamp.strftime(FIXED_DATETIME_FORMATS[value.format]))
        return Text(f"{calendar_date_text(stamp)} {stamp:%H:%M:%S}")
    return Text(workbook_date_text(value))
