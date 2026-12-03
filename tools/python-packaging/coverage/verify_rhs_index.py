"""Verify compiled RHS indexing without loading waveform bytes."""
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

import numpy as np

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


def synthetic_waveforms():
    return synthetic_header() + b"".join(
        np.arange(block * 128, (block + 1) * 128, dtype="<i4").tobytes()
        + np.vstack((
            np.full(128, 32768 + 3 + block), np.full(128, 512 + 2 + block),
            np.full(128, 0x8102 if block == 0 else 3), np.full(128, 32768 + 5),
            np.full(128, 32768 - 5), np.full(128, 1 << (3 if block == 0 else 4)),
            np.full(128, 1 << 5),
        )).astype("<u2").tobytes() for block in range(2)
    ) + b"partial"


with TemporaryDirectory(prefix="LabKit RHS index ") as directory:
    folder = Path(directory)
    source = folder / "indexProbe.m"
    source.write_text("function [index,status] = indexProbe(path)\n[index,status] = labkit.rhs.indexFile(path);\nend\n")
    (folder / "windowProbe.m").write_text(
        "function [window,status] = windowProbe(path,opts)\n[window,status] = labkit.rhs.readWindow(path,opts);\nend\n"
    )
    (folder / "discoveryProbe.m").write_text(
        """function [paths, extensions] = discoveryProbe(folder)
paths = labkit.rhs.findFiles(folder);
[~, ~, extensions] = arrayfun(@(path) fileparts(char(path)), string(paths), ...
    "UniformOutput", false);
end
""", encoding="utf-8")
    code, _ = link(["indexProbe", "windowProbe", "discoveryProbe"], [folder])
    scope = {}
    exec(code, scope)
    index_file = scope["ENTRIES"]["indexProbe"]
    signals = folder / "channel files"
    (signals / "nested").mkdir(parents=True)
    files = [signals / ".hidden.rhs", signals / "nested" / "Synthetic Ω.rhs"]
    for item in files:
        item.touch()
    (signals / "other.csv").touch()
    matches, extensions = scope["ENTRIES"]["discoveryProbe"](str(signals))
    assert list(matches) == [str(item.resolve()) for item in files]
    assert matches.shape == (2, 1) and extensions.shape == (2, 1)
    assert list(extensions) == [".rhs", ".rhs"]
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
    path.write_bytes(synthetic_waveforms())
    read = scope["ENTRIES"]["windowProbe"]
    for family, expected in (
            ("amplifier", [[.585], [.78]]), ("dc", [[-.03846], [-.05769]]),
            ("stim", [[-2], [3]]), ("adc", [[.0015625], [.0015625]]),
            ("dac", [[-.0015625], [-.0015625]]),
            ("digitalin", [[0, 1], [1, 0]]), ("digitalout", [[1], [1]])):
        opts = {"family": family, "timeRangeSec": [127 / 30000, 128 / 30000]}
        if family == "digitalin":
            opts["channels"] = ["DIN2", "din-1"]
        window, status = read(str(path), opts)
        assert status["ok"] and "trailing partial bytes" in status["message"]
        assert window["sampleRange"].tolist() == [128, 129]
        if family == "digitalin":
            assert window["channels"].tolist() == ["DIN2", "DIN1"]
        np.testing.assert_allclose(window["timeSec"][:, 0], [127 / 30000, 128 / 30000], rtol=0, atol=0)
        tolerance = 1e-8 if family == "stim" else 1e-15
        np.testing.assert_allclose(window["values"], expected, rtol=tolerance, atol=0)
    window, status = read(str(path), {"timeRangeSec": [4., 7.]})
    assert status["ok"] and window["values"].shape == (0, 1)
print("PASS compiled RHS discovery, index and all seven waveform families across block boundaries")
