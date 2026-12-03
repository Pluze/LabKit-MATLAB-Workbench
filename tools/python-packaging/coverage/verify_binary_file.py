"""Check the compiled byte-file contract against a fixed binary sequence."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import NumericalError, read_file


SOURCE = """function [prefix, suffix, closed, missing, starts] = binaryProbe(path, absent)
file = fopen(path, 'w');
assert(file >= 0);
assert(fwrite(file, uint8([0 255 13; 26 10 128]), 'uint8') == 6);
assert(fclose(file) == 0);
file = fopen(path, 'r');
cleaner = onCleanup(@() fclose(file));
prefix = fread(file, 2, 'uint8');
suffix = fread(file, inf, '*uint8');
starts = strfind(uint8([255 0 255 0 255]), uint8([255 0 255]));
closed = file;
missing = fopen(absent, 'r');
end
"""

with TemporaryDirectory(prefix="LabKit binary file ") as folder:
    root = Path(folder)
    (root / "binaryProbe.m").write_text(SOURCE, encoding="utf-8")
    code, _ = link(["binaryProbe"], [root])
    scope = {}
    exec(code, scope)
    path = root / "payload.bin"
    probe = scope["ENTRIES"]["binaryProbe"]
    prefix, suffix, closed, missing, starts = probe(str(path), str(root / "absent.bin"))
    assert path.read_bytes() == bytes([0, 26, 255, 10, 13, 128])
    np.testing.assert_array_equal(prefix, np.array([[0.], [26.]]), strict=True)
    np.testing.assert_array_equal(suffix, np.array([[255], [10], [13], [128]], dtype=np.uint8), strict=True)
    assert missing == -1
    np.testing.assert_array_equal(starts, [[1, 3]])
    try:
        read_file(closed, 1, "*uint8")
    except NumericalError:
        pass
    else:
        raise AssertionError("Cleanup left the read stream open")
print("PASS compiled binary I/O byte order, count, precision, missing input and cleanup")
