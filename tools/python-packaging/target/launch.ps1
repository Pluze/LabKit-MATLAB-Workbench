$ErrorActionPreference = "Stop"
# Forward the native exit status even when the caller treats it as an exception.
$PSNativeCommandUseErrorActionPreference = $false
$runtime = Join-Path $PSScriptRoot "app/runtime"
$python = Join-Path $runtime "python.exe"
$embedded = Test-Path -LiteralPath $runtime -PathType Container
if ($embedded -and (-not $IsWindows -or -not (Test-Path -LiteralPath $python -PathType Leaf))) {
    Write-Error "Embedded Python is missing or incompatible with this host. Use the launch script on the platform named in manifest.json." -ErrorAction Continue
    exit 126
}
if (-not $embedded -and -not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required. Install it and make it available on PATH." -ErrorAction Continue
    exit 127
}
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($embedded) {
        & $python -E -s -B launcher.py --prepared @args
    } else {
        $version = Get-Content -LiteralPath "app/.python-version" -TotalCount 1
        & uv run --no-project --python $version python -E -s -B launcher.py @args
    }
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
