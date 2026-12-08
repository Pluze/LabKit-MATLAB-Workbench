"""Check the published Python archive set against the source checkout before tagging."""
import argparse
from email.parser import BytesHeaderParser
from functools import cache
from hashlib import sha256
from pathlib import Path
import re
import stat
from zipfile import BadZipFile, ZipFile

from bundle_runtime import (
    MAT_OBJECTS_PYTHON, PYTHON, RELEASE_ARCHIVE_LABELS, dependency_metadata_path, runtime_entrypoint,
)
from package_labkit_app import compile_payload, uv_project_files
from target.bundle_manifest import MANIFEST_NAME, decode_manifest, payload_entries, verify_payload
from workflow_catalog import release_app_paths

TOOL = Path(__file__).resolve().parent


def verify_compiled_payload(manifest, expected_manifest, entries):
    """Compare the archive with a fresh compile, including optional runtime modules."""
    if manifest["apps"] != expected_manifest["apps"]:
        raise ValueError("Archived App definitions or source fingerprints differ from the release checkout")
    if manifest.get("dependencies") != expected_manifest["dependencies"]:
        raise ValueError("Release dependencies differ from the source lock")
    if (manifest.get("payloadFolder") != expected_manifest.get("payloadFolder")
            or manifest["schema"] != expected_manifest["schema"]):
        raise ValueError("Archive layout differs from the release source")
    folder = manifest.get("payloadFolder")
    prefix = f"{folder}/" if folder else ""
    payload = manifest["payloadSha256"]
    if "embeddedRuntime" in manifest and manifest["embeddedRuntime"].get("target") != "macos-arm64":
        uv_members = {prefix + name for name in uv_project_files}
        entries = {name: data for name, data in entries.items() if name not in uv_members}
    for name, data in entries.items():
        if payload.get(name) != sha256(data).hexdigest():
            raise ValueError(f"Archived {name} differs from the release source")
    # Wheel licenses and metadata are supplied by the locked wheels on each host.
    wheel_licenses = tuple(f"{prefix}LICENSES/{name}/" for name in expected_manifest["dependencies"])
    extra = sorted(name for name in payload.keys() - entries.keys() if not name.startswith(wheel_licenses))
    if extra:
        raise ValueError(f"Unexpected release payload: {', '.join(extra)}")


def verify_dependency_metadata(archive, prefix, manifest):
    parser = BytesHeaderParser()
    for name, version in manifest["dependencies"].items():
        folder = manifest.get("payloadFolder")
        member = dependency_metadata_path(name)
        if folder:
            member = f"{folder}/{member}"
        if member not in manifest["payloadSha256"]:
            raise ValueError(f"Missing locked dependency metadata: {name}")
        metadata = parser.parsebytes(archive.read(prefix + member))
        names = metadata.get_all("Name", ())
        versions = metadata.get_all("Version", ())
        if len(names) != 1 or len(versions) != 1:
            raise ValueError(f"Invalid dependency metadata: {name}")
        normalized = re.sub(r"[-_.]+", "-", names[0].lower())
        if normalized != name.lower() or versions[0] != version:
            raise ValueError(f"Dependency metadata differs from the target lock: {name}")


def verify_release(archives, tag, commit, *, mat_objects=False, portable_only=False):
    @cache
    def expected_payload(app_paths):
        roots = [TOOL.parents[1] / "apps" / path for path in app_paths]
        manifest, entries, _ = compile_payload(roots, mat_objects=mat_objects)
        if manifest["sourceCommit"] != commit:
            raise ValueError("Release verifier checkout does not match the requested commit")
        if ("mat-io" in manifest["dependencies"]) != mat_objects:
            raise ValueError("Unexpected MAT object dependency profile")
        return manifest, entries

    expected_python = MAT_OBJECTS_PYTHON if mat_objects else PYTHON
    paths = {archives / f"LabKit-Python-{tag}.zip": None}
    if not portable_only:
        paths.update({archives / f"LabKit-Python-{tag}-{label}.zip": target
                      for target, label in RELEASE_ARCHIVE_LABELS.items()})
    for path, expected_target in paths.items():
        app_paths = tuple(release_app_paths(mat_objects=mat_objects, with_runtime=expected_target is not None))
        expected_manifest, entries = expected_payload(app_paths)
        try:
            with ZipFile(path) as archive:
                name, = [name for name in archive.namelist()
                         if name.count("/") == 1 and name.endswith("/" + MANIFEST_NAME)]
                manifest = decode_manifest(archive.read(name))
                prefix = name.removesuffix(MANIFEST_NAME)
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
                    interpreter = runtime_entrypoint(expected_python, expected_target)
                    if folder := manifest.get("payloadFolder"):
                        interpreter = f"{folder}/{interpreter}"
                    if runtime.get("python") != expected_python or runtime["entrypoint"] != interpreter:
                        raise ValueError("Embedded interpreter differs from the selected Python profile")
                    info = archive.getinfo(prefix + interpreter)
                    mode = info.external_attr >> 16
                    if info.create_system != 3 or not stat.S_ISREG(mode):
                        raise ValueError("Embedded interpreter is not a regular file")
                    if expected_target != "windows-x64" and not mode & stat.S_IXUSR:
                        raise ValueError("Embedded interpreter is not executable")
                verify_payload(manifest, lambda entry: archive.open(prefix + entry))
                if manifest.get("sourceModified"):
                    raise ValueError("Archive was built from a modified LabKit checkout")
                if manifest.get("sourceCommit") != commit:
                    raise ValueError("Invalid release provenance")
                if manifest.get("releaseVersion") != tag:
                    raise ValueError("Archive version does not match the release tag")
                verify_compiled_payload(manifest, expected_manifest, entries)
                verify_dependency_metadata(archive, prefix, manifest)
        except (OSError, ValueError, KeyError, BadZipFile) as error:
            raise ValueError(f"{path.name}: {error}") from error
    return tuple(paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("tag")
    parser.add_argument("commit")
    parser.add_argument("--mat-objects", action="store_true",
                        help="verify the catalog including Apps requiring the MAT object profile")
    parser.add_argument("--portable-only", action="store_true", help="verify only the portable Python build")
    parser.add_argument("--print-paths", action="store_true", help="list verified archive paths")
    args = parser.parse_args()
    try:
        verified = verify_release(args.archives, args.tag, args.commit, mat_objects=args.mat_objects,
                                  portable_only=args.portable_only)
    except ValueError as error:
        parser.error(str(error))
    if args.print_paths:
        print(*verified, sep="\n")
