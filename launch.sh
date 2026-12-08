#!/bin/sh
set -eu
cd "$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

unset PYTHONHOME PYTHONPATH QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH
if [ -d app/runtime ]; then
    if [ -f app/runtime/python.exe ]; then
        printf '%s\n' 'This archive contains Windows Python. Run launch.ps1 on Windows.' >&2
        exit 126
    fi
    python=./app/runtime/bin/python3.14
    if [ ! -x "$python" ]; then
        printf '%s\n' 'Bundled Python is missing or not executable. Extract the ZIP with permissions preserved.' >&2
        exit 126
    fi
    if [ "$(uname -s)" = Darwin ] &&
        /usr/bin/xattr -p com.apple.quarantine "$python" >/dev/null 2>&1 &&
        /usr/bin/codesign -dv "$python" 2>&1 | /usr/bin/grep -qx 'Signature=adhoc'; then
        if [ ! -f app/.python-version ] || [ ! -f app/pyproject.toml ] || [ ! -f app/uv.lock ]; then
            printf '%s\n' 'macOS has quarantined this embedded Python. Use the portable LabKit archive for this selection.' >&2
            exit 126
        fi
        printf '%s\n' 'macOS has quarantined the embedded Python. Preparing managed Python for this archive. First setup may need internet access.' >&2
        set -- --managed-runtime "$@"
    else
        exec "$python" -E -s -B launcher.py --prepared "$@"
    fi
fi

[ -f launcher.py ] || fail 'Place this script beside launcher.py or start from the root of the extracted LabKit ZIP.'
uv_version=0.13.10
labkit_home="${LABKIT_LAUNCHER_HOME:-$HOME/.labkit}"
mkdir -p "$labkit_home"
labkit_home="$(CDPATH='' cd -- "$labkit_home" && pwd)"
uv="$labkit_home/bin/uv"

compatible_uv() {
    [ -n "$1" ] && case "$("$1" --version 2>/dev/null)" in
        "uv $uv_version"|"uv $uv_version "*) return 0 ;;
        *) return 1 ;;
    esac
}

if ! compatible_uv "$uv"; then
    system_uv="$(command -v uv || true)"
    if compatible_uv "$system_uv"; then
        uv="$system_uv"
    else
        # Release asset SHA-256 values from astral-sh/uv 0.13.10.
        case "$(uname -s)-$(uname -m)" in
            Darwin-arm64) target=aarch64-apple-darwin; digest=e419bf07533bdbf48795fc793601c834dd79db57a8c49ce8e25cfe3a8639958d ;;
            Darwin-x86_64) target=x86_64-apple-darwin; digest=153e03197588204c04fc4c81cc4bafbfa4280222a385e4ee36a87aeec0ae63b4 ;;
            Linux-aarch64|Linux-arm64) target=aarch64-unknown-linux-gnu; digest=14590f644805a6234ffe071154340669e38137f38e60aa9629690119704107d2 ;;
            Linux-x86_64) target=x86_64-unknown-linux-gnu; digest=bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c ;;
            *) fail 'No LabKit shell bootstrap is available for this platform.' ;;
        esac
        case "${UV_OFFLINE:-0}" in
            1|true|yes|on) fail "Preparing uv $uv_version requires internet access on first use." ;;
        esac
        mkdir -p "$labkit_home/bin"
        stage="$(mktemp -d "$labkit_home/bin/.uv.XXXXXX")"
        trap 'rm -rf "$stage"' EXIT
        url="https://github.com/astral-sh/uv/releases/download/$uv_version/uv-$target.tar.gz"
        printf '%s\n' "Preparing LabKit's uv $uv_version in $labkit_home/bin …" >&2
        if command -v curl >/dev/null 2>&1; then
            curl --fail --silent --show-error --location "$url" --output "$stage/uv.tar.gz"
        elif command -v wget >/dev/null 2>&1; then
            wget --quiet --output-document="$stage/uv.tar.gz" "$url"
        else
            fail 'The first launch needs curl or wget to download uv.'
        fi
        if command -v sha256sum >/dev/null 2>&1; then
            checksum="$(sha256sum "$stage/uv.tar.gz")"
        elif command -v shasum >/dev/null 2>&1; then
            checksum="$(shasum -a 256 "$stage/uv.tar.gz")"
        else
            fail 'The first launch needs sha256sum or shasum to verify uv.'
        fi
        [ "${checksum%% *}" = "$digest" ] || fail 'The uv download failed its SHA-256 check.'
        tar -xzf "$stage/uv.tar.gz" -C "$stage" "uv-$target/uv"
        mv -f "$stage/uv-$target/uv" "$uv"
        rm -rf "$stage"
        trap - EXIT
    fi
fi

if [ -f app/.python-version ]; then
    version="$(cat app/.python-version)"
elif [ -f tools/python-packaging/.python-version ]; then
    version="$(cat tools/python-packaging/.python-version)"
else
    version=3.14
fi

unset VIRTUAL_ENV CONDA_PREFIX UV_PROJECT_ENVIRONMENT UV_PYTHON UV_NO_SYNC UV_NO_MANAGED_PYTHON UV_SYSTEM_PYTHON UV_NO_PROJECT UV_PYTHON_PREFERENCE
export LABKIT_LAUNCHER_HOME="$labkit_home"
export UV_MANAGED_PYTHON=1 UV_PYTHON_INSTALL_DIR="$labkit_home/python" UV_CACHE_DIR="$labkit_home/uv-cache"
export PATH="$(dirname "$uv"):$PATH"
exec "$uv" run --no-project --managed-python --python "$version" python -E -s -B launcher.py "$@"
