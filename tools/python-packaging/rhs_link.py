"""Read the Intan RHS header and index complete waveform blocks."""
from math import floor, inf, isfinite, nan
from os import fstat
from pathlib import Path
from struct import calcsize, unpack
import re

import numpy as np

from matlab_subset import Table, cell_spread
from matlab_values import Cell, NumericalError, StructVector, Text

SAMPLES_PER_BLOCK = 128
FAMILIES = dict(zip((0, 3, 4, 5, 6), ("amplifier", "boardAdc", "boardDac", "boardDigIn", "boardDigOut")))
CHANNEL_FIELDS = (
    "nativeName", "customName", "nativeOrder", "customOrder", "boardStream", "chipChannel",
    "portName", "portPrefix", "portNumber", "electrodeImpedanceMagnitude", "electrodeImpedancePhase",
)
TRIGGER_FIELDS = ("voltageTriggerMode", "voltageThreshold", "digitalTriggerChannel", "digitalEdgePolarity")
GROUP_FIELDS = ("name", "prefix", "enabled", "numChannels", "numAmplifierChannels")


class HeaderReader:
    def __init__(self, stream):
        self.stream = stream
        self.size = fstat(stream.fileno()).st_size

    def read(self, format, message="Unexpected end of RHS header."):
        format = "<" + format
        data = self.stream.read(calcsize(format))
        if len(data) != calcsize(format):
            raise ValueError(message)
        return unpack(format, data)

    def text(self):
        size, = self.read("I", "Unexpected end of RHS QString.")
        if size == 0xFFFFFFFF:
            return Text("")
        if size % 2:
            raise ValueError("RHS QString byte count is not even.")
        if size > self.size - self.stream.tell():
            raise ValueError("Unexpected end of RHS QString data.")
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError("Unexpected end of RHS QString data.")
        return Text(data.decode("utf-16-le", errors="surrogatepass"))


def read_groups(reader):
    count, = reader.read("h")
    if count < 0:
        raise ValueError("Invalid RHS signal group count.")
    families = {name: StructVector(fields=CHANNEL_FIELDS) for name in FAMILIES.values()}
    triggers = StructVector(fields=TRIGGER_FIELDS)
    groups = StructVector(fields=GROUP_FIELDS)
    for port in range(1, count + 1):
        name, prefix = reader.text(), reader.text()
        enabled, channels, amplifiers = reader.read("hhh")
        if channels < 0 or not 0 <= amplifiers <= channels:
            raise ValueError("Invalid RHS signal group channel count.")
        groups.append(dict(name=name, prefix=prefix, enabled=bool(enabled),
                           numChannels=channels, numAmplifierChannels=amplifiers))
        for _ in range(channels):
            native, custom = reader.text(), reader.text()
            native_order, custom_order, kind, active, chip, _, stream = reader.read("7h")
            trigger = reader.read("4h")
            magnitude, phase = reader.read("ff")
            if not (enabled and active and kind in FAMILIES):
                continue
            families[FAMILIES[kind]].append(dict(zip(CHANNEL_FIELDS, (
                native, custom, native_order, custom_order, stream, chip, name, prefix, port, magnitude, phase,
            ), strict=True)))
            if kind == 0:
                triggers.append(dict(zip(TRIGGER_FIELDS, trigger, strict=True)))
    return families, triggers, groups


def channel_table(families):
    names = ("nativeName", "customName", "nativeOrder", "customOrder", "chipChannel", "boardStream", "portName",
             "electrodeImpedanceMagnitude", "electrodeImpedancePhase")
    rows = [(family, channel) for family, channels in families.items() for channel in channels]
    table = Table(family=np.array([family for family, _ in rows], dtype=str))
    for name in names:
        dtype = str if name in ("nativeName", "customName", "portName") else float
        label = name.replace("electrodeImpedance", "impedance")
        table[label] = np.asarray([channel[name] for _, channel in rows], dtype=dtype)
    return table


