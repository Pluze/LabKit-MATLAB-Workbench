"""Build a deterministic, selected-App experiment archive from generated artifacts."""
import argparse
from hashlib import sha256
from importlib.metadata import distribution
import json
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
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
parser.add_argument("--with-runtime", action="store_true",
                    help="include host-matched Python and dependencies (macOS or Linux ARM64)")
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
    source_files = set()
    try:
        document = (json.loads(Path(declaration_path).read_text(encoding="utf-8"))
                    if declaration_path is not None else source_plan(source_root, source, source_files=source_files))
        if document["commit"] != source:
            parser.error("Re-extract the declaration for this LabKit source commit")
        app, declaration, code, closure = compile_declared(document, source_root, source_files=source_files)
    except TranslationError as error:
        parser.error(str(error))
    if app in manifest["apps"]:
        parser.error(f"Duplicate App identifier: {app}")
    name, module = f"{app}.json", f"compiled_{app}"
    plan_bytes = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    manifest["apps"][app] = {"version": declaration["definition"]["AppVersion"], "declaration": name,
                            "module": module, "mode": "declared", "functions": len(closure),
                            "planOrigin": "reference" if declaration_path is not None else "source",
                            "planSha256": sha256(plan_bytes).hexdigest(),
                            "sourceSha256": {path.relative_to(source_root).as_posix():
                                             sha256(path.read_bytes()).hexdigest()
                                             for path in sorted(source_files)}}
    compiled_entries[name] = json.dumps(declaration, sort_keys=True).encode()
    compiled_entries[f"{module}.py"] = code.encode()
dta_calls = (b"_m_sdk.load_dta_file(", b"_m_sdk.get_dta_column(",
             b"_m_sdk.get_main_dta_curve(", b"_m_sdk.detect_dta_pulses(")
if any(call in code for call in dta_calls for code in compiled_entries.values()):
    runtime.update(chrono_runtime)
entries = {name: (folder / name).read_bytes() for name in runtime}
entries.update(compiled_entries)
entries.update({file.name: file.read_bytes() for file in (folder / "target").iterdir()
                if file.is_file()})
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
suffix = ""
if args.with_runtime:
    from bundle_runtime import PYTHON, prepare_runtime, runtime_target

    try:
        runtime_platform, _ = runtime_target()
    except ValueError as error:
        parser.error(str(error))
    manifest["embeddedRuntime"] = {"target": runtime_platform, "python": PYTHON,
                                   "entrypoint": "runtime/bin/python3.14"}
    suffix = f"-{runtime_platform}"
manifest["payloadSha256"] = {name: sha256(contents).hexdigest()
                             for name, contents in entries.items()}
entries["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
destination = args.output_dir / f"LabKit-Python-{slug}-experiment{suffix}.zip"
destination.parent.mkdir(parents=True, exist_ok=True)


def member(name, mode):
    entry = ZipInfo(f"LabKit Python {slug}/{name}")
    entry.create_system = 3
    entry.external_attr = (stat.S_IFREG | mode) << 16
    entry.compress_type = ZIP_DEFLATED
    return entry


with TemporaryDirectory(prefix="LabKit package ", dir=destination.parent) as temp:
    stage = Path(temp).resolve()
    try:
        embedded = prepare_runtime(folder / "target", stage) if args.with_runtime else None
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    candidate = stage / destination.name
    with ZipFile(candidate, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, contents in sorted(entries.items()):
            archive.writestr(member(name, 0o755 if name == "launch.sh" else 0o644), contents)
        if embedded is not None:
            for path in sorted(embedded.rglob("*")):
                if not path.is_file():
                    if path.is_symlink():
                        parser.error(f"Unsupported bundled runtime link: {path.name}")
                    continue
                resolved = path.resolve()
                if not resolved.is_relative_to(embedded):
                    parser.error(f"Bundled runtime file points outside its root: {path.name}")
                mode = 0o755 if resolved.stat().st_mode & stat.S_IXUSR else 0o644
                with resolved.open("rb") as infile, archive.open(
                        member(path.relative_to(stage).as_posix(), mode), "w") as outfile:
                    shutil.copyfileobj(infile, outfile)
        members = len(archive.namelist())
    candidate.replace(destination)
print(f"{destination.name}: {destination.stat().st_size} bytes, {members} files")
