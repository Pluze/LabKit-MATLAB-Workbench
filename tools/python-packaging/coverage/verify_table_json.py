"""Exercise the compiled table-to-JSON writer with Unicode data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import Table

repository = Path(__file__).resolve().parents[3]
entry = "nerve_response_analysis.resultFiles.writeAnalysisJson"
code, _ = link([entry], [repository / "apps/neurophysiology/nerve_response_analysis"])
scope = {}
exec(code, scope)
with TemporaryDirectory(prefix="LabKit JSON ") as directory:
    target = Path(directory) / "analysis.json"
    events = Table(sampleIndex=np.array([1, 2]), source=np.array(["Ω", "β"]))
    payload = dict(events=events, trains=Table(), metrics=Table(), issues=Table())
    assert scope["ENTRIES"][entry](payload, str(target)) == str(target)
    assert json.loads(target.read_text(encoding="utf-8")) == {
        "events": [{"sampleIndex": 1, "source": "Ω"}, {"sampleIndex": 2, "source": "β"}],
        "trains": [], "metrics": [], "issues": [], "exportedBy": "labkit_NerveResponseAnalysis_app",
    }
print("PASS compiled Nerve Response Analysis table-to-JSON export")
