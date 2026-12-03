"""Verify compiled RHS indexing without loading waveform bytes."""
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from link_matlab import link


def qstring(value):
    encoded = value.encode("utf-16-le")
    return pack("<I", len(encoded)) + encoded


def synthetic_header():
    header = pack("<Ihhfh8fhffhhfff", 0xD69127AC, 3, 4, 30000, 1,
                  0, 1, 1, 7500, 0, 1, 1, 7500, 1, 1000, 1000, 0, 0, 1e-6, 0, 0)
    header += qstring("Synthetic") + qstring("") + qstring("") + pack("<hh", 1, 0) + qstring("n/a")
    channels = [("Σ1", 0, 1), ("ADC1", 3, 1), ("DAC1", 4, 1),
                ("DIN1", 5, 1), ("DIN2", 5, 1), ("DOUT1", 6, 1), ("Disabled", 0, 0)]
    header += pack("<h", 1) + qstring("Port A") + qstring("A") + pack("<hhh", 1, len(channels), 2)
    for position, (name, kind, enabled) in enumerate(channels):
        header += qstring(name) * 2 + pack("<11hff", position, position, kind, enabled,
                                           position, 0, 0, 0, 0, 0, 0, 0., 0.)
    return header


with TemporaryDirectory(prefix="LabKit RHS index ") as directory:
    folder = Path(directory)
    source = folder / "indexProbe.m"
    source.write_text("function [index,status] = indexProbe(path)\n[index,status] = labkit.rhs.indexFile(path);\nend\n")
    code, _ = link(["indexProbe"], [folder])
    scope = {}
    exec(code, scope)
    index_file = scope["ENTRIES"]["indexProbe"]
    path = folder / "synthetic.rhs"
    header = synthetic_header()
    block_bytes = 128 * (4 + 6 + 2 + 2 + 2 + 2)
    for data in (b"", bytes(2 * block_bytes), bytes(2 * block_bytes + 1)):
        path.write_bytes(header + data)
        index, status = index_file(str(path))
        assert status["ok"] and index["info"]["dcAmplifierSaved"]
        assert index["dataOffsetBytes"] == len(header) and index["bytesPerBlock"] == block_bytes
        assert index["dataBytes"] == len(data) and index["sampleCount"] == (256 if data else 0)
        assert index["exactBlocks"] == (len(data) % block_bytes == 0)
        assert bool(status["message"]) == (not index["exactBlocks"])
        channels = index["info"]["channelTable"]
        assert channels["nativeName"].tolist() == ["Σ1", "ADC1", "DAC1", "DIN1", "DIN2", "DOUT1"]
        assert index["info"]["frequencyParameters"]["notchFilterFrequencyHz"] == 50
    for data, message in ((b"\0" * 4, "Unrecognized Intan RHS file magic number."),
                          (header[:-1], "Unexpected end of RHS header.")):
        path.write_bytes(data)
        index, status = index_file(str(path))
        assert not status["ok"] and status["message"] == message and not index["hasData"]
    _, status = index_file(str(folder / "missing.rhs"))
    assert not status["ok"] and status["message"] == "File not found."
print("PASS compiled RHS index, packed digital channels, truncated blocks and invalid input")
