"""Check the published Python archive set against the source checkout before tagging."""
import argparse
from hashlib import sha256
from pathlib import Path
import stat
import sys
from zipfile import BadZipFile, ZipFile

from bundle_runtime import MAT_OBJECTS_PYTHON, PYTHON, locked_versions, runtime_entrypoint
from workflow_catalog import release_app_paths

TOOL = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOL / "target"))
from bundle_manifest import decode_manifest, payload_entries, verify_payload


def verify_release(archives, tag, commit, *, mat_objects=False):
    expected_apps = {path.rsplit("/", 1)[-1]
                     for path in release_app_paths(mat_objects=mat_objects)}
    target_project = TOOL / "target"
    lock_hash = sha256((target_project / "uv.lock").read_bytes()).hexdigest()
    expected_python = MAT_OBJECTS_PYTHON if mat_objects else PYTHON
    interpreter = runtime_entrypoint(expected_python)
    python_pin = (f"{expected_python}\n".encode() if mat_objects
                  else (target_project / ".python-version").read_bytes())
    python_pin_hash = sha256(python_pin).hexdigest()
    reference = None
    for suffix, expected_target in (("", None), ("-macOS-arm64", "macos-arm64"), ("-Linux-arm64", "linux-arm64")):
        path = archives / f"LabKit-Python-{tag}{suffix}.zip"
        try:
            with ZipFile(path) as archive:
                name, = [name for name in archive.namelist()
                         if name.count("/") == 1 and name.endswith("/manifest.json")]
                manifest = decode_manifest(archive.read(name))
                prefix = name.removesuffix("manifest.json")
                members = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
                expected_members = {name, *(prefix + entry for entry in payload_entries(manifest))}
                if len(members) != len(expected_members) or set(members) != expected_members:
                    raise ValueError("Archive members do not match the manifest")
                runtime = manifest.get("embeddedRuntime")
                if expected_target is None:
                    if runtime is not None:
                        raise ValueError("Source archive contains an embedded runtime")
                else:
                    if runtime is None or runtime.get("target") != expected_target:
                        raise ValueError("Unexpected runtime target")
                    if runtime.get("python") != expected_python or runtime["entrypoint"] != interpreter:
                        raise ValueError("Embedded interpreter differs from the selected Python profile")
                    info = archive.getinfo(prefix + interpreter)
                    mode = info.external_attr >> 16
                    if info.create_system != 3 or not stat.S_ISREG(mode) or not mode & stat.S_IXUSR:
                        raise ValueError("Embedded interpreter is not an executable regular file")
                verify_payload(manifest, lambda entry: archive.open(prefix + entry))
            if manifest.get("sourceCommit") != commit or set(manifest["apps"]) != expected_apps:
                raise ValueError("Invalid release provenance")
            if manifest.get("releaseVersion") != tag:
                raise ValueError("Archive version does not match the release tag")
            if manifest["payloadSha256"].get("uv.lock") != lock_hash:
                raise ValueError("Archived uv.lock differs from the release source")
            groups = set()
            for app in manifest["apps"].values():
                if not isinstance(app, dict) or not isinstance(app.get("dependencyGroups"), list):
                    raise ValueError("Invalid release App dependency groups")
                for group in app["dependencyGroups"]:
                    if not isinstance(group, str):
                        raise ValueError("Invalid release App dependency group")
                    groups.add(group)
            dependencies = manifest.get("dependencies")
            if dependencies != locked_versions(target_project, groups):
                raise ValueError("Release dependencies differ from the source lock")
            if ("mat-io" in dependencies) != mat_objects:
                raise ValueError("Unexpected MAT object dependency profile")
            if manifest["payloadSha256"].get(".python-version") != python_pin_hash:
                raise ValueError("Packaged Python pin differs from the release profile")
            # Wheel license text and distribution metadata can differ across hosts.
            executable = {entry: digest for entry, digest in manifest["payloadSha256"].items()
                          if not entry.startswith("LICENSES/")}
            payload = (executable, manifest["apps"], dependencies)
            if not executable or reference is not None and payload != reference:
                raise ValueError("Python payload or dependency versions differ between release archives")
            reference = payload
        except (OSError, ValueError, KeyError, BadZipFile) as error:
            raise ValueError(f"{path.name}: {error}") from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("tag")
    parser.add_argument("commit")
    parser.add_argument("--mat-objects", action="store_true",
                        help="verify the catalog including Apps requiring the MAT object profile")
    args = parser.parse_args()
    try:
        verify_release(args.archives, args.tag, args.commit, mat_objects=args.mat_objects)
    except ValueError as error:
        parser.error(str(error))
