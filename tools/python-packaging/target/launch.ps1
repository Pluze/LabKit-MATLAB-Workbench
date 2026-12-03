$ErrorActionPreference = "Stop"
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
