$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$stage = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) "LabKit source $([guid]::NewGuid())")).FullName
$tool = Split-Path -Parent $PSScriptRoot
$root = (Resolve-Path (Join-Path $tool "../..")).Path
$previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
$previousPythonPath = $env:PYTHONPATH
$previousQtPlatform = $env:QT_QPA_PLATFORM
$previousBytecodeSetting = $env:PYTHONDONTWRITEBYTECODE
$previousLauncherHome = $env:LABKIT_LAUNCHER_HOME
try {
    $foreignEnvironment = Join-Path $stage "build-env"
    $env:UV_PROJECT_ENVIRONMENT = $foreignEnvironment
    $env:PYTHONPATH = $null
    $env:PYTHONDONTWRITEBYTECODE = "1"
    $env:QT_QPA_PLATFORM = "offscreen"
    Write-Host "Building four Apps from a LabKit source archive"
    $sourceCommit = git -C $root rev-parse HEAD
    $sourceArchive = Join-Path $stage "LabKit source.tar"
    $sourceTree = (New-Item -ItemType Directory -Path (Join-Path $stage "LabKit source")).FullName
    git -C $root archive --format=tar --output=$sourceArchive $sourceCommit
    tar -xf $sourceArchive -C $sourceTree
    $sourceTool = Join-Path $sourceTree "tools/python-packaging"
    uv sync --project $sourceTool --locked
    $pythonPath = if ($IsWindows) { "Scripts/python.exe" } else { "bin/python" }
    $buildPython = Join-Path $foreignEnvironment $pythonPath
    $previousPath = $env:PATH
    try {
        $env:PATH = Join-Path $stage "no-tools"
        & $buildPython "$sourceTool/package_labkit_app.py" `
            --app-root "$sourceTree/apps/electrochem/chrono_overlay" --app-root "$sourceTree/apps/electrochem/cic" `
            --app-root "$sourceTree/apps/electrochem/vt_resistance" --app-root "$sourceTree/apps/dic/dic_preprocess" `
            --bundle-label WORKFLOW-SMOKE --output-dir $stage
        & $buildPython "$sourceTool/coverage/verify_independent_app.py"
    } finally {
        $env:PATH = $previousPath
    }
    if (-not (git -C $root status --porcelain --untracked-files=normal)) {
        Write-Host "Comparing the archive build with the same Apps built from the checkout"
        $checkoutOutput = Join-Path $stage "checkout"
        & $buildPython "$tool/package_labkit_app.py" `
            --app-root "$root/apps/electrochem/chrono_overlay" --app-root "$root/apps/electrochem/cic" `
            --app-root "$root/apps/electrochem/vt_resistance" --app-root "$root/apps/dic/dic_preprocess" `
            --bundle-label WORKFLOW-SMOKE --output-dir $checkoutOutput
        $archiveHash = (Get-FileHash -LiteralPath "$stage/LabKit-Python-WORKFLOW-SMOKE.zip").Hash
        $checkoutHash = (Get-FileHash -LiteralPath "$checkoutOutput/LabKit-Python-WORKFLOW-SMOKE.zip").Hash
        if ($archiveHash -cne $checkoutHash) {
            throw "Source archive and checkout builds differ"
        }
    }
    Expand-Archive -LiteralPath "$stage/LabKit-Python-WORKFLOW-SMOKE.zip" -DestinationPath $stage
    $bundle = Join-Path $stage "LabKit Python WORKFLOW-SMOKE"
    $manifest = Get-Content -LiteralPath "$bundle/manifest.json" -Raw | ConvertFrom-Json
    if ($manifest.sourceCommit -cne $sourceCommit) {
        throw "Bundle sourceCommit does not match the exported LabKit revision"
    }
    $env:PYTHONPATH = $stage
    Set-Content -LiteralPath "$stage/sitecustomize.py" -Value 'open("ambient-imported", "w").close()'
    Push-Location -LiteralPath $stage
    try {
        $env:LABKIT_LAUNCHER_HOME = Join-Path $stage "launcher-home"
        $env:PATH = (New-Item -ItemType Directory -Path "$stage/shell-path").FullName
        try {
            foreach ($name in @("python", "py", "uv", "conda")) {
                if (Get-Command $name -CommandType Application -ErrorAction SilentlyContinue) {
                    throw "$name leaked onto the test PATH"
                }
            }
            & "$bundle/launch.ps1" --check
            if ($LASTEXITCODE -ne 0 -or
                -not (Test-Path -LiteralPath "$env:LABKIT_LAUNCHER_HOME/bin/uv.exe")) {
                throw "Clean PATH bootstrap or packaged launcher integrity check failed"
            }
        } finally {
            $env:PATH = $previousPath
        }
        $listed = & "$bundle/launch.ps1" --list
        $listedIds = @($listed | ForEach-Object { ($_ -split ' ', 2)[0] })
        if ($LASTEXITCODE -ne 0 -or ($listedIds -join ',') -ne 'chrono_overlay,cic,dic_preprocess,vt_resistance') {
            throw "Packaged launcher did not list the four selected Apps: $listed"
        }
        & "$bundle/launch.ps1" unknown_app
        if ($LASTEXITCODE -ne 2 -or $PWD.Path -ne $stage) {
            throw "Packaged launcher did not forward the argument error or restore the working directory"
        }
        & "$bundle/launch.ps1" --prepare
        if ($LASTEXITCODE -ne 0) { throw "Packaged launcher environment setup failed" }
        if ($env:UV_PROJECT_ENVIRONMENT -ne $foreignEnvironment -or
            (Test-Path Env:UV_NO_PROJECT) -or
            -not (Test-Path -LiteralPath "$bundle/app/.venv/pyvenv.cfg") -or
            (Test-Path -LiteralPath "$bundle/ambient-imported")) {
            throw "Packaged launcher did not isolate its environment or restore the caller's environment"
        }
    } finally {
        Pop-Location
    }

    Remove-Item Env:UV_PROJECT_ENVIRONMENT
    Remove-Item Env:PYTHONPATH
    Push-Location -LiteralPath "$bundle/app"
    try {
        uv run --locked python -c 'import runpy, sys; sys.path.insert(0, "labkit"); sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' `
            "$PSScriptRoot/probe_chrono_import.py" "$PSScriptRoot/synthetic-pulse.DTA"
        uv run --locked python -c 'import runpy, sys; sys.path.insert(0, "labkit"); sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' `
            "$PSScriptRoot/verify_pulse_bundle.py" "$PSScriptRoot/synthetic-pulse.DTA" "$PSScriptRoot/references"
        uv run --locked python -c 'import runpy, sys; sys.path.insert(0, "labkit"); sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' `
            "$PSScriptRoot/verify_dic_preprocess_bundle.py"
    } finally {
        Pop-Location
    }

    $env:UV_PROJECT_ENVIRONMENT = Join-Path $stage "object-build-env"
    $env:PYTHONPATH = $sourceTool
    uv run --project $sourceTool --locked python "$sourceTool/coverage/verify_public_bundle.py"
    Remove-Item Env:PYTHONPATH

    foreach ($row in Get-Content -LiteralPath "$PSScriptRoot/workflow_apps.tsv") {
        $suite, $path, $probe = $row -split "`t"
        if ($suite -notin @("candidate", "mat-objects", "video-source")) { continue }
        $slug = (($path -split '/')[-1] -replace '_', '-').ToUpperInvariant()
        $profileOptions = @()
        $builderOptions = @()
        $suffix = ""
        $env:UV_PROJECT_ENVIRONMENT = $foreignEnvironment
        if ($suite -ne "candidate") {
            $env:UV_PROJECT_ENVIRONMENT = Join-Path $stage "object-build-env"
            $profileOptions = @("--python", "3.13.18", "--no-build", "--group", "mat-objects")
            $builderOptions = @("--mat-objects")
            $suffix = "-mat-objects"
        }
        if ($suite -eq "video-source") { $profileOptions += @("--group", "video") }
        Write-Host "Verifying the $slug source bundle"
        uv run --project $sourceTool --locked @profileOptions python "$sourceTool/package_labkit_app.py" `
            --app-root "$sourceTree/apps/$path" @builderOptions --output-dir $stage
        Expand-Archive -LiteralPath "$stage/LabKit-Python-$slug$suffix.zip" -DestinationPath $stage
        $standaloneBundle = Join-Path $stage "LabKit Python $slug"
        $runtimeGroups = @()
        $standaloneManifest = Get-Content -LiteralPath "$standaloneBundle/manifest.json" -Raw | ConvertFrom-Json
        foreach ($group in $standaloneManifest.apps.PSObject.Properties.Value.dependencyGroups) {
            $runtimeGroups += @("--group", $group)
        }
        & "$standaloneBundle/launch.ps1" --check
        if ($LASTEXITCODE -ne 0) { throw "$slug launcher integrity check failed" }
        $env:UV_PROJECT_ENVIRONMENT = Join-Path $standaloneBundle "app/.venv"
        Push-Location -LiteralPath "$standaloneBundle/app"
        try {
            uv run --locked @profileOptions @runtimeGroups `
                python -c 'import runpy, sys; sys.path.insert(0, "labkit"); sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' `
                (Join-Path $PSScriptRoot $probe)
        } finally {
            Pop-Location
        }
    }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
    $env:PYTHONPATH = $previousPythonPath
    $env:QT_QPA_PLATFORM = $previousQtPlatform
    $env:PYTHONDONTWRITEBYTECODE = $previousBytecodeSetting
    $env:LABKIT_LAUNCHER_HOME = $previousLauncherHome
    Remove-Item -LiteralPath $stage -Recurse -Force
}
