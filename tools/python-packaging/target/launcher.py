"""Launch an App from its LabKit Python bundle."""

import argparse
from collections import Counter
from importlib import import_module
import json
from pathlib import Path

from bundle_manifest import MANIFEST_NAME, decode_manifest, verify_payload

ROOT = Path(__file__).resolve().parent


def open_app(app_info):
    """Create an App window in the current Qt application."""
    from declared_runtime import declared_window

    document = json.loads((ROOT / app_info["declaration"]).read_text(encoding="utf-8"))
    compiled = import_module(app_info["module"])
    window = declared_window(document, compiled.ENTRIES)
    window.resize(1100, 720)
    return window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    try:
        manifest = decode_manifest((ROOT / MANIFEST_NAME).read_bytes())
    except (OSError, ValueError) as error:
        parser.error(f"Cannot read bundle manifest: {error}")
    apps = manifest["apps"]
    parser.add_argument("app", choices=apps, nargs="?")
    parser.add_argument("--list", action="store_true", help="list bundled Apps")
    parser.add_argument("--version", action="store_true", help="print release version and source commit")
    parser.add_argument("--check", action="store_true", help="verify extracted package payload fingerprints")
    args = parser.parse_args()
    if args.check or not (args.list or args.version):
        try:
            count = verify_payload(manifest, lambda name: (ROOT / name).open("rb"),
                                   include_runtime=args.check)
        except ValueError as error:
            parser.error(str(error))
    if args.check:
        print(f"PASS {count} bundle payload files")
        return 0
    if args.list:
        for app_id, app_info in apps.items():
            print(app_id, app_info["version"])
        return 0
    if args.version:
        version = [manifest[key] for key in ("releaseVersion", "sourceCommit") if key in manifest]
        if manifest.get("sourceModified"):
            version.append("(modified checkout)")
        print(*version)
        return 0

    from PySide6 import QtWidgets as W

    app = W.QApplication([])
    selected = args.app
    if selected is None:
        labels = {app_id: f"{info.get('displayName') or app_id} · {info['version']}"
                  for app_id, info in apps.items()}
        counts = Counter(labels.values())
        choices = {f"{label} ({app_id})" if counts[label] > 1 else label: app_id
                   for app_id, label in labels.items()}
        release = manifest.get("releaseVersion")
        title = f"LabKit Python {release}" if release else "LabKit Python"
        choice, accepted = W.QInputDialog.getItem(
            None, title, "App", sorted(choices, key=str.casefold), editable=False)
        if not accepted:
            return 0
        selected = choices[choice]
    window = open_app(apps[selected])
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
