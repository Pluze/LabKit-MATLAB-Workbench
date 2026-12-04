"""Validate compiled raster and rendered plot PNG exports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from link_matlab import link
from matlab_subset import Unsupported, is_float, struct

coverage = Path(__file__).resolve().parent
root = coverage.parents[2] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.resultFiles.exportOverlayImage"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
export = scope["ENTRIES"][entry]

for value in (1, 1.0, 1j, np.float32(1), np.array([1, 2])):
    assert is_float(value)
for value in (True, "1", np.uint8(1), np.array([1], dtype=np.int16)):
    assert not is_float(value)

rgb = np.array([-1, 0.5, 0.5 / 255, 1.5 / 255, 1, 2, np.nan,
                np.inf, -np.inf, 0.25, 0.75, 0]).reshape((2, 2, 3), order="F")
gray = np.array([[0, 42], [128, 255]], dtype=np.uint8)
expected = (
    [[(0, 255, 0), (1, 0, 191)], [(128, 255, 64), (2, 255, 0)]],
    [[(0, 0, 0), (42, 42, 42)], [(128, 128, 128), (255, 255, 255)]],
)
with TemporaryDirectory() as directory:
    target = Path(directory) / "export with spaces.png"
    for data, pixels in zip((rgb, gray), expected, strict=True):
        export(data, str(target))
        image = QImage(str(target))
        assert (image.height(), image.width()) == data.shape[:2]
        actual = [[image.pixelColor(x, y).getRgb()[:3] for x in range(image.width())]
                  for y in range(image.height())]
        assert actual == pixels, actual
print("PASS compiled DIC PNG export matches native RGB and grayscale pixels")

app = QApplication([])
root = coverage.parents[2] / "apps" / "image_measurement" / "curvature"
entry = "curvature.resultFiles.writeOverlayPng"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
fit = struct(ok=True, xc_px=40., yc_px=35., R_px=18., R_show=18., unitLen="px",
             kappa_show=1 / 18, unitK="1/px", rmse_show=0.)
model = struct(imageData=np.linspace(0., 1., 80 * 70).reshape(70, 80),
               showStaticCurve=False, fit=fit, scaleBar=np.array([]))
with TemporaryDirectory() as directory:
    target = Path(directory) / "overlay with spaces.png"
    scope["ENTRIES"][entry](model, str(target))
    image = QImage(str(target)).convertToFormat(QImage.Format.Format_RGBA8888)
    assert image.dotsPerMeterX() == image.dotsPerMeterY() == round(300 / 0.0254)
    colors = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    red = (colors[:, :, 0] > 200) & (colors[:, :, 1] < 64) & (colors[:, :, 2] < 64)
    assert np.count_nonzero(red) > 100
    assert not app.topLevelWidgets()
print("PASS compiled Curvature renderer exports a 300 DPI overlay without opening a window")

with TemporaryDirectory(prefix="LabKit clipboard image ") as directory:
    root = Path(directory)
    (root / "copyProbe.m").write_text(
        'function copyProbe(path,contentType)\n'
        'fig = figure("Visible","off");\n'
        'ax = axes(fig);\n'
        'plot(ax,[0 1],[1 0],"r");\n'
        'exportgraphics(ax,path,"Resolution",144);\n'
        'copygraphics(fig,ContentType=contentType,Resolution=144);\n'
        'close(fig);\nend\n',
        encoding="utf-8",
    )
    code, _ = link(["copyProbe"], [root])
    scope = {}
    exec(code, scope)
    copy = scope["ENTRIES"]["copyProbe"]
    destination = root / "reference.png"
    clipboard = Mock()
    with patch.object(QApplication, "clipboard", return_value=clipboard):
        copy(str(destination), "image")
        clipboard.setImage.assert_called_once()
        image = clipboard.setImage.call_args.args[0]
        reference = QImage(str(destination)).convertToFormat(image.format())
        assert (image.width(), image.height()) == (840, 630)
        assert image.dotsPerMeterX() == image.dotsPerMeterY() == round(144 / .0254)
        assert image == reference
        try:
            copy(str(destination), "vector")
        except Unsupported as error:
            assert "ContentType=image" in str(error)
        else:
            raise AssertionError("Accepted an unsupported vector clipboard request")
        clipboard.setImage.assert_called_once()
    assert not app.topLevelWidgets()
print("PASS compiled clipboard image matches staged PNG pixels and rejects vector output")