def read_header(reader):
    magic, = reader.read("I")
    if magic != 0xD69127AC:
        raise ValueError("Unrecognized Intan RHS file magic number.")
    major, minor, rate, dsp = reader.read("hhfh")
    if not isfinite(rate) or rate <= 0:
        raise ValueError("Invalid RHS sample rate.")
    frequencies = dict(amplifierSampleRateHz=rate, boardAdcSampleRateHz=rate,
                       boardDigitalInSampleRateHz=rate, dspEnabled=bool(dsp))
    names = ("DspCutoffFrequencyHz", "LowerBandwidthHz", "LowerSettleBandwidthHz", "UpperBandwidthHz")
    for mode in ("actual", "desired"):
        frequencies.update(zip((mode + name for name in names), reader.read("4f"), strict=True))
    notch, desired, actual = reader.read("hff")
    frequencies.update(notchFilterFrequencyHz={1: 50, 2: 60}.get(notch, 0),
                       desiredImpedanceTestFrequencyHz=desired, actualImpedanceTestFrequencyHz=actual)
    settle, recovery, step, limit, target = reader.read("hhfff")
    stimulation = dict(stimStepSize=step, chargeRecoveryCurrentLimit=limit, chargeRecoveryTargetVoltage=target,
                       ampSettleMode=settle, chargeRecoveryMode=recovery)
    notes = {f"note{number}": str(reader.text()) for number in (1, 2, 3)}
    dc, board = reader.read("hh")
    reference = reader.text()
    families, triggers, groups = read_groups(reader)
    offset = reader.stream.tell()
    data_bytes = reader.size - offset
    sample_bytes = (4 + (4 + 2 * bool(dc)) * len(families["amplifier"])
                    + 2 * (len(families["boardAdc"]) + len(families["boardDac"])
                           + bool(families["boardDigIn"]) + bool(families["boardDigOut"])))
    block_bytes = SAMPLES_PER_BLOCK * sample_bytes
    blocks, remainder = divmod(data_bytes, block_bytes)
    samples = blocks * SAMPLES_PER_BLOCK
    return dict(fileVersion=np.array([major, minor], dtype=float), sampleRateHz=rate,
                samplesPerBlock=SAMPLES_PER_BLOCK, frequencyParameters=frequencies, stimParameters=stimulation,
                notes=notes, dcAmplifierSaved=bool(dc), boardMode=board, referenceChannel=reference,
                channelFamilies=families, channelTable=channel_table(families), spikeTriggers=triggers, signalGroups=groups,
                fileBytes=reader.size, dataOffsetBytes=offset, bytesPerBlock=block_bytes, dataBytes=data_bytes,
                blockCount=blocks, sampleCount=samples, durationSec=samples / rate, exactBlocks=remainder == 0)


def index_file(filepath):
    if not isinstance(filepath, str):
        raise NumericalError("Filepath must be a character vector or string scalar.",
                             identifier="labkit:rhs:InvalidFilepath")
    filepath = str(filepath)
    path = Path(filepath)
    info = dict(type=Text("rhsInfo"), version=1, filepath=filepath, name=Text(path.name),
                fileVersion=np.array([nan, nan]), sampleRateHz=nan, durationSec=nan,
                channelFamilies={}, channelTable=Table(), dataOffsetBytes=nan, bytesPerBlock=nan,
                blockCount=0, sampleCount=0, exactBlocks=False)
    status = dict(ok=False, message=Text(""), filepath=filepath)
    try:
        if not path.is_file():
            raise ValueError("File not found.")
        with path.open("rb") as stream:
            info.update(read_header(HeaderReader(stream)))
    except OSError:
        status["message"] = Text("Could not open RHS file.")
    except ValueError as error:
        status["message"] = Text(str(error))
    else:
        status["ok"] = True
        if not info["exactBlocks"]:
            status["message"] = Text("Data section has trailing partial bytes; full blocks are still indexed.")
    fields = ("sampleRateHz", "dataOffsetBytes", "bytesPerBlock", "blockCount", "sampleCount", "durationSec", "exactBlocks")
    index = dict(type=Text("rhsIndex"), version=1, filepath=filepath, info=info,
                 samplesPerBlock=SAMPLES_PER_BLOCK, dataBytes=info.get("dataBytes", nan),
                 **{name: info[name] for name in fields}, hasData=info["sampleCount"] > 0)
    return index, status


