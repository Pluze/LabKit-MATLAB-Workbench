$ErrorActionPreference = "Stop"
# Forward the native exit status even when the caller treats it as an exception.
$PSNativeCommandUseErrorActionPreference = $false
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "runtime")) {
    Write-Error "This archive contains a Unix runtime. Use launch.sh on the platform named in manifest.json." -ErrorAction Continue
    exit 126
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required. Install it and make it available on PATH." -ErrorAction Continue
    exit 127
}
Push-Location -LiteralPath $PSScriptRoot
$previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
try {
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $PSScriptRoot ".venv"
    & uv run --locked python -E -s -B launcher.py @args
    $code = $LASTEXITCODE
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
    Pop-Location
}
exit $code
