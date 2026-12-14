"""Exercise the source-linked ECG ROI MAT export with the locked object writer."""
import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from matio import load_from_mat
import numpy as np

from link_matlab import link, runtime_requirements
from matlab_datetime import DateTimeColumn
from mat_archive import load_mat, save_mat
from matlab_subset import CallbackContext, Choice, datetime_now, not_a_time
from matlab_values import Text

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, help="keep the exported file for MATLAB validation")
args = parser.parse_args()
root = Path(__file__).resolve().parents[3] / "apps/wearable/ecg_print"
symbol = "ecg_print.resultFiles.exportAnalysisRegionFile"
source = root / "+ecg_print/+resultFiles/exportAnalysisRegionFile.m"
targets = set()
code, _ = link([symbol], [root], declared_sources={symbol: (source, source.stem)},
               context_roles={symbol: 1}, target_references=targets)
assert runtime_requirements(targets) == (
    {"callback_runtime.py", "file_paths_runtime.py", "mat_archive.py", "mat_objects.py"},
    ["mat", "mat-objects"],
)
scope = {}
exec(code, scope)

time = np.array([0, .00100000005, .002, .003, .004])[:, None]
voltage = np.arange(1., 6.)[:, None]
signal = {"time": time, "values": voltage, "fs": 1000, "displayName": "ECG",
          "unit": "mV", "metadata": {"sourceStartSeconds": 5}}
filtered = {**signal, "values": voltage / 2}
cache = {"signal": signal, "workingSignal": signal, "filteredSignal": filtered, "events": {"index": 3}}
with TemporaryDirectory(prefix="LabKit ECG ROI ") as folder:
    output = args.output or Path(folder) / "analysis region.mat"
    alerts, logs = [], []
    context = CallbackContext(alert=lambda *values: alerts.append(values), inform=lambda *_: None,
                              log=lambda *values: logs.append(values), dialog=lambda *_: Choice(str(output)))
    scope["ENTRIES"][symbol]({"session": {"cache": cache}}, context)
    assert not alerts, alerts
    assert logs[-1][1] == "ecg_print.resultfiles.exportanalysisregionfile.completed"
    variable = "event.variable.pressed"
    callback = source.with_name("exportAnalysisRegionWorkspace.m")
    destination = output.with_name(output.stem + "-variable.mat")
    context.dialog = lambda *_: Choice(str(destination))
    code, _ = link([variable], [root], declared_sources={variable: (callback, callback.stem)},
                   context_roles={variable: -1})
    exec(code, scope)
    scope["ENTRIES"][variable]({"session": {"cache": cache}}, context)
    assert not alerts and destination.is_file()
    assert logs[-1][1] == "ecg_print.resultfiles.exportanalysisregionworkspace.completed"
    region = load_from_mat(output, add_table_attrs=True)["ecgAnalysisRegion"]
    assert list(region) == ["SourceTimeSeconds", "RawSignal", "FilteredSignal", "DetectedPeak"]
    assert region.index.name == "AnalysisTime"
    np.testing.assert_array_equal(region["SourceTimeSeconds"], 5 + time.ravel())
    np.testing.assert_array_equal(region["RawSignal"], voltage.ravel())
    np.testing.assert_array_equal(region["FilteredSignal"], voltage.ravel() / 2)
    np.testing.assert_array_equal(region["DetectedPeak"], np.array([False, False, True, False, False]))
    assert region["DetectedPeak"].dtype == np.dtype(bool)
    assert region.attrs["varUnits"] == ["s", "mV", "mV", ""]
    assert region.attrs["Description"] == "Samples from the most recent ECG Print analysis region"
    userdata = region.attrs["UserData"][0, 0]
    assert userdata["Channel"].item() == "ECG" and userdata["SignalUnit"].item() == "mV"
    assert userdata["SampleRateHz"].item() == 1000
    np.testing.assert_array_equal(userdata["RequestedSourceTimeRangeSeconds"].ravel(), [5, 5.004])
print("PASS compiled ECG ROI timetable file, typed columns and metadata")

with TemporaryDirectory(prefix="LabKit timestamp archive ") as folder:
    path = Path(folder) / "recording.mat"
    stamps = DateTimeColumn((
        datetime(2025, 1, 1, microsecond=125123, tzinfo=UTC), None,
        datetime(2025, 1, 1, 0, 0, 1, 375901, tzinfo=UTC),
    ), "UTC", "dd-MMM-uuuu HH:mm:ss")
    save_mat(str(path), {"recording": {"TimestampUTC": stamps, "Mode": Text("fixture")}})
    raw = load_from_mat(path, raw_data=True)["recording"]["TimestampUTC"][0, 0]
    assert raw.classname == "datetime" and raw.type_system == "MCOS"
    properties = raw.properties
    assert properties["tz"].item() == "UTC" and properties["fmt"].item() == stamps.format
    data = properties["data"]
    assert data.shape == (3, 1) and np.isnan(data[1, 0])
    decoded = load_mat(str(path), "recording")["recording"]
    assert decoded == {"TimestampUTC": stamps, "Mode": Text("fixture")}
    epoch_ms = 1735689600000
    np.testing.assert_allclose((data[[0, 2], 0].real - epoch_ms) + data[[0, 2], 0].imag,
                               [125.123, 1375.901], rtol=0, atol=1e-9)
print("PASS MAT recording struct preserves datetime class, UTC, NaT and submillisecond samples")

with TemporaryDirectory(prefix="LabKit zoned timestamps ") as folder:
    path = Path(folder) / "zoned.mat"
    name = "America/New_York"
    zone = ZoneInfo(name)
    first = datetime(2025, 11, 2, 1, 30, tzinfo=zone)
    second = first.replace(fold=1)
    local_missing = not_a_time(TimeZone="local")
    with patch("matlab_subset.local_timezone_name", return_value=name):
        local_stamp = datetime_now("now", TimeZone="local")
        assert not_a_time(TimeZone="local").zone == name
    assert local_missing.zone and local_stamp.value.tzinfo.key == name
    save_mat(str(path), {"stamps": DateTimeColumn((first, None, second), name, "yyyyMMdd_HHmmss"),
                         "localStamp": local_stamp})
    decoded = load_mat(str(path), "stamps", "localStamp")
    stamps = decoded["stamps"]
    assert stamps.zone == name and stamps.format == "yyyyMMdd_HHmmss"
    start, missing, end = stamps.values
    assert missing is None and start.fold == 0 and end.fold == 1
    assert start.hour == end.hour == 1 and start.minute == end.minute == 30
    assert end.astimezone(UTC) - start.astimezone(UTC) == timedelta(hours=1)
    assert decoded["localStamp"] == local_stamp
print("PASS MAT datetime preserves named zone, DST fold, format and NaT")
