"""Fail CI for public Python preflight failures outside the known palette boundary."""
import json
import sys

PARULA_CALLS = {
    "labkit_FLIRThermal_app": "+labkit/+thermal/renderImage.m",
    "labkit_FigureStudio_app": "apps/labkit_core/figure_studio/+figure_studio/+colorEditing/layoutSection.m",
}


def verify(records, exit_status):
    apps = set()
    failures = []
    rejected = 0
    for row in records:
        app = row["app"]
        if app in apps:
            raise ValueError(f"Duplicate public preflight result for {app}")
        apps.add(app)
        if row["status"] == "pass":
            continue
        rejected += 1
        location = row.get("location", "").replace("\\", "/").rpartition(":")[0]
        if not (row["status"] == "fail" and row.get("phase") == "semantic"
                and row.get("code") == "unlinked-call" and row.get("symbol") == "parula"
                and location == PARULA_CALLS.get(app)):
            failures.append(app)
    if not apps:
        raise ValueError("Public Python preflight returned no results")
    if exit_status != int(bool(rejected)):
        raise ValueError("Public Python preflight exit status disagrees with its report")
    if failures:
        raise ValueError("Unexpected public Python preflight failures: " + ", ".join(failures))


if __name__ == "__main__":
    try:
        verify(map(json.loads, sys.stdin), int(sys.argv[1]))
    except (KeyError, ValueError) as error:
        sys.exit(str(error))
