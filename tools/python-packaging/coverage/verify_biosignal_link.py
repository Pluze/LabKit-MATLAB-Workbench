"""Run the linked numeric recording reader against native synthetic values."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import savemat

from acq_fixture import write_acq
from link_matlab import link
from matlab_values import NumericalError, StructVector, Text


with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "readProbe.m").write_text("""function [recording,status,names,first] = readProbe(path,opts)
[recording,status] = labkit.biosignal.readRecording(path,opts);
names = labkit.biosignal.listChannels(recording);
first = [];
if status.ok
    labels = string(names);
    assert(isstring(labels(1)) && isstring(labels(1,1)));
    first = labkit.biosignal.getChannel(recording,labels(1));
end
end
""")
    (root / "channelProbe.m").write_text("""function first = channelProbe(recording, selector)
first = labkit.biosignal.getChannel(recording, selector);
end
""")
    sources = set()
    code, _ = link(["readProbe", "channelProbe"], [root], source_files=sources)
    assert {"listChannels.m", "getChannel.m"} <= {path.name for path in sources}
    scope = {}
    exec(code, scope)
    read = scope["ENTRIES"]["readProbe"]
    channel = scope["ENTRIES"]["channelProbe"]
    records = {"signals": StructVector([
        {"name": Text("Signal"), "displayName": Text("Raw"), "values": np.array([1.])},
        {"name": Text("Other"), "displayName": Text("Signal"), "values": np.array([2.])},
    ])}
    assert channel(records, Text("Signal"))["name"] == "Other"
    chosen = channel(records, 1)
    assert chosen["displayName"] == "Raw"
    chosen["values"][0] = 99
    np.testing.assert_array_equal(records["signals"][0]["values"], [1])
    for selector, failure in ((0, "InvalidChannelIndex"), (True, "InvalidChannel"), ("Missing", "UnknownChannel")):
        try:
            channel(records, selector)
        except NumericalError as error:
            assert error.identifier == f"labkit:biosignal:{failure}"
        else:
            raise AssertionError(f"Accepted invalid channel selector {selector!r}")
    path = root / "synthetic.csv"
    path.write_text("time_ms,EMG_A,EMG_B\n1000,0,2\n1010,1,3\n1020.5,2,NaN\n"
                    "1030,3,5\n2000,4,6\n2010,5,7\n")
    recorded, status, names, signal = read(str(path), {})
    assert status["ok"] and status["format"] == "delimited_text" and names == ["EMG_A", "EMG_B"]
    assert signal["time"].shape == (6, 1)
    np.testing.assert_allclose(signal["fs"], 100, rtol=0, atol=1e-12)
    np.testing.assert_allclose(signal["time"].ravel(), np.arange(6) / 100, atol=1e-12)
    np.testing.assert_allclose(signal["values"].ravel(), [0, 1, 1 + .01 / .0105, np.nan, 4, 5], atol=1e-12)
    assert signal["metadata"]["samplingNormalization"]["compressedGapCount"] == 1
    assert recorded["metadata"]["timeUnit"] == "milliseconds"
    assert recorded["metadata"]["samplingNormalization"]["resampledChannelCount"] == 2

    options = {"resampleUniform": False, "timeColumn": "TIME_MS", "signalColumns": "EMG_B"}
    _, status, names, signal = read(str(path), options)
    assert status["ok"] and names == ["EMG_B"]
    np.testing.assert_allclose(signal["time"].ravel(), [0, .01, .0205, .03, 1, 1.01], atol=1e-12)
    np.testing.assert_array_equal(signal["values"].ravel(), [2, 3, 4, 5, 6, 7])

    tsv = root / "synthetic.tsv"
    tsv.write_text("EMG_A\tEMG_B\n1\t4\n2\t5\n3\t6\n")
    recorded, status, _, signal = read(str(tsv), {"fallbackFs": 100})
    assert status["ok"] and recorded["metadata"]["timeSource"] == "synthetic_sample_index"
    np.testing.assert_allclose(signal["time"].ravel(), [0, .01, .02], atol=1e-12)

    recorded, status, names, _ = read(str(root / "missing.csv"), {})
    assert not status["ok"] and status["message"] == "File not found." and not names
    assert recorded["sourcePath"] == status["filepath"]
    unsupported = root / "synthetic.unsupported"
    unsupported.write_bytes(b"synthetic")
    _, status, names, _ = read(str(unsupported), {})
    assert not status["ok"] and ".unsupported" in status["message"] and not names

    acq = root / "synthetic.ACQ"
    write_acq(acq)
    original = acq.read_bytes()
    recorded, status, names, signal = read(str(acq), {"fallbackFs": 71, "timeUnit": "samples",
                                                      "signalColumns": 1, "resampleUniform": False})
    assert status["ok"] and status["kind"] == "acq" and status["format"] == "biopac_acq"
    assert names == ["Wave", "Reference", "Derived"] and recorded["metadata"]["revision"] == 133
    assert [item["unit"] for item in recorded["signals"]] == ["mV", "V", ""]
    np.testing.assert_array_equal(np.column_stack([item["values"] for item in recorded["signals"]]),
                                  [[1.75, .25, -1], [-.75, .5, -2], [.25, .75, -3]])
    np.testing.assert_array_equal(signal["time"].ravel(), [0, .0005, .001])
    assert signal["fs"] == 2000 and not signal["metadata"]["samplingNormalization"]["enabled"]

    for offset, form, value, message in (
            (2, "I", 128, "revision 133"), (972, "i", 1, "Compressed"), (2454, "i", 12, "header length"),
            (2606, "h", 2, "sample divider"), (2542, "i", 9000, "equal channel lengths"),
            (2946, "h", 12, "sample type"), (2546, "d", np.nan, "integer calibration"),
            (16, "d", 0, "sample interval")):
        changed = bytearray(original)
        struct.pack_into(">" + form, changed, offset, value)
        acq.write_bytes(changed)
        record, status, names, _ = read(str(acq), {})
        assert not status["ok"] and not names and not record["signals"] and status["format"] == "biopac_acq"
        assert not status["fallbackUsed"] and len(status["attempts"]) == 1 and message in status["message"]
    acq.write_bytes(original[:-1])
    _, status, _, _ = read(str(acq), {})
    assert not status["ok"] and "waveform is truncated" in status["message"]

    numeric = root / "numeric.mat"
    savemat(numeric, {"waveform": [[1, 4], [2, np.nan], [3, 6]], "irrelevant": 5}, do_compression=True)
    recorded, status, names, signal = read(str(numeric), {"fallbackFs": 250})
    assert status["ok"] and status["kind"] == "mat" and status["format"] == "numeric_mat"
    assert names == ["waveform / Column 1", "waveform / Column 2"]
    assert signal["fs"] == 250 and signal["metadata"]["sourceVariable"] == "waveform"
    np.testing.assert_array_equal(recorded["signals"][1]["values"].ravel(), [4, 5, 6])

    biopac = root / "biopac.mat"
    payload = {"data": [[1, 4], [2, 5], [3, 6]], "isi": 2, "isi_units": "msec",
               "labels": np.array(["Surface", "Surface"], dtype=object), "units": ["mV", "V "],
               "start_sample": 13}
    savemat(biopac, payload)
    recorded, status, names, signal = read(str(biopac), {"fallbackFs": 250})
    assert status["ok"] and status["format"] == "biopac_mat" and names == ["Surface #1", "Surface #2"]
    assert signal["fs"] == 500 and signal["metadata"]["startSample"] == 13
    assert [item["unit"] for item in recorded["signals"]] == ["mV", "V"]
    np.testing.assert_array_equal(signal["time"].ravel(), [0, .002, .004])
    savemat(biopac, {**payload, "isi": -2})
    _, status, names, _ = read(str(biopac), {})
    assert not status["ok"] and not names and status["format"] == "biopac_mat"
    assert not status["fallbackUsed"] and "finite positive scalar" in status["message"]

print("PASS compiled numeric text and mixed-type ACQ and supported MAT import, channel selection, time repair, resampling and failure status")
