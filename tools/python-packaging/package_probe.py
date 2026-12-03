"""Build a deterministic, selected-App experiment archive from generated artifacts."""
import argparse
from importlib.metadata import distribution
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

folder = Path(__file__).resolve().parent
root = folder.parents[1]
deps = ("numpy", "PySide6-Essentials", "shiboken6")
shared = {"workbench.py", "snapshot_runtime.py", "plot_runtime.py", "dta_tables.py",
          "matlab_subset.py", "sdk_links.py", "declared_runtime.py", "file_panels.py", "dialog_runtime.py"}
chrono_runtime = {"chrono.py", "dta_link.py"}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--app-root", type=Path, action="append", default=[],
                    help="derive the declaration directly from one trusted App source folder")
parser.add_argument("--declared", nargs=2, action="append", default=[],
                    metavar=("DECLARATION", "SOURCE_ROOT"))
parser.add_argument("--output-dir", type=Path, default=root / "artifacts" / "python-packaging" / "bundles")
args = parser.parse_args()
if not args.declared and not args.app_root:
    parser.error("Select one or more declarations")
source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
manifest = {"schema": 1, "sourceCommit": source, "experiment": True, "apps": {},
            "dependencies": {name: distribution(name).version for name in deps},
            "verifiedTargetEvidence": "See tools/python-packaging/README.md"}
runtime = set(shared)
compiled_entries = {}
from declaration_plan import source_plan
from declared_package import compile_declared
from translate_ast import TranslationError

for declaration_path, source_root in [*args.declared, *((None, folder) for folder in args.app_root)]:
    source_root = Path(source_root).resolve()
    try:
        document = (json.loads(Path(declaration_path).read_text(encoding="utf-8"))
                    if declaration_path is not None else source_plan(source_root, source))
        if document["commit"] != source:
            parser.error("Re-extract the declaration for this LabKit source commit")
        app, declaration, code, closure = compile_declared(document, source_root)
    except TranslationError as error:
        parser.error(str(error))
    if app in manifest["apps"]:
        parser.error(f"Duplicate App identifier: {app}")
    name, module = f"{app}.json", f"compiled_{app}"
    manifest["apps"][app] = {"version": declaration["definition"]["AppVersion"], "declaration": name,
                            "module": module, "mode": "declared", "functions": len(closure)}
    compiled_entries[name] = json.dumps(declaration, sort_keys=True).encode()
    compiled_entries[f"{module}.py"] = code.encode()
if any(b"_m_sdk.load_dta_file(" in code for code in compiled_entries.values()):
    runtime.update(chrono_runtime)
entries = {name: (folder / name).read_bytes() for name in runtime}
entries.update(compiled_entries)
entries.update({file.name: file.read_bytes() for file in (folder / "target").iterdir()
                if file.is_file()})
entries["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
entries["LICENSES/LabKit.txt"] = (root / "LICENSE").read_bytes()
for name in deps:
    wheel = distribution(name)
    for file in wheel.files:
        parts = file.parts
        if ".dist-info" in parts[0] and len(parts) > 1 and (
                parts[1].lower().startswith(("license", "notice", "copying"))):
            entries[f"LICENSES/{name}/{'/'.join(parts[1:])}"] = wheel.locate_file(file).read_bytes()
    entries[f"LICENSES/{name}/METADATA.txt"] = wheel.read_text("METADATA").encode()

slug = "-".join(app.upper().replace("_", "-") for app in sorted(manifest["apps"]))
destination = args.output_dir / f"LabKit-Python-{slug}-experiment.zip"
destination.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
    for name, contents in sorted(entries.items()):
        member = ZipInfo(f"LabKit Python {slug}/{name}")
        member.external_attr = (0o100755 if name == "launch.sh" else 0o100644) << 16
        archive.writestr(member, contents, compress_type=ZIP_DEFLATED, compresslevel=9)
print(f"{destination.name}: {destination.stat().st_size} bytes, {len(entries)} files")
