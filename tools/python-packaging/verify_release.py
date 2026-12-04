"""Check the published Python archive set against the source checkout before tagging."""
import argparse
from hashlib import sha256
from pathlib import Path
import stat
from zipfile import BadZipFile, ZipFile

from bundle_runtime import MAT_OBJECTS_PYTHON, PYTHON, RELEASE_ARCHIVE_LABELS, locked_versions, runtime_entrypoint
from package_probe import package_file_bytes, package_files, runtime_import_closure, runtime_root
from target.bundle_manifest import decode_manifest, payload_entries, verify_payload
from workflow_catalog import release_app_paths

TOOL = Path(__file__).resolve().parent


def verify_source_fingerprints(apps, app_paths, repository):
    """Match each declared App and SDK source fingerprint to the release checkout."""
    def verify_files(fingerprints, source_root):
        if not isinstance(fingerprints, dict) or not fingerprints:
            raise ValueError("Missing source fingerprints")

        def open_source(name):
            path = (source_root / name).resolve()
            if not path.is_relative_to(source_root) or path.suffix != ".m":
                raise ValueError(f"Invalid release source path: {name}")
            return path.open("rb")

        verify_payload({"payloadSha256": fingerprints}, open_source)

    for app, details in apps.items():
        try:
            verify_files(details.get("sourceSha256"), repository / "apps" / app_paths[app])
            if "sdkSourceSha256" in details:
                verify_files(details["sdkSourceSha256"], repository)
        except ValueError as error:
            raise ValueError(f"{app}: {error}") from error


def verify_app_assets(payload, app_roots):
    """Match packaged assets to regular files inside their owning App roots."""
    assets = {name: digest for name, digest in payload.items() if name.startswith("assets/")}
    roots = {key: path.resolve() for key, path in app_roots.items()}

    def open_asset(name):
        key, _, relative = name.removeprefix("assets/").partition("/")
        owner = roots.get(key)
        if owner is None or not relative:
            raise ValueError(f"Invalid release App asset path: {name}")
        path = owner / relative
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or linked release App asset: {name}")
        return path.open("rb")

    verify_payload({"payloadSha256": assets}, open_asset)


def verify_static_inputs(payload, groups):
    """Verify the packaged target and runtime files against the release checkout."""
    runtime = runtime_import_closure({runtime_root} | {
        name for name in payload if "/" not in name and name.endswith(".py") and (TOOL / name).is_file()
    })
    for name, source in package_files(runtime, groups).items():
        if name in (".python-version", "uv.lock"):
            continue
        if payload.get(name) != sha256(package_file_bytes(name, source, groups)).hexdigest():
            raise ValueError(f"Archived {name} differs from the release source")


def verify_release(archives, tag, commit, *, mat_objects=False):
    app_paths = {path.rsplit("/", 1)[-1]: path
                 for path in release_app_paths(mat_objects=mat_objects)}
    expected_apps = set(app_paths)
    repository = TOOL.parents[1]
    app_roots = {key: repository / "apps" / path for key, path in app_paths.items()}
    target_project = TOOL / "target"
    lock_hash = sha256((target_project / "uv.lock").read_bytes()).hexdigest()
    expected_python = MAT_OBJECTS_PYTHON if mat_objects else PYTHON
    python_pin = (f"{expected_python}\n".encode() if mat_objects
                  else (target_project / ".python-version").read_bytes())
    python_pin_hash = sha256(python_pin).hexdigest()
    reference = None
    paths = {archives / f"LabKit-Python-{tag}.zip": None}
    paths.update({archives / f"LabKit-Python-{tag}-{label}.zip": target
                  for target, label in RELEASE_ARCHIVE_LABELS.items()})
    for path, expected_target in paths.items():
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
                    interpreter = runtime_entrypoint(expected_python, expected_target)
                    if runtime.get("python") != expected_python or runtime["entrypoint"] != interpreter:
                        raise ValueError("Embedded interpreter differs from the selected Python profile")
                    info = archive.getinfo(prefix + interpreter)
                    mode = info.external_attr >> 16
                    if info.create_system != 3 or not stat.S_ISREG(mode):
                        raise ValueError("Embedded interpreter is not a regular file")
                    if expected_target != "windows-x64" and not mode & stat.S_IXUSR:
                        raise ValueError("Embedded interpreter is not executable")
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
            verify_static_inputs(manifest["payloadSha256"], groups)
            if reference is None:
                verify_source_fingerprints(manifest["apps"], app_paths, repository)
                verify_app_assets(manifest["payloadSha256"], app_roots)
            reference = payload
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
    parser.add_argument("--print-paths", action="store_true", help="list verified archive paths")
    args = parser.parse_args()
    try:
        verified = verify_release(args.archives, args.tag, args.commit, mat_objects=args.mat_objects)
    except ValueError as error:
        parser.error(str(error))
    if args.print_paths:
        print(*verified, sep="\n")
