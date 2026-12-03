# Shared App selection and extracted-package checks for CI and release builds.
coverage=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=$(dirname "$coverage")
root=$(cd "$tool/../.." && pwd)

workflow_apps=(chrono_overlay cic csc dic_postprocess vt_resistance)
workflow_slug=CHRONO-OVERLAY-CIC-CSC-DIC-POSTPROCESS-VT-RESISTANCE
workflow_roots=()
for app in "${workflow_apps[@]}"; do
    family=electrochem
    if [ "$app" = dic_postprocess ]; then family=dic; fi
    workflow_roots+=(--app-root "$root/apps/$family/$app")
done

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
