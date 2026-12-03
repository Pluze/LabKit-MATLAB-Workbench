"""Validate metadata and byte fingerprints for a LabKit bundle."""
import json
from hashlib import sha256
from pathlib import PurePosixPath
import re


def decode_manifest(contents):
    manifest = json.loads(contents)
    if not isinstance(manifest, dict) or type(manifest.get("schema")) is not int or manifest["schema"] != 1:
        raise ValueError("Unsupported LabKit bundle manifest schema")
    if not isinstance(manifest.get("apps"), dict) or not manifest["apps"]:
        raise ValueError("Bundle manifest has no Apps")
    payload = manifest.get("payloadSha256")
    if not isinstance(payload, dict) or not payload:
        raise ValueError("Bundle manifest has no payload fingerprints")
    return manifest


def verify_payload(manifest, read_file):
    for name, expected in manifest["payloadSha256"].items():
        path = PurePosixPath(name)
        if (path.is_absolute() or not path.parts or ".." in path.parts
                or path.as_posix() != name or ":" in name or "\\" in name
                or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected)):
            raise ValueError(f"Invalid payload entry in bundle manifest: {name!r}")
        try:
            content = read_file(name)
        except (KeyError, OSError) as error:
            raise ValueError(f"Missing or unreadable bundle payload: {name}") from error
        if sha256(content).hexdigest() != expected:
            raise ValueError(f"Invalid payload fingerprint: {name}")
