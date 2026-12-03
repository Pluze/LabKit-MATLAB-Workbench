"""Compare mechanically linked CIC and VT writers with native CSV references."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from link_matlab import link
import matlab_subset as runtime

repository, reference = map(Path, sys.argv[1:])
open_file = runtime.open_text_file
opened = []


def track_open(*args):
    handle = open_file(*args)
    if handle >= 0:
        opened.append(handle.stream)
    return handle


with TemporaryDirectory(prefix="LabKit writer ") as temporary, patch.object(runtime, "open_text_file", track_open):
    folder = Path(temporary)
    for app in ("cic", "vt_resistance"):
        symbol = f"{app}.resultFiles.writeResultsCSV"
        code, _ = link([symbol], [repository / "apps" / "electrochem" / app])
        scope = {}
        exec(code, scope)
        write = scope["ENTRIES"][symbol]
        target = folder / f"{app}.csv"
        item = {"name": "fixture"}
        assert write(item, str(target), _m_nargout=2) == (True, "")
        assert opened[-1].closed
        assert target.read_bytes() == (reference / f"{app}-matlab.csv").read_bytes()
        invalid = folder / "missing-parent" / target.name
        assert write(item, str(invalid), _m_nargout=2) == (False, "Could not open file for writing.")
        with patch.object(runtime, "write_formatted", side_effect=runtime.NumericalError("write failed")):
            assert write(item, str(target), _m_nargout=2) == (False, "write failed")
            assert opened[-1].closed
        print(f"PASS {app} CSV bytes, failed open and cleanup on success or write error")