FAMILY_OPTIONS = {
    "amplifier": ("amplifier", "microvolts", ("amplifier", "amp")),
    "stim": ("amplifier", "microamps", ("stim", "stimulus", "stimcurrent")),
    "dcAmplifier": ("amplifier", "volts", ("dc", "dcamplifier", "dcamp")),
    "boardAdc": ("boardAdc", "volts", ("boardadc", "adc")),
    "boardDac": ("boardDac", "volts", ("boarddac", "dac")),
    "boardDigIn": ("boardDigIn", "logical", ("boarddigin", "digitalin", "digin")),
    "boardDigOut": ("boardDigOut", "logical", ("boarddigout", "digitalout", "digout")),
}


def normalize_name(value):
    return re.sub(r"[^A-Za-z0-9]", "", value).lower()


def channel_indices(selection, channels):
    if isinstance(selection, Cell):
        selection = cell_spread(selection)
    values = np.asarray(selection)
    if not values.size or (isinstance(selection, str) and not isinstance(selection, Text) and not selection):
        return list(range(len(channels)))
    if values.dtype.kind in "iuf":
        indices = values.ravel(order="F")
        if not np.all(np.isfinite(indices) & (indices == np.floor(indices)) & (indices >= 1) & (indices <= len(channels))):
            raise NumericalError("Numeric channel selection is outside the selected family.",
                                 identifier="labkit:rhs:InvalidChannel")
        return (indices.astype(np.intp) - 1).tolist()
    if values.dtype.kind != "U":
        raise NumericalError("Expected RHS channel names or indices.", identifier="labkit:rhs:InvalidChannel")
    pairs = [(channel["nativeName"], channel["customName"]) for channel in channels]
    normalized = [tuple(map(normalize_name, pair)) for pair in pairs]
    result = []
    for name in values.ravel(order="F"):
        exact = next((i for i, pair in enumerate(pairs) if name in pair), None)
        if exact is None:
            key = normalize_name(name)
            exact = next((i for i, pair in enumerate(normalized) if key in pair), None)
        if exact is None:
            raise NumericalError(f"RHS channel not found in selected family: {name}.", identifier="labkit:rhs:InvalidChannel")
        result.append(exact)
    return result


def sample_bounds(value, index):
    values = np.asarray(value)
    if (values.dtype.kind not in "biuf" or values.size != 2 or values.ndim > 2
            or values.ndim == 2 and 1 not in values.shape or np.any(np.isnan(values))):
        raise NumericalError("timeRangeSec must be a two-element numeric vector.",
                             identifier="labkit:rhs:InvalidTimeRange")
    first, last = values.ravel()
    first = max(0., float(first))
    if last < first:
        raise NumericalError("timeRangeSec end must be greater than or equal to start.",
                             identifier="labkit:rhs:InvalidTimeRange")
    rate = index["sampleRateHz"]
    start = first * rate
    stop = float(last) * rate
    return (floor(start) + 1 if isfinite(start) else start,
            min(index["sampleCount"], floor(stop) + 1) if isfinite(stop) else index["sampleCount"])


def block_layout(info):
    spb = info["samplesPerBlock"]
    families = info["channelFamilies"]
    amp_count = len(families["amplifier"])
    widths = (amp_count, amp_count if info["dcAmplifierSaved"] else 0, amp_count,
              len(families["boardAdc"]), len(families["boardDac"]),
              int(bool(families["boardDigIn"])), int(bool(families["boardDigOut"])))
    offset = 4 * spb
    locations = {}
    order = ("amplifier", "dcAmplifier", "stim", "boardAdc", "boardDac", "boardDigIn", "boardDigOut")
    for name, width in zip(order, widths, strict=True):
        locations[name] = (offset, width)
        offset += 2 * width * spb
    return locations


