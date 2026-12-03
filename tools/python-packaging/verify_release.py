"""Check the published Python archive set against the source checkout before tagging."""
import argparse
from pathlib import Path
import sys
from zipfile import BadZipFile, ZipFile

TOOL = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOL / "target"))
from bundle_manifest import decode_manifest, verify_payload


def verify_release(archives, tag, commit):
    catalog = (TOOL / "coverage/workflow_apps.tsv").read_text(encoding="utf-8")
    expected_apps = {path.rsplit("/", 1)[-1] for suite, path, _ in
                     (line.split("\t") for line in catalog.splitlines()) if suite == "combined"}
    source = None
    for suffix, expected_target in (("", None), ("-macOS-arm64", "macos-arm64"), ("-Linux-arm64", "linux-arm64")):
        path = archives / f"LabKit-Python-{tag}{suffix}.zip"
        try:
            with ZipFile(path) as archive:
                name, = [name for name in archive.namelist()
                         if name.count("/") == 1 and name.endswith("/manifest.json")]
                manifest = decode_manifest(archive.read(name))
                prefix = name.removesuffix("manifest.json")
                verify_payload(manifest, lambda entry: archive.read(prefix + entry))
            if manifest.get("sourceCommit") != commit or set(manifest["apps"]) != expected_apps:
                raise ValueError("Invalid release provenance")
            if manifest.get("embeddedRuntime", {}).get("target") != expected_target:
                raise ValueError("Unexpected runtime target")
            # Wheel license text and distribution metadata can differ across hosts.
            executable = {entry: digest for entry, digest in manifest["payloadSha256"].items()
                          if not entry.startswith("LICENSES/")}
            payload = (executable, manifest["apps"])
            if not executable or source is not None and payload != source:
                raise ValueError("Python payload differs between release archives")
            source = payload
        except (OSError, ValueError, KeyError, BadZipFile) as error:
            raise ValueError(f"{path.name}: {error}") from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("tag")
    parser.add_argument("commit")
    args = parser.parse_args()
    try:
        verify_release(args.archives, args.tag, args.commit)
    except ValueError as error:
        parser.error(str(error))
