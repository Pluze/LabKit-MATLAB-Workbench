"""Check the packaged NI-DMM App's no-driver entry path without opening hardware."""
import json
from importlib import import_module
from pathlib import Path
import sys
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QPushButton
from nidmm.errors import DriverNotInstalledError

from declared_runtime import declared_window
from matlab_values import NumericalError
import nidmm_runtime

bundle = Path(sys.argv[1])
manifest = json.loads((bundle / "manifest.json").read_text())
app = manifest["apps"]["ni_dmm_recorder"]
assert {"nidmm", "mat-objects"} <= set(app["dependencyGroups"])
assert {f"+labkit/+nidmm/private/{name}.m" for name in
        ("niDmmAvailability", "niDmmDiscovery", "openNiDmmBackend")} <= app["sdkSourceSha256"].keys()
assert {"nidmm", "nisyscfg"} <= manifest["dependencies"].keys()
assert (bundle / "LICENSES/nidmm/MIT.txt").is_file()
definition = json.loads((bundle / app["declaration"]).read_text())
entries = import_module(app["module"]).ENTRIES
application = QApplication([])

# Exercise the real platform check without inspecting a local driver on Windows.
if not nidmm_runtime.windows_x64():
    native = nidmm_runtime.availability()
    assert native["Status"] == "unsupported_platform" and not native["Available"], native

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
