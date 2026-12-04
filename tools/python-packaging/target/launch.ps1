$ErrorActionPreference = "Stop"
# Forward the native exit status even when the caller treats it as an exception.
$PSNativeCommandUseErrorActionPreference = $false
$runtime = Join-Path $PSScriptRoot "runtime"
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
$previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
try {
    if ($embedded) {
        & $python -E -s -B launcher.py @args
    } else {
        $env:UV_PROJECT_ENVIRONMENT = Join-Path $PSScriptRoot ".venv"
        & uv run --locked python -E -s -B launcher.py @args
    }
    $code = $LASTEXITCODE
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
    Pop-Location
}
exit $code
