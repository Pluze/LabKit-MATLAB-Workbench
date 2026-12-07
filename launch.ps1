$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'Use launch.sh on macOS or Linux.'
}
$runtime = Join-Path $PSScriptRoot 'app/runtime'
$python = Join-Path $runtime 'python.exe'
$embedded = Test-Path -LiteralPath $runtime -PathType Container
if ($embedded -and -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error 'Embedded Python is missing or incompatible with this host. Use the platform named in manifest.json.' -ErrorAction Continue
    exit 126
}

function Test-LabKitUv {
    param([string]$Executable, [string]$Version)
    if (!$Executable) { return $false }
    $output = & $Executable --version 2>$null
    return $LASTEXITCODE -eq 0 -and $output -match ('^uv ' + [regex]::Escape($Version) + '( |$)')
}

function Get-LabKitUv {
    param([string]$Folder)
    $version = '0.13.10'
    $destination = Join-Path $Folder 'uv.exe'
    if ((Test-Path -LiteralPath $destination -PathType Leaf) -and (Test-LabKitUv $destination $version)) {
        return $destination
    }
    $system = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($system -and (Test-LabKitUv $system.Source $version)) {
        return $system.Source
    }
    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($arch -ne 'AMD64') { throw 'The LabKit Windows shell bootstrap requires Windows x64.' }
    if ($env:UV_OFFLINE -match '^(1|true|yes|on)$') {
        throw "Preparing uv $version requires internet access on first use."
    }
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    $stage = Join-Path $Folder ('.uv-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    $securityProtocol = [Net.ServicePointManager]::SecurityProtocol
    try {
        $asset = 'uv-x86_64-pc-windows-msvc.zip'
        # Release asset SHA-256 from astral-sh/uv 0.13.10.
        $digest = '297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683'
        $archive = Join-Path $stage $asset
        Write-Host "Preparing LabKit's uv $version in $Folder ..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$version/$asset" -OutFile $archive
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $digest) {
            throw 'The uv download failed its SHA-256 check.'
        }
        Expand-Archive -LiteralPath $archive -DestinationPath $stage
        Move-Item -LiteralPath (Join-Path $stage 'uv.exe') -Destination $destination -Force
        return $destination
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $securityProtocol
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}

$processVariables = 'PYTHONHOME', 'PYTHONPATH', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH',
    'VIRTUAL_ENV', 'CONDA_PREFIX', 'UV_PROJECT_ENVIRONMENT', 'UV_PYTHON', 'UV_NO_SYNC',
    'UV_NO_MANAGED_PYTHON', 'UV_SYSTEM_PYTHON', 'UV_NO_PROJECT', 'UV_PYTHON_PREFERENCE',
    'LABKIT_LAUNCHER_HOME', 'UV_MANAGED_PYTHON', 'UV_PYTHON_INSTALL_DIR', 'UV_CACHE_DIR', 'PATH'
$original = @{}
foreach ($name in $processVariables) {
    $original[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
Push-Location -LiteralPath $PSScriptRoot
try {
    foreach ($name in 'PYTHONHOME', 'PYTHONPATH', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH') {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
    if ($embedded) {
        & $python -E -s -B launcher.py --prepared @args
    } else {
        if (-not (Test-Path -LiteralPath 'launcher.py' -PathType Leaf)) {
            throw 'Place this script beside launcher.py or start from the root of the extracted LabKit ZIP.'
        }
        $labkitHome = if ($env:LABKIT_LAUNCHER_HOME) { $env:LABKIT_LAUNCHER_HOME } else { Join-Path $HOME '.labkit' }
        $labkitHome = [System.IO.Path]::GetFullPath($labkitHome)
        $uv = Get-LabKitUv (Join-Path $labkitHome 'bin')
        $version = '3.14'
        if (Test-Path -LiteralPath 'app/.python-version' -PathType Leaf) {
            $version = Get-Content -LiteralPath 'app/.python-version' -TotalCount 1
        } elseif (Test-Path -LiteralPath 'tools/python-packaging/.python-version' -PathType Leaf) {
            $version = Get-Content -LiteralPath 'tools/python-packaging/.python-version' -TotalCount 1
        }
        foreach ($name in 'VIRTUAL_ENV', 'CONDA_PREFIX', 'UV_PROJECT_ENVIRONMENT', 'UV_PYTHON',
                 'UV_NO_SYNC', 'UV_NO_MANAGED_PYTHON', 'UV_SYSTEM_PYTHON', 'UV_NO_PROJECT', 'UV_PYTHON_PREFERENCE') {
            Remove-Item "Env:$name" -ErrorAction SilentlyContinue
        }
        $env:LABKIT_LAUNCHER_HOME = $labkitHome
        $env:UV_MANAGED_PYTHON = '1'
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $labkitHome 'python'
        $env:UV_CACHE_DIR = Join-Path $labkitHome 'uv-cache'
        $env:PATH = (Split-Path -Parent $uv) + [IO.Path]::PathSeparator + $env:PATH
        & $uv run --no-project --managed-python --python $version python -E -s -B launcher.py @args
    }
    $code = $LASTEXITCODE
} finally {
    Pop-Location
    foreach ($name in $processVariables) {
        if ($null -eq $original[$name]) {
            Remove-Item "Env:$name" -ErrorAction SilentlyContinue
        } else {
            [Environment]::SetEnvironmentVariable($name, $original[$name], 'Process')
        }
    }
}
exit $code
