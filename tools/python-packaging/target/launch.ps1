$ErrorActionPreference = "Stop"
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "runtime")) {
    Write-Error "This archive contains a macOS ARM64 runtime." -ErrorAction Continue
    exit 126
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required. Install it and make it available on PATH." -ErrorAction Continue
    exit 127
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & uv run --locked python launcher.py @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
