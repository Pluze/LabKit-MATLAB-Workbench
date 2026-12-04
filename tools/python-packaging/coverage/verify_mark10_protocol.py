"""Exercise source-linked Mark-10 protocol decoding without opening a serial port."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_values import Cell, NumericalError, Text

with TemporaryDirectory(prefix="LabKit protocol decoding ") as folder:
    root = Path(folder)
    (root / "decodeProbe.m").write_text("""function [sample, settings] = decodeProbe(sampleInput, settingsInput)
sample = labkit.mark10.decodeSample(sampleInput);
settings = labkit.mark10.decodeSettings(settingsInput);
end
""", encoding="utf-8")
    sources = set()
    code, _ = link(["decodeProbe"], [root], source_files=sources)
    assert {"decodeSample.m", "decodeSettings.m"} <= {path.name for path in sources}
    scope = {}
    exec(code, scope)
    decode = scope["ENTRIES"]["decodeProbe"]

    sample_input = "99.0 N\r\n2.500 lbf\r\n0.125 IN\r\n"
    settings_input = ("1.25 N\r\nV1.00;N;CUR;FLTC3;FLTP1;aout25;AOFF5;FULL;"
                      "IPOL1;OPOL0;B0;FUTURE7\r\n1.26 N")
    for encode in (Text, lambda raw: np.frombuffer(raw.encode("utf-8"), dtype=np.uint8)):
        sample, settings = decode(encode(sample_input), encode(settings_input), _m_nargout=2)
        assert sample["Valid"] and sample["RawText"] == sample_input
        np.testing.assert_allclose([sample["Force_N"], sample["Travel_mm"]],
                                   [11.12055403815125, 3.175], rtol=0, atol=1e-12)
        assert (settings["Unit"], settings["Mode"]) == ("N", "CUR")
        assert [settings[key] for key in ("CurrentFilter", "DisplayFilter", "AutoOutput")] == [8, 2, 25]
        assert settings["InvertPolarity"]
        np.testing.assert_array_equal(settings["UnknownTokens"], [["FUTURE7"]])

    invalid, _ = decode(Text("2.500 lbf\nnot travel"), Text(""), _m_nargout=2)
    assert not invalid["Valid"]
    try:
        decode(Cell(["bad"]), Text(""), _m_nargout=2)
    except NumericalError as error:
        assert error.identifier == "labkit:mark10:InvalidValue", error
    else:
        raise AssertionError("Cell input must preserve the source-owned protocol error")

print("PASS source-linked Mark-10 sample and settings decoding for text, bytes and invalid inputs")
