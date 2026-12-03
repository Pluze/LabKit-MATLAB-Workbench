"""Read the Intan RHS header and index complete waveform blocks."""
from math import isfinite, nan
from os import fstat
from pathlib import Path
from struct import calcsize, unpack

import numpy as np

from matlab_subset import NumericalError, StructVector, Table, Text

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
