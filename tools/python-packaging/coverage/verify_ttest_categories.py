"""Exercise source-linked category rename and text list semantics."""
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link
from matlab_subset import NumericalError, Text

root = Path(__file__).resolve().parents[3] / "apps" / "statistics" / "ttest_wizard"
with TemporaryDirectory(prefix="LabKit category names ") as folder:
    source = Path(folder)
    (source / "renameProbe.m").write_text("""function [groups, options, tokens, absent] = renameProbe(labels)
groups = [ttest_wizard.groupData.emptyGroup("Baseline"), ttest_wizard.groupData.emptyGroup("Trial")];
options = struct("referenceGroup","Baseline","captureTarget","Trial","excludedComparisonGroups","Trial");
tokens = split("|A|| B |", "|");
absent = ismissing([NaN Inf 0]);
[groups, options] = ttest_wizard.groupData.renameGroups(groups, options, split(string(labels), "|"));
end
""", encoding="utf-8")
    code, _ = link(["renameProbe"], [source, root])
scope = {}
exec(code, scope)
rename = scope["ENTRIES"]["renameProbe"]
groups, options, tokens, absent = rename(" Control | Treatment ")
assert [group["label"] for group in groups] == ["Control", "Treatment"]
assert options == {"referenceGroup": "Control", "captureTarget": "Treatment",
                   "excludedComparisonGroups": "Treatment"}
assert all(isinstance(label, Text) for label in options.values())
assert tokens.tolist() == [[""], ["A"], [""], [" B "], [""]]
assert absent.tolist() == [True, False, False]
for labels in ("A|a", "A|", "A||B"):
    try:
        rename(labels)
    except NumericalError as error:
        assert error.identifier == "ttest_wizard:groupData:InvalidNames"
    else:
        raise AssertionError(f"Renamed categories with invalid labels {labels!r}")
with TemporaryDirectory(prefix="LabKit whitespace split ") as folder:
    source = Path(folder)
    (source / "splitProbe.m").write_text(
        "function tokens = splitProbe(value)\ntokens = split(string(value));\nend\n", encoding="utf-8",
    )
    code, _ = link(["splitProbe"], [source])
    scope = {}
    exec(code, scope)
    split = scope["ENTRIES"]["splitProbe"]
    assert split("  aa\tbb\n").tolist() == [[""], ["aa"], ["bb"], [""]]
    assert split("").tolist() == [[""]]
    assert split(" ").tolist() == [[""], [""]]
print("PASS compiled category rename, linked references and invalid names")
