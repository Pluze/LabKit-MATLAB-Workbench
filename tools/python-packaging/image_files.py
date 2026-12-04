"""Image codecs and atomic raster file output for the Python target."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from matlab_values import NumericalError, StructVector, Unsupported, is_float

IMAGE_INPUT_FORMATS = (b"png", b"bmp", b"tiff", b"jpeg")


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


def image_dimensions(filename):
    from PySide6.QtGui import QImageReader

    if not isinstance(filename, str):
        raise Unsupported("imfinfo requires a scalar path")
    reader = QImageReader(filename)
    if not reader.canRead():
        raise NumericalError("Unable to read image metadata.")
    if bytes(reader.format()) not in IMAGE_INPUT_FORMATS or reader.imageCount() != 1:
        raise Unsupported("imfinfo links dimensions of single-page PNG, BMP, TIFF and JPEG")
    dimensions = reader.size()
    if not dimensions.isValid():
        raise NumericalError("Unable to read image dimensions.")
    return StructVector([{"Width": dimensions.width(), "Height": dimensions.height()}])


def read_image(filename):
    from PySide6.QtGui import QImage, QImageReader

    if not isinstance(filename, str):
        raise Unsupported("imread currently requires a scalar path")
    reader = QImageReader(filename)
    reader.setAutoTransform(False)
    if not reader.canRead():
        raise NumericalError("Unable to decode the selected image.")
    kind = bytes(reader.format())
    if kind not in IMAGE_INPUT_FORMATS:
        raise Unsupported("Image reading currently links PNG, BMP, TIFF and JPEG")
    image = reader.read()
    if image.isNull():
        raise NumericalError("Unable to decode the selected image.")
    formats = QImage.Format
    fmt = image.format()
    rows, columns = image.height(), image.width()
    if fmt in (formats.Format_Mono, formats.Format_MonoLSB) and kind == b"png":
        try:
            with Path(filename).open("rb") as stream:
                header = stream.read(26)
        except OSError as error:
            raise NumericalError("Unable to read the selected image.") from error
        palette = image.colorTable()
        if header[24:26] != b"\x01\x00" or set(palette) != {0xFF000000, 0xFFFFFFFF}:
            raise Unsupported("Only grayscale binary PNGs are linked")
        packed = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(rows, image.bytesPerLine())
        bits = np.unpackbits(packed, axis=1, count=columns,
                             bitorder="big" if fmt == formats.Format_Mono else "little")
        return bits == palette.index(0xFFFFFFFF)
    if fmt == formats.Format_Grayscale8:
        dtype, channels = np.uint8, 1
    elif fmt == formats.Format_Grayscale16:
        dtype, channels = np.uint16, 1
    elif fmt in (formats.Format_RGB32, formats.Format_RGB888):
        image = image.convertToFormat(formats.Format_RGB888)
        dtype, channels = np.uint8, 3
    elif kind == b"png" and fmt in (formats.Format_ARGB32, formats.Format_RGBA8888):
        return png_composited_pixels(filename, image)
    else:
        raise Unsupported("Indexed and other image encodings are not linked")
    row_stride = image.bytesPerLine() // np.dtype(dtype).itemsize
    data = np.frombuffer(image.constBits(), dtype=dtype).reshape(rows, row_stride)
    shape = (rows, columns) if channels == 1 else (rows, columns, channels)
    return data[:, :columns * channels].reshape(shape).copy()


def png_composited_pixels(filename, image):
    from PySide6.QtGui import QImage

    try:
        with Path(filename).open("rb") as stream:
            header = stream.read(26)
            if header[24:26] not in (b"\x08\x06", b"\x08\x04"):
                raise Unsupported("Only 8-bit grayscale and true-color PNG alpha channels are linked")
            channels = 1 if header[25] == 4 else 3
            background = np.zeros(channels, dtype=np.uint16)
            stream.seek(33)
            while len(chunk := stream.read(8)) == 8:
                length, kind = int.from_bytes(chunk[:4], "big"), chunk[4:]
                if kind == b"IDAT":
                    break
                if kind == b"bKGD":
                    if length != channels * 2:
                        raise NumericalError("Invalid PNG background color.")
                    background = np.frombuffer(stream.read(length), dtype=">u2").astype(np.uint16)
                    if len(background) != channels or np.any(background > 255):
                        raise NumericalError("Invalid PNG background color.")
                    break
                stream.seek(length + 4, os.SEEK_CUR)
    except OSError as error:
        raise NumericalError("Unable to read the selected image.") from error

    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    rows, columns = image.height(), image.width()
    raw = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(rows, image.bytesPerLine())
    pixels = raw[:, :columns * 4].reshape(rows, columns, 4).astype(np.uint16)
    alpha = pixels[:, :, 3:]
    data = ((pixels[:, :, :channels] * alpha + background * (255 - alpha) + 127) // 255).astype(np.uint8)
    return data[:, :, 0].copy() if channels == 1 else data


IMAGE_OUTPUT_FORMATS = {".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF", ".jpg": "JPEG", ".jpeg": "JPEG"}


def write_image(value, filename):
    if not isinstance(filename, str):
        raise Unsupported("imwrite currently requires a scalar output path")
    destination = Path(filename)
    format_name = IMAGE_OUTPUT_FORMATS.get(destination.suffix.lower())
    if format_name is None:
        raise NumericalError("Image output currently supports PNG, TIFF and JPEG.")
    data = np.asarray(value)
    if data.dtype == np.uint16 and data.ndim == 2 and data.size and format_name in ("PNG", "TIFF"):
        from PySide6.QtGui import QImage

        plane = np.ascontiguousarray(data)
        image = QImage(plane.data, plane.shape[1], plane.shape[0], plane.strides[0], QImage.Format.Format_Grayscale16)
    else:
        image = qt_image(image_pixels(value))
    save_qt_image(image, destination, format_name)


def save_qt_image(image, destination, format_name):
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
            temporary = Path(output.name)
        if not image.save(str(temporary), format_name):
            raise NumericalError(f"Unable to encode {format_name} image.")
        temporary.replace(destination)
    except OSError as error:
        raise NumericalError(f"Unable to write {format_name} image.") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
