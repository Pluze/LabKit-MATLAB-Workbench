"""Exercise source-linked Mark-10 protocol decoding without opening a serial port."""
from pathlib import Path
from tempfile import TemporaryDirectory
from warnings import catch_warnings, simplefilter

import numpy as np

from link_matlab import link
from matlab_values import AnonymousFunction, Cell, NestedFunction, NumericalError, Text

with TemporaryDirectory(prefix="LabKit protocol decoding ") as folder:
    root = Path(folder)
    (root / "decodeProbe.m").write_text("""function [sample, settings] = decodeProbe(sampleInput, settingsInput)
sample = labkit.mark10.decodeSample(sampleInput);
settings = labkit.mark10.decodeSettings(settingsInput);
end
""", encoding="utf-8")
    package = root / "+fixture" / "+service"
    package.mkdir(parents=True)
    (package / "queueToken.m").write_text("function token = queueToken()\ntoken = 17;\nend\n",
                                         encoding="utf-8")
    (root / "qualifiedProbe.m").write_text("""function output = qualifiedProbe()
output = [fixture.service.queueToken localSelection()];
end

function output = localSelection()
fixture = struct("service",struct("queueToken",2));
output = fixture.service.queueToken;
end
""", encoding="utf-8")
    sources = set()
    code, _ = link(["decodeProbe", "qualifiedProbe"], [root], source_files=sources)
    assert {"decodeSample.m", "decodeSettings.m"} <= {path.name for path in sources}
    scope = {}
    exec(code, scope)
    decode = scope["ENTRIES"]["decodeProbe"]
    np.testing.assert_array_equal(scope["ENTRIES"]["qualifiedProbe"](), [17, 2])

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

# Stand and gauge requests share the same live transport across struct copies.
class SyntheticTransport:
    def __init__(self):
        self.commands = []
        self.flushes = 0

    def __deepcopy__(self, memo):
        raise AssertionError("Copying a MATLAB function handle must preserve its transport")

    def write(self, data):
        self.commands.append(data.tobytes())

    def flush(self, *, _m_nargout):
        assert _m_nargout == 0
        self.flushes += 1

    def read_until(self, lines, timeout):
        assert timeout == .3
        payload = b"2.500 lbf\r\n0.125 IN\r\n" if lines == 2 else b"*10\r\n"
        return np.frombuffer(payload, dtype=np.uint8)[:, None]


repository = Path(__file__).resolve().parents[3]
private = repository / "+labkit/+mark10/private"
requests = ("mark10StandRequest", "mark10GaugeRequest")
code, _ = link(requests, [repository], declared_sources={
    name: (private / f"{name}.m", name) for name in requests
})
scope = {}
exec(code, scope)
transport = SyntheticTransport()
connection = {"Type": Text("labkit.mark10.connection"), "Port": Text("synthetic"),
              "Timeout": .3, "SampleCount": 0, "RestoreAutoOutput": Text(""), "LastFailure": {},
              "Transport": {"Write": AnonymousFunction(transport.write, 1),
                            "Flush": NestedFunction(transport.flush, 0),
                            "ReadUntil": AnonymousFunction(transport.read_until, 2),
                            "ReadFor": AnonymousFunction(lambda _: None, 1),
                            "Pause": AnonymousFunction(lambda _: None, 1),
                            "Close": AnonymousFunction(lambda: None, 0),
                            "IsOpen": AnonymousFunction(lambda: True, 0)}}
stand, status, _ = scope["ENTRIES"][requests[0]](connection, Text("n"), 2, True)
gauge, gauge_status = scope["ENTRIES"][requests[1]](connection, Text("?C"))
assert stand.tobytes() == b"2.500 lbf\r\n0.125 IN\r\n" and status == "RESPONSE"
assert gauge.tobytes() == b"*10\r\n" and gauge_status == "ERROR_RESPONSE"
assert transport.commands == [b"n", b"/", b"?C\r", b"\\"]
assert transport.flushes == 4
print("PASS source-linked requests preserve bound transport identity and protocol framing")

with TemporaryDirectory(prefix="LabKit service values ") as folder:
    root = Path(folder)
    (root / "serviceValues.m").write_text("""function result = serviceValues()
counts = [nargin(@(left,right) left+right), nargin(@fixed), nargin(@variable)];
responses = containers.Map("KeyType","char","ValueType","any");
responses("first") = 1;
responses("second") = 2;
alias = responses;
remove(responses,"first");
assert(~isKey(alias,"first"));
before = alias("second");
remove(alias,{"second","missing"});
result = [counts, before, isKey(responses,"second")];
end

function result = fixed(first, second)
result = first + second;
end

function result = variable(first, varargin)
result = first;
end
""", encoding="utf-8")
    code, _ = link(["serviceValues"], [root])
    scope = {}
    exec(code, scope)
    with catch_warnings(record=True) as diagnostics:
        simplefilter("always")
        np.testing.assert_array_equal(scope["ENTRIES"]["serviceValues"](), [2, 2, -2, 2, 0])
    assert [str(item.message) for item in diagnostics] == [
        "The specified key is not present in this container.",
    ]
print("PASS generated callable input counts and aliased response removal")
