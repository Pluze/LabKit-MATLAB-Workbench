"""Drive the packaged Mark-10 App using an anonymous POSIX serial peer."""
from pathlib import Path
from select import select
from threading import Thread, Event
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import Mock, patch
import csv
import json
import os
import pty
import runpy
import sys

import numpy as np
from serial import Serial, SerialException
from serial.tools.list_ports_common import ListPortInfo
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QListWidget, QPushButton, QTabWidget
from callback_runtime import Choice
from declared_runtime import declared_window
from workbench import Axis

os.environ["LABKIT_GUI_TEST_MODE"] = "hidden"
application = QApplication([])

def run_worker(device, root, output):
    document = json.loads((root / "apps/mark10_monitor/declaration.json").read_text())
    app_entries = runpy.run_path(str(root / "apps/mark10_monitor/compiled.py"))["ENTRIES"]
    notices = []
    window = declared_window(document, app_entries, dialog=lambda *_: Choice(str(output)),
                             notice=lambda *args: notices.append(args))
    def connection():
        return window.state["session"]["connection"]
    def acquisition():
        return window.state["session"]["acquisition"]
    def click(name):
        button = window.findChild(QPushButton, name)
        assert button and button.isEnabled(), (name, window.status.text(), notices)
        button.click()
    def pump(seconds):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            application.processEvents()
            sleep(.005)
    try:
        combo = window.controls["serialPort"]
        assert combo.findText(device) >= 0
        combo.textActivated.emit(device)
        click("connectDevice")
        assert connection()["connected"], (connection(), window.status.text(), notices)
        click("startMonitoring")
        assert acquisition()["monitoring"], (window.status.text(), notices)
        pump(.95)
        click("stopMonitoring")
        assert not acquisition()["monitoring"] and acquisition()["retainedValidCount"] >= 3, (acquisition(), window.status.text(), notices)
        np.testing.assert_allclose(acquisition()["plotForce_N"][-1], 11.12055403815125, rtol=0, atol=1e-12)
        np.testing.assert_allclose(acquisition()["plotTravel_mm"][-1], 3.175, rtol=0, atol=1e-12)
        print("retained", acquisition()["retainedValidCount"], "samples", flush=True)
        click("exportRecording")
        assert output.is_file() and output.with_suffix(".log").is_file()
        with output.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == acquisition()["retainedValidCount"] and all(row["TimestampUTC"] for row in rows)
        np.testing.assert_allclose([float(row["Force_N"]) for row in rows], 11.12055403815125, rtol=0, atol=1e-12)
        np.testing.assert_allclose([float(row["Travel_mm"]) for row in rows], 3.175, rtol=0, atol=1e-12)
        log = output.with_suffix(".log").read_text().splitlines()
        assert log[5] == "Reading\tLoad\tTravel\tTime" and len(log[6:]) == len(rows)
        assert output.with_suffix(".mat").is_file(), window.status.text()
        print(f"PASS {len(rows)} streamed samples preserved in CSV, MESUR LOG and MAT")
        try:
            Serial(device, exclusive=True).close()
        except SerialException:
            pass
        else:
            raise AssertionError("The live worker did not hold the port exclusively")
        click("disconnectDevice")
        assert not connection()["connected"]
        with Serial(device, exclusive=True):
            pass
        playback_window = declared_window(
            document, app_entries, dialog=lambda *_: Choice(str(output.with_suffix(".mat"))),
            notice=lambda *args: notices.append(args))
        try:
            playback_window.findChild(QPushButton, "openRecording").click()
            state = playback_window.state["session"]["playback"]
            assert state["loaded"] and state["cursor"] == len(rows), playback_window.status.text()
            playback_window.findChild(QPushButton, "playRecording").click()
            state = playback_window.state["session"]["playback"]
            assert state["playing"] and state["cursor"] == 0, state
            # The App targets about ten seconds at fixed spacing, plus event-loop latency.
            deadline = monotonic() + 30
            while state["playing"] and monotonic() < deadline:
                application.processEvents()
                sleep(.005)
                state = playback_window.state["session"]["playback"]
            assert state["cursor"] == len(rows) and not state["playing"], (state, playback_window.status.text())
            print("PASS same MAT recording reopens and runs through original workbench playback")
            diagnostic = playback_window.findChild(QPushButton, "openAnalysisDiagnostics")
            assert diagnostic.isEnabled()
            diagnostic.click()
            request, dialog = playback_window.auxiliary_plots["diagnosticPlot"]
            assert request == 1 and not dialog.isVisible()
            assert "Analysis Diagnostics" in dialog.windowTitle()
            axes = dialog.findChildren(Axis)
            assert len(axes) == 2 and all(axis.plot_view is not None for axis in axes)
            dialog.reject()
            assert playback_window.auxiliary_plots["diagnosticPlot"] == (1, None)
            playback_window.findChild(QPushButton, "resetRecording").click()
            assert playback_window.auxiliary_plots["diagnosticPlot"] == (1, None)
            diagnostic.click()
            request, reopened = playback_window.auxiliary_plots["diagnosticPlot"]
            assert request == 2 and reopened is not dialog and not reopened.isVisible()
            print("PASS packaged Mark-10 diagnostics open, stay closed through a refresh and reopen on request")
            workspace = next(tabs for tabs in playback_window.findChildren(QTabWidget)
                             if tabs is not playback_window.pages)
            current = workspace.currentIndex()
            clipboard = Mock()
            with patch.object(QApplication, "clipboard", return_value=clipboard):
                playback_window.copy_plots()
                assert not clipboard.setImage.call_args.args[0].isNull()
                chooser = playback_window.copy_selected_plots()
                assert not chooser.isVisible()
                choices = chooser.findChild(QListWidget)
                assert choices.count() > 2
                for index in range(choices.count()):
                    choices.item(index).setSelected(index in (0, choices.count() - 1))
                buttons = chooser.findChild(QDialogButtonBox)
                buttons.button(QDialogButtonBox.StandardButton.Ok).click()
                image = clipboard.setImage.call_args.args[0]
                assert image.width() == round(1000 * 150 / 96)
                assert image.height() == round(350 * 150 / 96)
            assert workspace.currentIndex() == current
            print("PASS packaged Mark-10 renders current and cross-page plot selection to the clipboard canvas")
        finally:
            playback_window.close()
        assert not notices, notices
    finally:
        window.close()

