"""Exercise RHS waveform preview and both JSON exports in an extracted bundle."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtTest, QtWidgets as W

from apps.rhs_preview.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from rhs_fixture import synthetic_waveforms


app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit RHS deployment ") as directory:
    folder = Path(directory)
    recording = folder / "synthetic.rhs"
    recording.write_bytes(synthetic_waveforms())
    destinations = iter((folder / "protocol.json", folder / "filters.json"))
    notices = []
    document = json.loads(Path("apps/rhs_preview/declaration.json").read_text(encoding="utf-8"))
    window = declared_window(
        document, ENTRIES, picker=lambda _: [str(recording)],
        dialog=lambda *_: Choice(str(next(destinations))), notice=lambda *args: notices.append(args),
    )

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None, name
        button.click()
        assert not window.status.text(), (name, window.status.text(), notices)

    try:
        click("rhsFile_ChooseLabel")
        preview = window.state["session"]["cache"]["preview"]
        np.testing.assert_allclose(np.ravel(preview["timeSec"]), np.arange(256) / 30000,
                                   rtol=0, atol=2e-18)
        np.testing.assert_allclose(np.ravel(preview["values"]), np.repeat([0.585, 0.78], 128),
                                   rtol=0, atol=1e-15)
        editor = window.interactions["previewRange"]
        axis = editor.axis
        axis.resize(720, 480)
        assert axis.plot_view.spec.y_tick_labels == ("Σ1",)

        def pixel(seconds):
            return editor.map_point(editor.area(), (seconds, 1), to_screen=True).toPoint()

        left = C.Qt.MouseButton.LeftButton
        QtTest.QTest.mousePress(axis, left, pos=pixel(.006))
        QtTest.QTest.mouseRelease(axis, left, pos=pixel(.002))
        assert not window.status.text(), window.status.text()
        np.testing.assert_allclose(np.ravel(window.state["session"]["view"]["roiSec"]),
                                   [.002, .006], atol=.00005)
        initial_duration = window.state["session"]["view"]["windowDurationSec"]
        point = C.QPointF(pixel(.003))
        wheel = G.QWheelEvent(point, point, C.QPoint(), C.QPoint(0, 120), C.Qt.MouseButton.NoButton,
                              C.Qt.KeyboardModifier.NoModifier, C.Qt.ScrollPhase.NoScrollPhase, False)
        W.QApplication.sendEvent(axis, wheel)
        assert not window.status.text(), window.status.text()
        assert window.state["session"]["view"]["windowDurationSec"] < initial_duration

        roles = window.findChild(W.QTableWidget, "previewChannelsTable")
        assert roles.rowCount() == 1
        roles.item(0, 1).setText("evoked response")
        roles.item(0, 2).setText("Response A")
        assert not window.status.text(), window.status.text()
        click("saveProtocol")
        protocol = json.loads((folder / "protocol.json").read_text(encoding="utf-8"))
        assert protocol == {
            "schemaVersion": "labkit.rhs.protocol.v1", "protocolId": "rhs_channel_protocol",
            "label": "RHS Channel Protocol",
            "channels": {"roles": {"id": "evokedResponse", "label": "Response A", "nativeName": "Σ1"}},
        }

        click("rhsFolder_ChooseLabel")
        filters = window.findChild(W.QTableWidget, "fileFilterTable")
        assert filters.rowCount() == 1
        filters.item(0, 2).setText("Synthetic note")
        assert not window.status.text(), window.status.text()
        click("saveFilterRecord")
        payload = json.loads((folder / "filters.json").read_text(encoding="utf-8"))
        assert payload["recordings"] == {
            "recordingId": "R001", "filePath": str(recording), "label": "good", "comment": "Synthetic note",
        }
        assert payload["type"] == "rhsFilterRecord" and payload["version"] == 1
    finally:
        window.close()
print("PASS packaged RHS waveform, range, scroll, channel protocol and filter export")
