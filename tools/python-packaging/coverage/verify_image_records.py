"""Verify the shared reader and generated Image Match source records."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from link_matlab import link
from matlab_subset import NumericalError, matlab_shape

root = Path(__file__).resolve().parents[3]
entry = "image_match.sourceFiles.readImages"
app = QApplication([])
with TemporaryDirectory(prefix="LabKit image records ") as directory:
    folder = Path(directory)
    rgba = np.array([[[20, 100, 230, 0], [40, 60, 0, 128]], [[9, 15, 25, 255], [99, 20, 2, 64]]], dtype=np.uint8)
    gray = np.array([[0, 1234], [40000, 65535]], dtype=np.uint16)
    for name, data, mode in (("alpha.png", rgba, QImage.Format.Format_RGBA8888),
                             ("gray.png", gray, QImage.Format.Format_Grayscale16)):
        image = QImage(data.data, data.shape[1], data.shape[0], data.strides[0], mode)
        assert image.save(str(folder / name))

    (folder / "readProbe.m").write_text(
        """function [records, stages] = readProbe(paths,normalize,allowEmpty)
stages = strings(0,1);
records = labkit.image.readFiles(paths,struct("Normalize",normalize,"AllowEmpty",allowEmpty,"progressFcn",@report));
    function report(event)
        stages(end+1,1) = event.stage;
    end
end
""", encoding="utf-8")
    code, _ = link(["readProbe", entry], [folder, root / "apps/image_measurement/image_match"])
    scope = {}
    exec(code, scope)
    probe = scope["ENTRIES"]["readProbe"]
    paths = np.array([[str(folder / "alpha.png")], [str(folder / "gray.png")]])
    records, stages = probe(paths, False, True)
    assert matlab_shape(records) == (2, 1)
    assert stages.ravel().tolist() == ["beforeRead", "afterRead"] * 2
    assert records[0]["image"].dtype == np.uint8 and records[1]["image"].dtype == np.uint16
    rgb = np.array([[[0, 0, 0], [20, 30, 0]], [[9, 15, 25], [25, 5, 1]]], dtype=np.uint8)
    np.testing.assert_array_equal(records[0]["image"], rgb)
    np.testing.assert_array_equal(records[1]["image"], gray)
    actual = scope["ENTRIES"][entry](paths)
    assert matlab_shape(actual) == (2, 1)
    assert [record["name"] for record in actual] == ["alpha.png", "gray.png"]
    np.testing.assert_allclose(actual[0]["image"], rgb / 255, rtol=0, atol=0)
    np.testing.assert_allclose(actual[1]["image"], np.repeat(gray[:, :, None], 3, axis=2) / 65535, rtol=0, atol=0)
    for path, error in (("", "NoPaths"), (str(folder / "invalid.csv"), "UnsupportedImageFile"),
                        (str(folder / "missing.png"), "ImageFileNotFound")):
        try:
            probe(path, True, False)
        except NumericalError as failure:
            assert failure.identifier == "labkit:image:" + error
        else:
            raise AssertionError(f"Missing expected image read error {error}")
print("PASS generated Image Match image records, PNG pixels, normalization, progress and errors")