def read_samples(stream, index, family, channels, indices, start, end):
    info = index["info"]
    spb = index["samplesPerBlock"]
    offset, count = block_layout(info)[family]
    n_samples = end - start + 1
    time = np.empty((n_samples, 1))
    values = np.empty((n_samples, len(indices)))
    digits = family in ("boardDigIn", "boardDigOut")
    if digits:
        positions = np.array([channels[i]["nativeOrder"] for i in indices], dtype=np.intp)
        if not np.all((positions >= 0) & (positions < 16)):
            raise ValueError("RHS digital channel bit is outside its packed word.")
    first_block, last_block = (start - 1) // spb, (end - 1) // spb
    cursor = 0
    stream.seek(index["dataOffsetBytes"] + first_block * index["bytesPerBlock"])
    for block in range(first_block, last_block + 1):
        data = stream.read(index["bytesPerBlock"])
        if len(data) != index["bytesPerBlock"]:
            raise ValueError("Unexpected end of RHS data block.")
        lo, hi = max(0, start - 1 - block * spb), min(spb, end - block * spb)
        timestamps = np.frombuffer(data, dtype="<i4", count=spb)
        raw = np.frombuffer(data, dtype="<u2", count=count * spb, offset=offset).reshape(count, spb)
        if digits:
            scaled = ((raw[0, lo:hi] >> positions[:, None]) & 1).T
        elif family == "stim":
            amplitude = (raw[indices, lo:hi] & 0x1FFF).astype(float)
            negative = amplitude >= 256
            scaled = (info["stimParameters"]["stimStepSize"] * (amplitude - 256 * negative)
                      * (1 - 2 * negative) / 1e-6).T
        else:
            gain, zero = {"amplifier": (.195, 32768), "dcAmplifier": (-.01923, 512),
                          "boardAdc": (312.5e-6, 32768), "boardDac": (312.5e-6, 32768)}[family]
            scaled = (gain * (raw[indices, lo:hi].astype(float) - zero)).T
        section = slice(cursor, cursor + hi - lo)
        time[section, 0] = timestamps[lo:hi] / index["sampleRateHz"]
        values[section] = scaled
        cursor += hi - lo
    return time, values


def read_window(filepath, opts=None):
    if opts is None:
        opts = {}
    if not isinstance(opts, dict) or isinstance(opts, Table):
        raise NumericalError("RHS options must be a scalar struct.", identifier="labkit:rhs:InvalidOptions")
    unknown = opts.keys() - {"family", "channels", "timeRangeSec"}
    if unknown:
        raise NumericalError(f"Unknown RHS option: {min(unknown)}.", identifier="labkit:rhs:InvalidOptions")
    index, status = index_file(filepath)
    filepath = index["filepath"]
    window = dict(type=Text("rhsWindow"), version=1, sourcePath=filepath, name=Text(Path(filepath).name),
                  family=Text(""), unit=Text(""), sampleRateHz=nan, sampleRange=np.array([nan, nan]),
                  channels=np.empty((1, 0), dtype=str), timeSec=np.empty((0, 1)), values=np.empty((0, 0)))
    if not status["ok"]:
        return window, status
    if not index["hasData"]:
        status.update(ok=False, message=Text("RHS file has no waveform data."))
        return window, status
    requested = opts.get("family", "amplifier")
    key = normalize_name(requested) if isinstance(requested, str) else ""
    family = next((name for name, (_, _, aliases) in FAMILY_OPTIONS.items() if key in aliases), None)
    if family is None:
        raise NumericalError(f"Unsupported RHS channel family: {requested}.", identifier="labkit:rhs:InvalidFamily")
    channel_family, unit, _ = FAMILY_OPTIONS[family]
    channels = index["info"]["channelFamilies"][channel_family]
    if not channels or family == "dcAmplifier" and not index["info"]["dcAmplifierSaved"]:
        status.update(ok=False, message=Text("Selected RHS channel family has no channels."))
        return window, status
    indices = channel_indices(opts.get("channels", []), channels)
    start, end = sample_bounds(opts.get("timeRangeSec", [0, inf]), index)
    message = ""
    if start > end:
        time, values = np.empty((0, 1)), np.empty((0, len(indices)))
        message = "No samples in requested window."
    else:
        try:
            with Path(filepath).open("rb") as stream:
                time, values = read_samples(stream, index, family, channels, indices, start, end)
        except (OSError, ValueError) as error:
            status.update(ok=False, message=Text(str(error)))
            return window, status
        if not index["exactBlocks"]:
            message = "Read full RHS blocks only; file has trailing partial bytes."
    status["message"] = Text(message)
    names = np.array([channels[i]["nativeName"] for i in indices], dtype=str)
    window.update(family=Text(family), unit=Text(unit), sampleRateHz=index["sampleRateHz"],
                  sampleRange=np.array([start, end], dtype=float), channels=names, timeSec=time, values=values)
    return window, status
