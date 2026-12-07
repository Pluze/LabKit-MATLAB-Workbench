"""Exercise compiled midpoint timestamps and duration conversions."""
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_datetime import DateTimeValue
from matlab_values import Unsupported

SOURCE = """function result = timestampProbe(before, after)
elapsed = after - before;
midpoint = midpointOf(before, elapsed);
result = struct("midpoint", midpoint, "elapsed", seconds(elapsed), ...
    "midpointOffset", seconds(midpoint - before), "uncertainty", seconds(elapsed / 2), ...
    "stamp", string(datetime("now", "Format", "yyyy-MM-dd HH:mm:ss")));
end

function midpoint = midpointOf(before, elapsed)
midpoint = before + elapsed / 2;
end
"""
with TemporaryDirectory(prefix="LabKit timestamp ") as directory:
    root = Path(directory)
    (root / "timestampProbe.m").write_text(SOURCE, encoding="utf-8")
    code, _ = link(["timestampProbe"], [root])
    scope = {}
    exec(code, scope)
    probe = scope["ENTRIES"]["timestampProbe"]
    before = DateTimeValue(datetime(2025, 1, 1, 0, 0, 0, 875000, tzinfo=UTC), "yyyyMMdd_HHmmss")
    after = DateTimeValue(datetime(2024, 12, 31, 19, 0, 1, 125000,
                                   tzinfo=timezone(timedelta(hours=-5))), "yyyyMMdd_HHmmss")
    result = probe(before, after)
    assert result["midpoint"] == DateTimeValue(datetime(2025, 1, 1, 0, 0, 1, tzinfo=UTC), before.format)
    np.testing.assert_array_equal([result["elapsed"], result["midpointOffset"], result["uncertainty"]],
                                  [.25, .125, .125])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", result["stamp"])
    unzoned = DateTimeValue(before.value.replace(tzinfo=None), before.format)
    try:
        probe(before, unzoned)
    except Unsupported as error:
        assert "zoned and unzoned" in str(error)
    else:
        raise AssertionError("Mixed time zones must fail explicitly")
print("PASS generated UTC elapsed duration, midpoint and uncertainty across offsets")

with TemporaryDirectory(prefix="LabKit UTC column ") as directory:
    root = Path(directory)
    (root / "columnProbe.m").write_text("""function result = columnProbe(stamp)
t = NaT(0, 1, "TimeZone", "UTC");
t = [t; stamp];
t = [t; NaT("TimeZone", "UTC"); stamp + seconds(.25)];
valid = t(~isnat(t));
result = struct("shape", size(t), "missing", isnat(t), ...
    "selectedShape", size(valid), "elapsed", seconds(valid(2) - valid(1)));
end
""", encoding="utf-8")
    code, _ = link(["columnProbe"], [root])
    scope = {}
    exec(code, scope)
    result = scope["ENTRIES"]["columnProbe"](DateTimeValue(datetime(2025, 1, 1, tzinfo=UTC), ""))
    np.testing.assert_array_equal(result["shape"], [3, 1])
    np.testing.assert_array_equal(result["missing"], [[False], [True], [False]])
    np.testing.assert_array_equal(result["selectedShape"], [2, 1])
    assert result["elapsed"] == .25

print("PASS compiled UTC column append, missing mask and scalar indexing")

with TemporaryDirectory(prefix="LabKit UTC table ") as directory:
    root = Path(directory)
    (root / "tableProbe.m").write_text("""function tableProbe(path, stamp)
t = [stamp; NaT("TimeZone", "UTC"); stamp + seconds(1.25)];
values = table(t, [1;2;3], VariableNames=["TimestampUTC","Sample"]);
writetable(values(:, :), path);
end
""", encoding="utf-8")
    code, _ = link(["tableProbe"], [root])
    scope = {}
    exec(code, scope)
    output = root / "timestamps.csv"
    stamp = DateTimeValue(datetime(2025, 1, 1, microsecond=125000, tzinfo=UTC), "dd-MMM-uuuu HH:mm:ss")
    scope["ENTRIES"]["tableProbe"](str(output), stamp, _m_nargout=0)
    assert output.read_text().splitlines() == [
        "TimestampUTC,Sample", "01-Jan-2025 00:00:00,1", "NaT,2", "01-Jan-2025 00:00:01,3",
    ]

print("PASS compiled timestamp table indexing and CSV display")
