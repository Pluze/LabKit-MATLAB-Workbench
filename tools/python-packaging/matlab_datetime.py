"""MATLAB datetime values and their text and missing-value semantics."""
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np

from matlab_values import Text, Unsupported


@dataclass(frozen=True)
class DateTimeValue:
    value: datetime
    format: str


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
