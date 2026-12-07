"""Validate metadata and byte fingerprints for a LabKit bundle."""
import json
from hashlib import file_digest, sha256
from pathlib import PurePosixPath
import re


MANIFEST_NAME = "manifest.json"
PAYLOAD_FOLDER = "app"
RUNTIME_FOLDER = "labkit"
BUNDLE_SCHEMA = 2


def package_app_key(app):
    """Keep common identifiers readable and encode other valid IDs for archive paths."""
    if not isinstance(app, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", app):
        raise ValueError("Expected a valid LabKit Definition AppId")
    if (len(app) <= 63 and re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", app)
            and f"{app}.json" != MANIFEST_NAME
            and not re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)[1-9]", app)):
        return app
    return "app-id-" + sha256(app.encode("ascii")).hexdigest()


def app_entrypoints(app, *, schema=BUNDLE_SCHEMA):
    key = package_app_key(app)
    if schema == BUNDLE_SCHEMA:
        key = key.replace("-", "_")
        return f"apps/{key}/declaration.json", f"apps.{key}.compiled"
    module = f"compiled_{app}" if key == app else f"compiledid_{key.removeprefix('app-id-')}"
    return f"{key}.json", module


def decode_manifest(contents):
    manifest = json.loads(contents)
    if (not isinstance(manifest, dict) or type(manifest.get("schema")) is not int
            or manifest["schema"] not in (1, BUNDLE_SCHEMA)):
        raise ValueError("Unsupported LabKit bundle manifest schema")
    if not isinstance(manifest.get("apps"), dict) or not manifest["apps"]:
        raise ValueError("Bundle manifest has no Apps")
    payload = manifest.get("payloadSha256")
    if not isinstance(payload, dict) or not payload:
        raise ValueError("Bundle manifest has no payload fingerprints")
    folder = manifest.get("payloadFolder", "")
    schema = manifest["schema"]
    if folder not in ("", PAYLOAD_FOLDER) or (schema == BUNDLE_SCHEMA and folder != PAYLOAD_FOLDER):
        raise ValueError("Invalid bundle payload folder")
    prefix = f"{folder}/" if folder else ""
    for app, info in manifest["apps"].items():
        declaration, module = app_entrypoints(app, schema=schema)
        if (not isinstance(info, dict) or info.get("declaration") != prefix + declaration
                or info.get("module") != module or not isinstance(info.get("version"), str)
                or not info["version"]):
            raise ValueError(f"Invalid launch metadata for App {app}")
        if prefix + declaration not in payload or f"{prefix}{module.replace('.', '/')}.py" not in payload:
            raise ValueError(f"Missing declaration or compiled module fingerprint for App {app}")
    if any(name.startswith(prefix + "runtime/") for name in payload):
        raise ValueError("Runtime fingerprints belong in embeddedRuntime")
    if "embeddedRuntime" in manifest:
        runtime = manifest["embeddedRuntime"]
        if not isinstance(runtime, dict):
            raise ValueError("Invalid embedded runtime metadata")
        runtime_payload = runtime.get("payloadSha256")
        entrypoint = runtime.get("entrypoint")
        if (not isinstance(runtime_payload, dict) or not isinstance(entrypoint, str)
                or entrypoint not in runtime_payload or not all(name.startswith(prefix + "runtime/") for name in runtime_payload)):
            raise ValueError("Embedded runtime has no complete fingerprint index")
    return manifest


def payload_entries(manifest):
    return manifest["payloadSha256"] | manifest.get("embeddedRuntime", {}).get("payloadSha256", {})


def verify_payload(manifest, open_file, *, include_runtime=True):
    entries = payload_entries(manifest) if include_runtime else manifest["payloadSha256"]
    for name, expected in entries.items():
        path = PurePosixPath(name)
        if (path.is_absolute() or not path.parts or ".." in path.parts
                or path.as_posix() != name or ":" in name or "\\" in name
                or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected)):
            raise ValueError(f"Invalid payload entry in bundle manifest: {name!r}")
        try:
            with open_file(name) as stream:
                actual = file_digest(stream, "sha256").hexdigest()
        except (KeyError, OSError) as error:
            raise ValueError(f"Missing or unreadable bundle payload: {name}") from error
        if actual != expected:
            raise ValueError(f"Invalid payload fingerprint: {name}")
    return len(entries)
