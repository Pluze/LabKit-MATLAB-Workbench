"""Compare the extracted app with a native synthetic workflow fixture."""
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

from PySide6 import QtWidgets as W

from apps.nerve_response_analysis.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from rhs_fixture import synthetic_response_record
from workbench import Axis


def compare(value, expected, path=()):
    if isinstance(expected, dict):
        assert isinstance(value, dict) and value.keys() == expected.keys(), path
        for key in expected:
            compare(value[key], expected[key], (*path, key))
    elif isinstance(expected, list):
        assert isinstance(value, list) and len(value) == len(expected), path
        for index, (actual, reference) in enumerate(zip(value, expected, strict=True)):
            compare(actual, reference, (*path, index))
    elif type(expected) in (float, int):
        assert type(value) in (float, int) and isclose(value, expected, rel_tol=1e-12, abs_tol=1e-15), (
            path, value, expected)
    else:
        assert type(value) is type(expected) and value == expected, (path, value, expected)


def create_fixture(folder):
    channels = ("PrimaryChannel", "ReferenceChannel", "ReturnChannel", "AuxChannel")
    recordings = []
    for index, (pulses, blocks) in enumerate((((210, 980, 1710), 18), ((300, 1280), 16)), 1):
        path = folder / f"recording_{index:03}.rhs"
        path.write_bytes(synthetic_response_record(channels, pulses, blocks))
        recordings.append(dict(recordingId=f"R{index:03}", filePath=str(path), label="good",
                               qcFlag="accepted", keep=True))
    filter_record = dict(type="rhsFilterRecord", version=1, rootFolder=str(folder), recordings=recordings)
    roles = [dict(id=identifier, label=label, nativeName=channel)
             for identifier, label, channel in (("reference", "Reference", channels[1]),
                                               ("cp_positive", "CP+", channels[0]),
                                               ("cp_negative", "CP-", channels[2]))]
    protocol = dict(schemaVersion="labkit.rhs.protocol.v1", protocolId="debug_nerve_response_protocol",
                    label="Debug Nerve Response Protocol",
                    channels=dict(roles=roles, pairs=dict(id="cp_diff", label="CP", positive="cp_positive",
                                                         negative="cp_negative", mode="positive-minus-negative")))
    for name, value in (("filter_record.json", filter_record), ("protocol.json", protocol)):
        (folder / name).write_text(json.dumps(value), encoding="utf-8")


app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit nerve export ") as folder:
    root = Path(folder)
    if len(sys.argv) in (3, 4):
        fixtures = Path(sys.argv[1]).resolve()
        expected = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    else:
        fixtures = root
        create_fixture(fixtures)
        expected = None
    files = {"sessionFile": fixtures / "filter_record.json", "protocolFile": fixtures / "protocol.json"}
    notices = []
    window = declared_window(
        json.loads(Path("apps/nerve_response_analysis/declaration.json").read_text()), ENTRIES,
        picker=lambda kind: [str(files[kind])], notice=lambda *args: notices.append(args),
        dialog=lambda *_: Choice(folder),
    )

    def click(control):
        window.findChild(W.QPushButton, control).click()
        assert not window.status.text(), (control, window.status.text())

    try:
        for control in ("sessionFile_ChooseLabel", "protocolFile_ChooseLabel", "chooseOutputFolder", "runAnalysis"):
            click(control)
        session = window.state["session"]
        assert session["cache"]["plotViewRevision"] == 1
        view = window.findChild(Axis, "main").plot_view
        assert view.spec.paint_order[0].y == (5, 2, 0, 2)
        mode = window.controls["preview"]
        mode.setCurrentText("Issues")
        mode.textActivated.emit("Issues")
        assert window.state["session"]["view"]["previewMode"] == "Issues"
        assert window.findChild(Axis, "main").plot_view.spec.title == "Analysis Issues"
        click("exportAnalysis")
        output = Path(folder) / "nerve_response_analysis.json"
        report = json.loads(output.read_text(encoding="utf-8"))
        assert report["recordingCount"] == report["analyzedCount"] == 2
        assert [event["sampleIndex"] for event in report["events"]] == [211, 981, 1711, 301, 1281]
        for event in report["events"]:
            assert isclose(event["rawTimeSec"], (event["sampleIndex"] - 1) / 30000, abs_tol=1e-15)
            assert event["source"] == "rhs_stim_current"
        assert [train["pulseCount"] for train in report["trains"]] == [3, 2]
        assert not report["metrics"] and len(report["issues"]) == 2
        assert all(issue["severity"] == "warning" for issue in report["issues"])
        if expected is not None:
            compare(report, expected)
            print("PASS complete packaged nerve-response JSON against MATLAB")
        protocol = json.loads(files["protocolFile"].read_text(encoding="utf-8"))
        for role in protocol["channels"]["roles"]:
            role["match"] = {"anyNativeName": [role["nativeName"]]}
        files["protocolFile"] = root / "protocol-paired.json"
        files["protocolFile"].write_text(json.dumps(protocol), encoding="utf-8")
        click("protocolFile_ChooseLabel")
        click("chooseOutputFolder")
        click("runAnalysis")
        click("exportAnalysis")
        paired = json.loads(output.read_text(encoding="utf-8"))
        assert not paired["issues"], (paired["issues"], paired["protocolSnapshot"])
        metrics = paired["metrics"]
        assert len(metrics) == 5 and all(item["status"] == "ok" and item["pairId"] == "cp_diff"
                                         for item in metrics)
        assert isclose(metrics[0]["peakToPeak"], 44.37672048275702, rel_tol=1e-12)
        assert isclose(metrics[0]["latencySec"], .005433333333333333, abs_tol=1e-15)
        if len(sys.argv) == 4:
            compare(paired, json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")))
            print("PASS complete packaged paired metric JSON against MATLAB")
        click("clearOutputFolder")
        assert window.state["session"]["workflow"]["outputFolder"] == ""
        click("resetWorkflow")
        assert not window.state["session"]["cache"]["analysis"].size
        assert output.is_file() and not notices
    finally:
        window.close()
print("PASS packaged nerve response analysis, mode switch, event and metric export, diagnostics and reset")
