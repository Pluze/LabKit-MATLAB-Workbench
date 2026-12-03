"""Native Python reader and detector for the tabular chrono experiment."""
from dataclasses import dataclass
from itertools import accumulate, groupby
from math import isfinite, isnan, nan
from pathlib import Path
import re
from statistics import median

from dta_tables import positions, read_table, tokenize


@dataclass(frozen=True)
class Chrono:
    name: str
    sample: tuple
    time: tuple
    voltage: tuple
    current: tuple
    steps: dict
    area: float


def read_chrono(path):
    tokens = tokenize(path)
    tables = positions(tokens)
    if len(tables) != 1 or tokens[tables[0]][0].upper() != "CURVE":
        raise ValueError("Expected exactly one chrono CURVE table")
    table, = tables
    if tokens[table + 1:table + 3] != [["Pt", "T", "Vf", "Im"], ["#", "s", "V", "A"]]:
        raise ValueError("Expected chrono Pt/T/Vf/Im columns and units")
    rows = read_table(tokens, table, len(tokens))["data"]
    finite_rows = [row for row in rows if all(map(isfinite, row[1:]))]
    if len(finite_rows) < 5:
        raise ValueError("Not enough valid T/Vf/Im points.")
    point, time, voltage, current = zip(*finite_rows)
    if any(left >= right for left, right in zip(time, time[1:])):
        raise ValueError("Experiment requires strictly increasing chrono times")
    steps = {}
    area = nan
    for row in tokens[1:table]:
        key = row[0]
        step = re.fullmatch(r"([IVT])STEP([0-9]+)", key)
        if step or key == "AREA":
            value = float(row[2]) if len(row) > 2 else nan
            if isfinite(value):
                if step:
                    kind, index = step.groups()
                    steps.setdefault(int(index), {})[kind] = value
                else:
                    area = value
    return Chrono(Path(path).name, point, time, voltage, current, steps, area)


def phase(start, end, current):
    return {"start_s": start, "end_s": end, "current_A": current}


def timed_window(start, end):
    return {"start_s": start, "end_s": end}


def gap(start, end):
    return {**timed_window(start, end), "center_s": (start + end) / 2}


def metadata_pulses(trace):
    if not trace.steps:
        raise ValueError("Metadata pulse detection: no ISTEP/TSTEP or VSTEP/TSTEP steps found.")
    steps = [trace.steps[index] for index in sorted(trace.steps)]
    durations = [step.get("T", nan) for step in steps]
    if not any(map(isfinite, durations)):
        raise ValueError("Metadata pulse detection: invalid step values.")
    kind, mode = ("I", "current") if any(isfinite(step.get("I", nan)) for step in steps) else ("V", "voltage")
    if not any(isfinite(step.get(kind, nan)) for step in steps):
        raise ValueError("Metadata pulse detection: neither current nor voltage step values were found.")
    values = [(i, step[kind]) for i, step in enumerate(steps)
              if not isnan(step.get(kind, nan))]
    cath, low = min(values, key=lambda pair: pair[1])
    anod, high = max(values, key=lambda pair: pair[1])
    if not isfinite(low) or not isfinite(high) or low >= 0 or high <= 0:
        raise ValueError(f"Metadata pulse detection: could not find both negative and positive {mode} steps.")
    if anod < cath:
        raise ValueError(f"Metadata pulse detection: positive {mode} step appears before negative step.")
    bounds = (0, *accumulate(durations))
    pulse = {"pre": timed_window(bounds[cath - 1] if cath else trace.time[0], bounds[cath]),
             "cath": phase(bounds[cath], bounds[cath + 1], low if kind == "I" else nan),
             "gap": gap(bounds[cath + 1], bounds[anod]),
             "anod": phase(bounds[anod], bounds[anod + 1], high if kind == "I" else nan),
             "post": timed_window(bounds[anod + 1], bounds[anod + 2]
                                  if anod + 1 < len(steps) else trace.time[-1])}
    message = f"Metadata pulse detection OK ({mode}-controlled): cath step {cath + 1}, anod step {anod + 1}."
    return pulse, f"metadata-{mode}", message


def segments(mask):
    for accepted, group in groupby(enumerate(mask), key=lambda item: item[1]):
        if accepted:
            indices = [index for index, _ in group]
            yield indices[0], indices[-1]


def current_pulses(trace):
    current_floor_a = 1e-12
    dominant_fraction = 0.25
    peak = max((abs(value) for value in trace.current if not isnan(value)), default=nan)
    threshold = max(current_floor_a, dominant_fraction * peak)
    negative = list(segments(value <= -threshold for value in trace.current))
    positive = list(segments(value >= threshold for value in trace.current))
    if not negative or not positive:
        raise ValueError("Auto pulse detection: could not find both cathodic and anodic segments.")

    def length(window):
        return window[1] - window[0]

    cath = max(negative, key=length)
    later = [window for window in positive if window[0] > cath[1]]
    if not later:
        raise ValueError("Auto pulse detection: found cathodic segment but no later anodic segment.")
    anod = max(later, key=length)
    pulse = {name: phase(trace.time[start], trace.time[end],
                         median(trace.current[start:end + 1]))
             for name, (start, end) in (("cath", cath), ("anod", anod))}
    pulse.update(pre=timed_window(trace.time[0], pulse["cath"]["start_s"]),
                 gap=gap(pulse["cath"]["end_s"], pulse["anod"]["start_s"]),
                 post=timed_window(pulse["anod"]["end_s"], trace.time[-1]))
    message = (f"Auto pulse detection OK: cath [{cath[0] + 1} {cath[1] + 1}], "
               f"anod [{anod[0] + 1} {anod[1] + 1}].")
    return pulse, "auto-from-Im", message


def detect(trace, mode):
    match mode:
        case "Auto from Im only":
            return current_pulses(trace)
        case "Metadata only":
            return metadata_pulses(trace)
        case "Metadata first, then auto":
            try:
                return metadata_pulses(trace)
            except ValueError as metadata_error:
                try:
                    pulse, method, message = current_pulses(trace)
                except ValueError as current_error:
                    raise ValueError(f"{metadata_error} | {current_error}") from current_error
                return pulse, method, f"{metadata_error} | fallback success: {message}"
        case _:
            raise ValueError(f"Unsupported pulse detection mode: {mode}.")
