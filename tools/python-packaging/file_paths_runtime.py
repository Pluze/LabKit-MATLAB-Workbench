"""MATLAB scalar paths, directory operations, and linked assets."""
import os
from pathlib import Path
import re
from tempfile import gettempdir

from matlab_values import NumericalError, StructVector, Text, Unsupported


def get_environment(name):
    if not isinstance(name, str):
        raise Unsupported("getenv requires a scalar environment variable name")
    return os.environ.get(name, "")


def pwd():
    return str(Path.cwd())


def tempname(folder=None):
    if folder is None:
        folder = gettempdir()
    if not isinstance(folder, str):
        raise Unsupported("tempname requires a scalar directory path")
    return str(Path(folder) / f"labkit-{os.urandom(16).hex()}")


def tempdir():
    return os.path.join(gettempdir(), "")


def bundled_asset(module_file, relative, *, string_result):
    convert = Text if string_result else str
    return convert(str(Path(module_file).resolve().parent / relative))


def file_parts(path):
    if not isinstance(path, str):
        raise Unsupported("fileparts requires a scalar text path")
    drive, tail = os.path.splitdrive(path)
    split = max(tail.rfind(separator) for separator in (os.sep, os.altsep) if separator)
    if split < 0:
        folder, leaf = drive, tail
    else:
        folder = drive + tail[:max(split, 1)]
        leaf = tail[split + 1:]
    dot = leaf.rfind(".")
    stem, extension = (leaf[:dot], leaf[dot:]) if dot >= 0 else (leaf, "")
    convert = Text if isinstance(path, Text) else str
    return convert(folder), convert(stem), convert(extension)


def fullfile(*parts):
    if not parts or not all(isinstance(part, str) for part in parts):
        raise Unsupported("fullfile requires scalar text components")
    if any(Path(part).is_absolute() for part in parts[1:]):
        raise Unsupported("Absolute components after the first fullfile argument are not linked")
    convert = Text if any(isinstance(part, Text) for part in parts) else str
    return convert(str(Path(*parts)) if any(parts) else "")


def directory_entries(pattern):
    if not isinstance(pattern, str) or not pattern:
        raise Unsupported("dir requires a nonempty directory path or recursive extension pattern")
    fields = ("name", "folder", "isdir")
    target = Path(pattern)
    suffix = None
    if target.parent.name == "**" and re.fullmatch(r"\*\.[A-Za-z0-9]+", target.name):
        suffix = target.name[1:]
        root = target.parent.parent.resolve()
    elif not any(char in pattern for char in "*?[]"):
        root = target.resolve()
    else:
        raise Unsupported("dir links a directory path or a recursive single-extension pattern")
    if not root.is_dir():
        return StructVector(fields=fields, column=True)

    def matches(entry):
        if entry.name.endswith(suffix):
            return True
        if entry.suffix.lower() != suffix.lower():
            return False
        try:
            return entry.samefile(entry.with_suffix(suffix))
        except FileNotFoundError:
            return False

    def record(entry):
        return {"name": entry.name, "folder": str(entry.parent), "isdir": entry.is_dir()}

    try:
        if suffix is None:
            records = [{"name": name, "folder": str(root), "isdir": True} for name in (".", "..")]
            records.extend(record(entry) for entry in sorted(root.iterdir()))
        else:
            records = [record(Path(folder) / name)
                       for folder, directories, files in os.walk(root)
                       for name in sorted((*directories, *files))
                       if matches(Path(folder) / name)]
    except OSError as error:
        raise NumericalError(str(error)) from error
    return StructVector(records, fields=fields, column=True)


def exists(path, mode):
    if isinstance(path, str) and path == "assignin" and mode == "builtin":
        return 0
    if not isinstance(path, str) or mode not in ("dir", "file"):
        raise Unsupported("exist requires a scalar path and file or dir mode")
    if not path:
        return 0
    root = Path(path)
    return (7 if root.is_dir() else 0) if mode == "dir" else (2 if root.is_file() else 0)


def is_file(path):
    return bool(exists(path, "file"))


def is_folder(path):
    return bool(exists(path, "dir"))


def make_directory(path, *, outputs=0):
    if not isinstance(path, str) or not path:
        raise Unsupported("mkdir requires a nonempty scalar path")
    folder = Path(path)
    try:
        folder.mkdir(parents=True)
    except FileExistsError as error:
        if folder.is_dir():
            return (True, "Directory already exists.", "MATLAB:MKDIR:DirectoryExists")[:outputs]
        if outputs:
            return (False, str(error), "MATLAB:MKDIR:ExistsAsFile")[:outputs]
        raise NumericalError(str(error), identifier="MATLAB:MKDIR:ExistsAsFile") from error
    except OSError as error:
        if outputs:
            return (False, str(error), "")[:outputs]
        raise NumericalError(str(error)) from error
    return (True, "", "")[:outputs]


def replace_file(source, destination, mode):
    if mode != "f" or Path(source).resolve().parent != Path(destination).resolve().parent:
        raise Unsupported("movefile links forced replacement within one folder")
    try:
        Path(source).replace(destination)
    except OSError as error:
        raise NumericalError("Unable to replace the destination file.") from error
