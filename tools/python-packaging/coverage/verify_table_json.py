"""Exercise the compiled table-to-JSON writer with Unicode data."""
from datetime import UTC, datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from link_matlab import link
from matlab_subset import NumericalError, StructVector, Table, Text, is_datetime, is_missing, json_decode, matlab_shape, numel
from sdk_links import source_record

repository = Path(__file__).resolve().parents[3]
entry = "nerve_response_analysis.resultFiles.writeAnalysisJson"
session_entry = "nerve_response_analysis.createSession"
code, _ = link([entry, session_entry], [repository / "apps/neurophysiology/nerve_response_analysis"])
scope = {}
exec(code, scope)
with TemporaryDirectory(prefix="LabKit JSON ") as directory:
    target = Path(directory) / "analysis.json"
    events = Table(sampleIndex=np.array([1, 2]), source=np.array(["Ω", "β"]))
    payload = dict(events=events, trains=Table(), metrics=Table(), issues=Table())
    assert scope["ENTRIES"][entry](payload, str(target)) == str(target)
    assert json.loads(target.read_text(encoding="utf-8")) == {
        "events": [{"sampleIndex": 1, "source": "Ω"}, {"sampleIndex": 2, "source": "β"}],
        "trains": [], "metrics": [], "issues": [], "exportedBy": "labkit_NerveResponseAnalysis_app",
    }
    filter_path, protocol_path = Path(directory) / "filter.json", Path(directory) / "protocol.json"
    filter_path.write_text(json.dumps({"recordings": [{"recordingId": "one"}, {"recordingId": "two"}]}))
    protocol_path.write_text(json.dumps({"schemaVersion": "labkit.rhs.protocol.v1", "frequencies": [1, None, 3]}))
    sources = StructVector([source_record(Text("filter"), Text("filterRecord"), str(filter_path)),
                            source_record(Text("protocol"), Text("protocol"), str(protocol_path))])
    assert all(type(value) is Text for record in sources for value in record.values())
    create = scope["ENTRIES"][session_entry]
    project = {"inputs": {"sources": sources}}
    session = create(project, None)
    assert session["view"]["previewMode"] == "Counts"
    folder = Path(session["workflow"]["outputFolder"])
    assert folder == Path(directory) / "nerve_response_analysis" and folder.is_dir()
    assert create(project, None)["workflow"]["outputFolder"] == str(folder)
    recordings = session["cache"]["filterRecord"]["recordings"]
    assert matlab_shape(recordings) == (2, 1) and [record["recordingId"] for record in recordings] == ["one", "two"]
    np.testing.assert_equal(session["cache"]["protocol"]["frequencies"], [[1], [np.nan], [3]])
    protocol_path.write_text("{")
    try:
        create(project, None)
    except NumericalError:
        pass
    else:
        raise AssertionError("Malformed optional JSON was accepted")

matrix = json_decode("[[1,2,3],[4,5,6]]")
np.testing.assert_array_equal(matrix, [[1, 2, 3], [4, 5, 6]])
mixed = json_decode('[true,null,"name"]')
assert mixed.shape == (3, 1) and mixed[0] is True and mixed[1].shape == (0, 0) and type(mixed[2]) is str
with TemporaryDirectory(prefix="LabKit table order ") as folder:
    source = Path(folder) / "orderProbe.m"
    source.write_text(
        "function [T,peak,idx] = orderProbe(T)\n"
        "T = movevars(T,[\"D\",\"B\"],\"Before\",1);\n"
        "T = T([true;false],[\"D\",\"A\"]);\n"
        "peak = zeros(2,1);\n"
        "[peak(2),idx] = max([1 4 2]);\n"
        "end\n"
    )
    code, _ = link(["orderProbe"], [source.parent])
    exec(code, scope)
table = Table((name, np.array([column, column + 10])) for column, name in enumerate("ABCD", 1))
ordered, peaks, index = scope["ENTRIES"]["orderProbe"](table)
assert tuple(ordered) == ("D", "A") and ordered["D"].tolist() == [4] and ordered["A"].tolist() == [1]
assert peaks.tolist() == [[0], [4]] and index == 2 and tuple(table) == tuple("ABCD")
print("PASS compiled JSON workflows, table selection and indexed multi-output assignment")

entry = "gait_analysis.analysisRun.emptyResult"
code, _ = link([entry], [repository / "apps/gait/gait_analysis"])
exec(code, scope)
summary = scope["ENTRIES"][entry]()["summaryTable"]
assert tuple(summary) == ("Metric", "Value")
assert all(column.shape == (0,) and column.dtype.kind == "U"
           for column in summary.values())

