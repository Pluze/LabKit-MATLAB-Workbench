"""Check source-linked Mark-10 recording normalization across LOG, CSV and MAT."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import savemat

from link_matlab import link, runtime_requirements
from matlab_subset import CallbackContext, MatlabMap
from matlab_values import NumericalError, Text

app = Path(__file__).resolve().parents[3] / "apps/force_gauges/mark10_monitor"
entry = "mark10_monitor.playback.readRecording"
analysis = "mark10_monitor.analysis.estimateInitialLength"
targets = set()
code, _ = link([entry, analysis], [app], target_references=targets)
assert runtime_requirements(targets)[1] == ["mat"]
scope = {}
exec(code, scope)
read = scope["ENTRIES"][entry]

with TemporaryDirectory(prefix="LabKit recorded playback ") as directory:
    folder = Path(directory)
    csv = folder / "synthetic.csv"
    log = folder / "synthetic.log"
    mat = folder / "synthetic.mat"
    csv.write_text("Time_s,Force_N,Travel_mm\n1,1,3\n1.2,2,4\n", encoding="utf-8")
    header = ("1/2/2026 12:00 AM\r\nUnits: lbf\r\nReadings: Continuous\r\n"
              "X-Axis: Travel\r\nTravel Unit: in\r\nReading\tLoad\tTravel\tTime\r\n")
    log.write_bytes((header + "1\t1\t3\t1\r\n \t\r\n2\t2\t4\t1.2\r\n").encode("ascii"))
    savemat(mat, {"recording": {"Time_s": [[1.], [1.2]], "Force_N": [[1.], [2.]],
                               "Travel_mm": [[3.], [4.]], "Valid": [[True], [False]]}})

    for path, format_, times, forces, travel in (
        (csv, "Standard CSV", [[0], [.2]], [[1], [2]], [[3], [4]]),
        (log, "MESUR gauge LOG", [[0], [.2]], [[4.4482216152605], [8.896443230521]],
         [[76.2], [101.6]]),
        (mat, "Complete MAT", [[0]], [[1]], [[3]]),
    ):
        result = read(Text(str(path)))
        assert result["Format"] == format_
        for field, expected in zip(("Time_s", "Force_N", "Travel_mm"), (times, forces, travel), strict=True):
            np.testing.assert_allclose(result[field], expected, atol=1e-12, rtol=0)

    t = np.arange(601) / 50
    force = -.2 * np.maximum((t - 2) * .1, 0)
    travel = 10 - (t - 2) * .1
    np.savetxt(csv, np.column_stack((t + 1, force, travel)), delimiter=",",
               header="Time_s,Force_N,Travel_mm", comments="")
    recording = read(Text(str(csv)))
    contact = scope["ENTRIES"][analysis](
        recording["Time_s"], recording["Force_N"], recording["Travel_mm"],
        dict(forceZero_N=0, travelZero_mm=0, referenceStart_s=0, referenceEnd_s=12,
             contactTime_s=2, excludeGlitches=False),
        Text("Compression"),
    )
    np.testing.assert_allclose(contact["length_mm"], 10, atol=1e-6, rtol=0)
    np.testing.assert_allclose(contact["time_s"], 2, atol=1e-5, rtol=0)

    log.write_bytes((header + "1\t1\t3\t1\r\n2\tbad\t4\t1.2\r\n").encode("ascii"))
    try:
        read(Text(str(log)))
    except NumericalError as error:
        assert error.identifier == "mark10_monitor:InvalidRecording", error
    else:
        raise AssertionError("Malformed force text must fail recorded playback")

print("PASS source-linked Mark-10 LOG, CSV, MAT, recorded contact estimate and malformed recording handling")


# Same record count and cursor assertion as Mark10PlaybackSpec.
tick_source = app / "+mark10_monitor/+playback/tick.m"
code, _ = link(["tick"], [app], declared_sources={"tick": (tick_source, "tick")},
               context_roles={"tick": 1})
scope = {}
exec(code, scope)
playback = MatlabMap("char", "any")
playback.store("time_s", np.linspace(0, 1000, 4096)[:, None])
playback.store("index", 0)
context = CallbackContext(alert=lambda *_: None, inform=lambda *_: None)
posted = []
context.post_event = lambda event, update: posted.append(event)
scope["ENTRIES"]["tick"](playback, context)
assert playback.lookup("index") == 41 and posted == ["mark10.playback.refresh"]
print("PASS source-linked Mark-10 fixed replay step and posted refresh")
