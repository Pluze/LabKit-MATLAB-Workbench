"""Raster pixel conversion shared by rendering and image export."""
import numpy as np

from matlab_values import Unsupported, is_float


def image_pixels(value):
    data = np.asarray(value)
    if not data.size or not (data.ndim == 2 or data.ndim == 3 and data.shape[2] == 3):
        raise Unsupported("Expected a nonempty grayscale or RGB image")
    if is_float(data) and data.dtype.kind != "c":
        clamped = np.nan_to_num(np.clip(data.astype(float), 0, 1), nan=0)
        data = np.floor(clamped * 255 + 0.5).astype(np.uint8)
    elif data.dtype != np.uint8:
        raise Unsupported("Image conversion currently links real floating-point and uint8 images")
    return np.ascontiguousarray(data)


def qt_image(data):
    from PySide6.QtGui import QImage

    fmt = QImage.Format.Format_Grayscale8 if data.ndim == 2 else QImage.Format.Format_RGB888
    return QImage(data.data, data.shape[1], data.shape[0], data.strides[0], fmt).copy()