with TemporaryDirectory(prefix="LabKit datetime JSON ") as folder:
    source = Path(folder) / "dateProbe.m"
    source.write_text(
        'function [encoded,local,plain] = dateProbe()\n'
        'utc = datetime("now","TimeZone","UTC");\n'
        'formatted = datetime("now",Format="yyyyMMdd_HHmmss",TimeZone="UTC");\n'
        'encoded = jsonencode(struct("stamp",utc,"display",string(formatted),'
        '"formatted",formatted,"valid",isdatetime(utc) && ~ismissing(utc)));\n'
        'local = datetime("now",TimeZone="local");\n'
        'plain = datetime("now");\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["dateProbe"], [source.parent])
    exec(code, scope)
    instant = datetime(2025, 2, 3, 4, 5, 6, tzinfo=UTC)
    with patch("matlab_subset.datetime") as clock:
        clock.now.return_value = instant
        encoded, local, plain = scope["ENTRIES"]["dateProbe"](_m_nargout=3)
    expected_display = instant.strftime("%Y%m%d_%H%M%S")
    assert json.loads(encoded) == {
        "stamp": "03-Feb-2025 04:05:06", "display": expected_display,
        "formatted": expected_display, "valid": True,
    }
    assert local.value == instant.astimezone() and local.value.tzinfo is not None
    assert plain.value == instant.astimezone().replace(tzinfo=None)
print("PASS compiled datetime now, zone semantics and native JSON display strings")

with TemporaryDirectory(prefix="LabKit NaT ") as folder:
    source = Path(folder) / "natProbe.m"
    source.write_text(
        'function [empty,scalar,mask,encoded,text] = natProbe()\n'
        'empty = NaT(0,1,"TimeZone","UTC");\n'
        'scalar = NaT(1,TimeZone="UTC");\n'
        'mask = missingColumn(NaT(2,1));\n'
        'encoded = jsonencode(scalar);\n'
        'text = string(scalar);\nend\n'
        'function mask = missingColumn(value)\n'
        'assert(~isscalar(value));\nmask = isnat(value);\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["natProbe"], [source.parent])
    exec(code, scope)
    empty, scalar, mask, encoded, text = scope["ENTRIES"]["natProbe"](_m_nargout=5)
    assert is_datetime(empty) and matlab_shape(empty) == (0, 1) and numel(empty) == 0
    assert scalar.zone == "UTC" and is_missing(scalar)
    assert mask.shape == (2, 1) and mask.all()
    assert encoded == "null" and text is None
print("PASS compiled NaT constructor, missing masks, string and scalar JSON")

with TemporaryDirectory(prefix="LabKit structure field order ") as folder:
    source = Path(folder) / "orderFieldsProbe.m"
    source.write_text(
        'function [out,p,defaultOrder] = orderFieldsProbe(value,selector)\n'
        '[out,p] = orderfields(value,selector);\n'
        'defaultOrder = orderfields(value);\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["orderFieldsProbe"], [source.parent])
    exec(code, scope)
    order_fields = scope["ENTRIES"]["orderFieldsProbe"]
    record = {"z": np.array([3, 4]), "beta": 2, "Alpha": 1}
    for selector, fields, permutation in (
        ({"beta": 0, "Alpha": 0, "z": 0}, ("beta", "Alpha", "z"), [2, 3, 1]),
        (np.array([["Alpha"], ["z"], ["beta"]]), ("Alpha", "z", "beta"), [3, 1, 2]),
        (np.array([[3], [2], [1]]), ("Alpha", "beta", "z"), [3, 2, 1]),
    ):
        out, indices, default = order_fields(record, selector, _m_nargout=3)
        assert tuple(out) == fields and tuple(default) == ("Alpha", "beta", "z")
        np.testing.assert_array_equal(indices, np.asarray(permutation)[:, None])
        out["z"][0] = 99
        assert record["z"][0] == 3
    for records in ([], [record, record]):
        original = StructVector(records, fields=tuple(record), column=True)
        out, _, _ = order_fields(original, [3, 2, 1], _m_nargout=3)
        assert len(out) == len(original) and out.column and out.fields == ("Alpha", "beta", "z")
    for selector, identifier in (({"z": 0}, "MATLAB:orderfields:StructFieldMismatch"),
                                 ([1, 1, 2], "MATLAB:DuplicateFieldName"),
                                 ([1, 2], "MATLAB:orderfields:InvalidPermLength")):
        try:
            order_fields(record, selector, _m_nargout=3)
        except NumericalError as error:
            assert error.identifier == identifier
        else:
            raise AssertionError("Accepted an invalid field order")
print("PASS compiled orderfields preserves structure shape, values and native permutation diagnostics")
