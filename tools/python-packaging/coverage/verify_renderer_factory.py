"""Run a source-derived renderer factory through the hidden Qt plot adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication, QWidget

from declaration_source import DeclarationEvaluator
from link_matlab import link_declaration
from plot_runtime import renderer_for_callback
from workbench import Axis


with TemporaryDirectory() as directory:
    root = Path(directory).resolve()
    (root / "decorate.m").write_text("""function renderer = decorate(draw)
count = 0;
renderer = @render;
    function render(axesById, model)
        count = count + 1;
        draw(axesById, model + count);
    end
end
""")
    (root / "drawData.m").write_text("""function drawData(axesById, value)
plot(axesById.main, [0.0, 1.0], [0.0, value]);
end
""")
    declaration = root / "renderer.m"
    declaration.write_text("""function result = renderer()
result = decorate(@drawData);
end
""")
    factory = DeclarationEvaluator(root).function(declaration, "renderer", ())
    code, closure = link_declaration([{**factory, "owner": "renderer.plot"}], root, [root])
    assert set(closure) == {("decorate", "decorate"), ("drawData", "drawData")}
    scope = {}
    exec(code, scope)

app = QApplication([])
entries = scope["ENTRIES"]
assert set(entries) == {"renderer.plot"}
node = {"AxisIds": ["main"], "Configuration": {}}
first = renderer_for_callback(entries["renderer.plot"], node)
second = renderer_for_callback(entries["renderer.plot"], node)
parent = QWidget()
axis = Axis("")
axis.setObjectName("main")
axis.setParent(parent)
for renderer, expected in ((first, 11), (first, 12), (second, 11), (first, 13)):
    renderer(parent, 10, expected)()
    assert axis.plot_view.spec.lines[0].y == (0, expected)
parent.close()
print("PASS compiled renderer factory, captured handle and independent Qt renderer instances")
