"""MATLAB datetime values and their text and missing-value semantics."""
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from numbers import Real

import numpy as np

from matlab_values import Text, Unsupported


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


def is_not_a_time(value):
    if isinstance(value, MissingDateTimes):
        return True if value.shape == (1, 1) else np.ones(value.shape, dtype=bool)
    if is_datetime(value):
        return False
    raise Unsupported("isnat requires a linked datetime value")


def is_datetime(value):
    return isinstance(value, (date, DateTimeValue, MissingDateTimes))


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
    if isinstance(value, MissingDateTimes):
        return None if value.shape == (1, 1) else np.full(value.shape, None, dtype=object)
    if isinstance(value, DateTimeValue):
        stamp = value.value
        if value.format == "yyyyMMdd_HHmmss":
            return Text(stamp.strftime("%Y%m%d_%H%M%S"))
        return Text(f"{calendar_date_text(stamp)} {stamp:%H:%M:%S}")
    return Text(workbook_date_text(value))
