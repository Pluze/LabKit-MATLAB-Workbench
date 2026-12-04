# Shared App selection and extracted-package checks for CI and release builds.
coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=$(dirname "$coverage")
root=$(cd "$tool/../.." && pwd)

workflow_catalog="$coverage/workflow_apps.tsv"
workflow_apps=()
workflow_roots=()
workflow_slug=""
standalone_workflow_apps=()
release_roots=()
release_apps=()
release_slug=""

workflow_app_path() {
    awk -v app="$1" '$1 == "standalone" && $2 ~ ("/" app "$") { print $2; found=1 } END { exit !found }' "$workflow_catalog"
}

standalone_slug() {
    printf '%s' "$1" | tr '[:lower:]_' '[:upper:]-'
}

verify_standalone_workflow() {
    local path script
    path=$(workflow_app_path "$1")
    shift
    script=$(awk -v path="$path" '$1 == "standalone" && $2 == path { print $3 }' "$workflow_catalog")
    "$@" -c 'import os, runpy, sys; sys.argv.pop(0); sys.path.append(os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0], run_name="__main__")' \
        "$coverage/$script"
}

while IFS=$'\t' read -r suite path _; do
    app=${path##*/}
    release_roots+=(--app-root "$root/apps/$path")
    case "$suite" in
        combined)
            workflow_apps+=("$app")
            workflow_roots+=(--app-root "$root/apps/$path")
            workflow_slug="${workflow_slug:+$workflow_slug-}$(standalone_slug "$app")"
            ;;
        standalone) standalone_workflow_apps+=("$app") ;;
        *) echo "Invalid Python workflow suite: $suite" >&2; return 2 ;;
    esac
done < "$workflow_catalog"

# Package ordering follows the builder's sorted App IDs.
while IFS= read -r app; do
    release_apps+=("$app")
    release_slug="${release_slug:+$release_slug-}$(standalone_slug "$app")"
done <<< "$(printf '%s\n' "${workflow_apps[@]}" "${standalone_workflow_apps[@]}" | LC_ALL=C sort)"

bundle_dependency_groups() {
    python3 - "$1" <<'PYTHON'
import json
from pathlib import Path
import sys

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
groups = {group for app in manifest["apps"].values() for group in app["dependencyGroups"]}
print("\n".join(sorted(groups)))
PYTHON
}

verify_release_workflows() {
    local stage=$1 app
    shift
    verify_packaged_workflows all "$stage" "$@"
    for app in "${standalone_workflow_apps[@]}"; do
        verify_standalone_workflow "$app" "$@"
    done
}

verify_packaged_list() {
    local listed=$1 expected
    shift
    printf '%s\n' "$listed"
    expected=$(printf '%s\n' "$@")
    test "$(printf '%s\n' "$listed" | awk '{print $1}')" = "$expected"
}

verify_dic_workflow() {
    local fixtures=$1
    shift
    "$@" -c 'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' \
        "$coverage/verify_dic_bundle.py" "$fixtures"
}

verify_packaged_workflows() {
    local suite=$1 stage=$2 script fixture reference="$coverage/references"
    shift 2
    cp "$coverage/synthetic-pulse.DTA" "$stage/synthetic-pulse.DTA"
    cp "$reference/cvct normal.DTA" "$stage/cvct normal.DTA"
    for script in probe_chrono_import.py verify_csc_import.py verify_pulse_bundle.py; do
        if [ "$suite" != all ] && [ "$script" != probe_chrono_import.py ]; then
            continue
        fi
        case "$script" in
            probe_chrono_import.py) fixture="$stage/synthetic-pulse.DTA" ;;
            verify_csc_import.py) fixture="$stage/cvct normal.DTA" ;;
            verify_pulse_bundle.py) fixture="$stage/synthetic-pulse.DTA" ;;
        esac
        # The command starts inside the extracted bundle. Keep that directory
        # first on the import path while running the external test script.
        "$@" -c 'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' \
            "$coverage/$script" "$fixture" "$reference"
    done
    if [ "$suite" = all ]; then
        verify_dic_workflow "$reference/dic" "$@"
    fi
}
