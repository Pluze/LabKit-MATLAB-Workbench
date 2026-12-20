"""Exercise source selection without persisting a SelectionBind value."""
from pathlib import Path
import sys

import numpy as np
from PySide6 import QtWidgets as W

from declaration_plan import source_plan
from declared_package import compile_declared
from declared_runtime import declared_window

root = Path(sys.argv[1]).resolve()
package = root / "+file_probe"
package.mkdir(parents=True, exist_ok=True)
(root / "labkit_FileProbe_app.m").write_text(
    "function varargout = labkit_FileProbe_app(varargin)\n"
        "[varargout{1:nargout}] = file_probe.definition().launch(varargin{:});\nend\n"
)
(package / "definition.m").write_text(
    """function app = definition()
files = labkit.app.layout.fileList("recording", ...
    Bind="project.inputs.sources", SourceRole="recording", ...
    SelectionMode="multiple", OnSelectionChanged=@onSelection);
app = labkit.app.Definition(AppId="file_probe", AppVersion="1.0.0", ...
    Entrypoint="labkit_FileProbe_app", Title="File probe", DisplayName="File probe", ...
    Family="Synthetic", Updated="2026-01-01", ...
    CreateState=@create, RefreshState=@refresh, ...
    Workbench=labkit.app.layout.workbench({files}));
end

function state = create(~, ~)
state = struct("project", struct("inputs", struct("sources", ...
    labkit.app.source.emptyRecords())), ...
    "session", struct("indices", [], "ids", [], "refreshes", 0));
end

function state = refresh(state, ~)
state.session.refreshes = state.session.refreshes + 1;
end

function state = onSelection(state, event, ~)
state.session.indices = event.Indices;
state.session.ids = event.Ids;
end
"""
)
plan = source_plan(root, "reference")
_, document, code, _ = compile_declared(plan, root)
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]
application = W.QApplication([])
paths = [str(root / name) for name in ("signal01.csv", "signal02.csv")]
for path in paths:
    Path(path).write_text("x, y\n1, 3\n2, 7\n3, 2\n4, 8\n")
window = declared_window(document, entries, picker=lambda _: paths)
panel = window.findChild(W.QListWidget, "recording_list")


def click(action):
    window.findChild(W.QPushButton, f"recording_{action}").click()
    assert not window.status.text(), window.status.text()


def verify(indices, refreshes, sources):
    session = window.state["session"]
    np.testing.assert_array_equal(session["indices"], indices)
    assert np.size(session["ids"]) == 0
    assert session["refreshes"] == refreshes
    assert [row["path"] for row in window.state["project"]["inputs"]["sources"]] == sources


try:
    click("ChooseLabel")
    verify([1, 2], 1, paths)
    assert panel.count() == 2
    click("preview")
    assert panel.isHidden()
    preview = window.findChild(W.QPushButton, "recording_thumbnail")
    assert not preview.icon().isNull()
    assert "Column 2 · 4 rows" in preview.text() and "Similar names · 2" in preview.text()
    verify([1, 2], 1, paths)
    click("preview")
    assert not panel.isHidden()
    verify([1, 2], 1, paths)
    panel.item(1).setSelected(True)
    assert panel.item(1).isSelected()
    verify([2], 1, paths)
    click("RemoveLabel")
    verify([], 2, paths[:1])
    assert panel.count() == 1 and not panel.selectedItems()
    click("ClearLabel")
    verify([], 3, [])
    assert panel.count() == 0
finally:
    window.close()
print("PASS generated file panel transactions without a selection binding")
