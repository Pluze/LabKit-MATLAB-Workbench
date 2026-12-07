"""Exercise packaged NI-DMM diagnostics and acquisition against a synthetic vendor session."""
import argparse
import csv
from contextlib import nullcontext
from datetime import timedelta
import json
from importlib import import_module
from itertools import chain, repeat
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock, patch

import nidmm
import numpy as np
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton, QWidget
from nidmm.errors import DriverNotInstalledError

from callback_runtime import Choice
from declared_runtime import declared_window
from mat_archive import load_mat
from matlab_values import NumericalError
import nidmm_runtime

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("bundle", type=Path)
parser.add_argument("--expect-windows-no-driver", action="store_true")
args = parser.parse_args()
bundle = args.bundle
manifest = json.loads((bundle / "manifest.json").read_text())
app = manifest["apps"]["ni_dmm_recorder"]
assert {"nidmm", "mat-objects"} <= set(app["dependencyGroups"])
assert {f"+labkit/+nidmm/private/{name}.m" for name in
        ("niDmmAvailability", "niDmmDiscovery", "openNiDmmBackend")} <= app["sdkSourceSha256"].keys()
assert {"nidmm", "nisyscfg"} <= manifest["dependencies"].keys()
assert (bundle / "app/LICENSES/nidmm/MIT.txt").is_file()
definition = json.loads((bundle / app["declaration"]).read_text())
entries = import_module(app["module"]).ENTRIES
application = QApplication([])

# Exercise the real platform check without inspecting a local driver on Windows.
if not nidmm_runtime.windows_x64():
    native = nidmm_runtime.availability()
    assert native["Status"] == "unsupported_platform" and not native["Available"], native

if args.expect_windows_no_driver:
    assert nidmm_runtime.windows_x64(), "The native missing-driver check requires Windows x64"
    native = nidmm_runtime.availability()
    assert native["Status"] == "driver_missing" and not native["Available"], native
    window = declared_window(definition, entries)
    try:
        connection = window.state["session"]["connection"]
        assert connection["lastFailure"] == "driver_missing" and not connection["connected"]
        assert not window.findChild(QPushButton, "connectDevice").isEnabled()
    finally:
        window.close()
    print("PASS Windows x64 native NI-DMM missing-driver path")

for windows, expected in ((False, "unsupported_platform"), (True, "driver_missing")):
    with (patch.object(nidmm_runtime, "windows_x64", return_value=windows),
          patch.object(nidmm_runtime, "load_dmm", side_effect=DriverNotInstalledError) as load):
        window = declared_window(definition, entries)
        try:
            connection = window.state["session"]["connection"]
            assert connection["lastFailure"] == expected and not connection["connected"]
            assert not window.findChild(QPushButton, "connectDevice").isEnabled()
            assert load.called == windows
        finally:
            window.close()

with (patch.object(nidmm_runtime, "windows_x64", return_value=True),
      patch.object(nidmm_runtime, "load_dmm", side_effect=AttributeError("missing C symbol"))):
    try:
        nidmm_runtime.open_backend("SyntheticDmm")
    except NumericalError as error:
        assert error.identifier == "labkit:nidmm:DriverIncompatible"
    else:
        raise AssertionError("An incompatible driver allowed a connection")

print("PASS packaged NI-DMM startup and unsupported, missing, and incompatible driver diagnostics")


def verify_recording(output):
    # The vendor returns signed voltages in order, split across two buffer drains.
    # Dropping, reordering or rescaling samples must change the CSV below.
    voltages = [-0.25, 0.125, 0.75]
    instrument = Mock(
        instrument_model="Synthetic DMM", specific_driver_revision="1.0",
        auto_range_value=1.0, lock=lambda: nullcontext(),
    )
    instrument._interpreter.get_session_handle.return_value = 7
    ready = SimpleNamespace(name="ACQUISITION_IN_PROGRESS")
    instrument.read_status.side_effect = chain(((2, ready), (1, ready)), repeat((0, ready)))
    instrument.fetch_multi_point.side_effect = [voltages[:2], voltages[2:]]
    device = SimpleNamespace(
        number_of_experts=1, expert_name=["nidmmscx"], expert_user_alias=["SyntheticDmm"],
        product_name="Synthetic DMM", connects_to_bus_type=SimpleNamespace(name="USB"),
    )
    discovery = SimpleNamespace(find_hardware=lambda **_: [device])

    def measurement_period(handle, seconds):
        assert handle == 7
        seconds._obj.value = 0.01
        return 0

    notices = []
    with (patch.object(nidmm_runtime, "windows_x64", return_value=True),
          patch.object(nidmm_runtime, "load_dmm", return_value=(nidmm, measurement_period)),
          patch("nidmm.Session", return_value=instrument) as open_session,
          patch("nisyscfg.Session", return_value=nullcontext(discovery))):
        window = declared_window(
            definition, entries, dialog=lambda *_: Choice(str(output)),
            notice=lambda *notice: notices.append(notice),
        )

        def click(name):
            button = window.findChild(QPushButton, name)
            assert button.isEnabled(), (name, window.state, notices)
            button.click()

        try:
            click("connectDevice")
            open_session.assert_called_once_with("SyntheticDmm", id_query=True, reset_device=False)
            mode = window.findChild(QWidget, "measurementMode").findChild(QComboBox)
            mode.setCurrentText("DC Voltage")
            assert mode.currentText() == "DC Voltage"
            mode.textActivated.emit("DC Voltage")
            click("startRecording")
            assert window.state["session"]["acquisition"]["recording"], notices
            deadline = monotonic() + 3
            while window.state["session"]["acquisition"]["validCount"] < len(voltages) and monotonic() < deadline:
                application.processEvents()
                sleep(0.005)
            click("stopRecording")
            acquisition = window.state["session"]["acquisition"]
            assert not acquisition["recording"] and acquisition["validCount"] == len(voltages), acquisition
            assert instrument.abort.called
            click("exportRecording")
            with output.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            assert [float(row["Measurement"]) for row in rows] == voltages, rows
            assert all(row["Unit"] == "V" and row["Mode"] == "dc_voltage" and row["TimestampUTC"] for row in rows), rows
            elapsed = [float(row["Elapsed_s"]) for row in rows]
            instrument.configure_multi_point.assert_called_once_with(
                1, 10_000_000, nidmm.SampleTrigger.INTERVAL, timedelta(seconds=1 / 30),
            )
            # Duration sent to the vendor has microsecond precision. The App
            # timestamps samples using the requested interval and measured aperture.
            np.testing.assert_allclose(elapsed, [0.01, 0.01 + 1 / 30, 0.01 + 2 / 30], rtol=0, atol=1e-9)
            recording = load_mat(str(output.with_suffix(".mat")), "recording")["recording"]
            np.testing.assert_array_equal(np.asarray(recording["Measurement"]).ravel(), voltages)
            assert not notices, notices
        finally:
            window.close()
        instrument.close.assert_called_once_with()


with TemporaryDirectory(prefix="LabKit packaged NI-DMM ") as folder:
    verify_recording(Path(folder) / "recording.csv")
print("PASS packaged NI-DMM buffered acquisition, CSV and MAT export, and device cleanup")