def simulate(bundle, output):
    master, slave = pty.openpty()
    # Darwin can report PTY readiness even after the slave flushes the data.
    # The simulated peer must be able to observe stop without a blocking read.
    os.set_blocking(master, False)
    device_name = os.ttyname(slave)
    stop = Event()
    errors, received = [], []
    def peer():
        line = bytearray()
        gauge = False
        automatic = b"AOUT25"
        try:
            while not stop.is_set():
                readable, _, _ = select([master], [], [], .05)
                if not readable:
                    continue
                try:
                    chunk = os.read(master, 4096)
                except BlockingIOError:
                    continue
                if not chunk:
                    break
                for byte in chunk:
                    char = bytes((byte,))
                    if char == b"/":
                        gauge = True
                        received.append(char)
                        continue
                    if char == b"\\":
                        gauge = False
                        received.append(char)
                        continue
                    if gauge and char != b"\r":
                        line.extend(char)
                        continue
                    command = bytes(line) if gauge else char
                    line.clear()
                    received.append(command)
                    if command in (b"AOUT0", b"AOUT25"):
                        automatic = command
                    reply = {
                        b"LIST": b"V1.00;N;CUR;FLTC3;FLTP1;" + automatic + b";AOFF5;FULL;IPOL1;OPOL0;B0\r\n",
                        b"RN": b"FixtureGauge\r\n", b"RM": b"FixtureModel\r\n",
                        b"RV": b"FixtureVersion\r\n", b"RS": b"FixtureSerial\r\n",
                        b"n": b"2.500 lbf\r\n0.125 IN\r\n", b"x": b"0.125 IN\r\n", b"p": b"S\r\n",
                    }.get(command)
                    if reply:
                        os.write(master, reply)
        except BaseException as error:
            errors.append(error)

    thread = Thread(target=peer, daemon=True)
    thread.start()
    try:
        with patch("serial.tools.list_ports.comports", return_value=[ListPortInfo(device_name)]):
            run_worker(device_name, bundle, output)
        assert received.count(b"AOUT25") == 1, received
    finally:
        stop.set()
        thread.join(timeout=.5)
        os.close(master)
        os.close(slave)
    assert not thread.is_alive() and not errors, errors

with TemporaryDirectory(prefix="LabKit packaged serial ") as folder:
    simulate(Path(sys.argv[1]) / "app", Path(folder) / "recording.csv")
print("PASS packaged Mark-10 serial workflow")
