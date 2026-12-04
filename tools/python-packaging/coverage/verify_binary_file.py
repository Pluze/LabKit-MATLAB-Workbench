"""Check the compiled byte-file contract against a fixed binary sequence."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from file_stream_runtime import read_file
from matlab_subset import NumericalError, warning_state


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

BYTE_ORDER_SOURCE = """function [row, column, unpacked, invalid] = byteOrderProbe()
column = typecast(uint8([0;26;255;10]), 'uint16');
row = swapbytes(typecast(uint8([0 26 255 10]), 'uint16'));
unpacked = typecast(uint16(6656), 'uint8');
invalid = "";
try
    typecast(uint8(1), 'uint16');
catch caught
    invalid = string(caught.identifier);
end
end
"""

WARNING_SOURCE = """function warningProbe()
saved = warning('off', 'fixture:overridden');
restore = onCleanup(@() warning(saved));
current = warning('query', 'fixture:overridden');
assert(strcmp(current.state, 'off'));
error('fixture:expectedFailure', 'Probe cleanup on failure');
end
"""

DELETE_SOURCE = """function deleteProbe(path, fail)
cleanup = onCleanup(@() delete(path));
if fail
    error("fixture:expectedFailure", "Probe deletion on failure");
end
end
"""


with TemporaryDirectory(prefix="LabKit binary file ") as folder:
    root = Path(folder)
    (root / "binaryProbe.m").write_text(SOURCE, encoding="utf-8")
    (root / "byteOrderProbe.m").write_text(BYTE_ORDER_SOURCE, encoding="utf-8")
    (root / "warningProbe.m").write_text(WARNING_SOURCE, encoding="utf-8")
    (root / "deleteProbe.m").write_text(DELETE_SOURCE, encoding="utf-8")
    code, _ = link(["binaryProbe", "byteOrderProbe", "warningProbe", "deleteProbe"], [root])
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
    row, column, unpacked, invalid = scope["ENTRIES"]["byteOrderProbe"]()
    np.testing.assert_array_equal(row, np.array([[26, 65290]], dtype=np.uint16), strict=True)
    np.testing.assert_array_equal(column, np.array([[6656], [2815]], dtype=np.uint16), strict=True)
    np.testing.assert_array_equal(unpacked, np.array([[0, 26]], dtype=np.uint8), strict=True)
    assert invalid == "MATLAB:typecast:notMultipleInputElements"
    try:
        scope["ENTRIES"]["warningProbe"]()
    except NumericalError as error:
        assert error.identifier == "fixture:expectedFailure"
    else:
        raise AssertionError("The probe did not exercise failure cleanup")
    assert warning_state("query", "fixture:overridden")["state"] == "on"
    delete_probe = scope["ENTRIES"]["deleteProbe"]
    delete_probe(str(path), False)
    assert not path.exists()
    path.touch()
    try:
        delete_probe(str(path), True)
    except NumericalError as error:
        assert error.identifier == "fixture:expectedFailure"
    else:
        raise AssertionError("The probe did not exercise deletion on failure")
    assert not path.exists()
print("PASS compiled byte reinterpretation, endian swap and invalid byte count")
print("PASS compiled binary I/O byte order, count, precision, missing input and cleanup")
