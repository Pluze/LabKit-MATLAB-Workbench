"""Compare the extracted app with a native synthetic workflow fixture."""
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

from PySide6 import QtWidgets as W

from compiled_nerve_response_analysis import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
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


fixtures = Path(sys.argv[1]).resolve()
expected = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
files = {"sessionFile": fixtures / "filter_record.json", "protocolFile": fixtures / "protocol.json"}
app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit nerve export ") as folder:
    notices = []
    window = declared_window(
        json.loads(Path("nerve_response_analysis.json").read_text()), ENTRIES,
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
        counts = tuple(len(expected[key]) if isinstance(expected[key], list) else 1
                       for key in ("events", "trains", "metrics", "issues"))
        assert view.spec.paint_order[0].y == counts
        mode = window.controls["preview"]
        mode.setCurrentText("Issues")
        mode.textActivated.emit("Issues")
        assert window.state["session"]["view"]["previewMode"] == "Issues"
        assert window.findChild(Axis, "main").plot_view.spec.title == "Analysis Issues"
        click("exportAnalysis")
        output = Path(folder) / "nerve_response_analysis.json"
        compare(json.loads(output.read_text(encoding="utf-8")), expected)
        click("clearOutputFolder")
        assert window.state["session"]["workflow"]["outputFolder"] == ""
        click("resetWorkflow")
        assert not window.state["session"]["cache"]["analysis"].size
        assert output.is_file() and not notices
    finally:
        window.close()
print("PASS packaged nerve response analysis, mode switch, native JSON parity and reset")
