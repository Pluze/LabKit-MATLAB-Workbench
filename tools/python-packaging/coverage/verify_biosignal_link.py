"""Run the linked numeric recording reader against native synthetic values."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link


with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "readProbe.m").write_text("""function [recording,status,names,first] = readProbe(path,opts)
[recording,status] = labkit.biosignal.readRecording(path,opts);
names = labkit.biosignal.listChannels(recording);
first = [];
if status.ok
    first = labkit.biosignal.getChannel(recording,names{1});
end
end
""")
    code, _ = link(["readProbe"], [root])
    scope = {}
    exec(code, scope)
    read = scope["ENTRIES"]["readProbe"]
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
    unsupported = root / "synthetic.acq"
    unsupported.write_bytes(b"synthetic")
    _, status, names, _ = read(str(unsupported), {})
    assert not status["ok"] and ".acq" in status["message"] and not names

print("PASS compiled numeric biosignal import, channel selection, time repair, resampling and failure status")
