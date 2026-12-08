param([Parameter(Mandatory)][string]$Archive, [switch]$Devices)

$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$stage = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) "LabKit runtime $([guid]::NewGuid())")).FullName
$previous = @{}
foreach ($key in @("PATH", "HOME", "USERPROFILE", "QT_QPA_PLATFORM", "QT_QPA_FONTDIR", "UV_OFFLINE", "UV_PROJECT_ENVIRONMENT")) {
    $previous[$key] = Get-Item -LiteralPath "Env:$key" -ErrorAction SilentlyContinue
}
try {
    Expand-Archive -LiteralPath (Resolve-Path -LiteralPath $Archive).Path -DestinationPath "$stage/extracted"
    $folders = @(Get-ChildItem -LiteralPath "$stage/extracted" -Directory)
    if ($folders.Count -ne 1) { throw "Expected one extracted bundle directory" }
    Move-Item -LiteralPath $folders[0].FullName -Destination "$stage/Relocated LabKit"
    $bundle = Join-Path $stage "Relocated LabKit"
    $manifest = Get-Content -LiteralPath "$bundle/manifest.json" -Raw | ConvertFrom-Json
    if ($manifest.embeddedRuntime.target -ne "windows-x64" -or $manifest.embeddedRuntime.entrypoint -ne "app/runtime/python.exe") {
        throw "Expected embedded Windows x64 Python"
    }
    $python = Join-Path $bundle $manifest.embeddedRuntime.entrypoint
    $emptyHome = (New-Item -ItemType Directory -Path "$stage/empty home").FullName
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $env:HOME = $emptyHome
    $env:USERPROFILE = $emptyHome
    $env:UV_OFFLINE = "1"
    $env:QT_QPA_PLATFORM = "offscreen"
    # The offscreen FreeType backend does not enumerate installed Windows fonts.
    $env:QT_QPA_FONTDIR = Join-Path $env:SystemRoot "Fonts"
    $env:UV_PROJECT_ENVIRONMENT = "$stage/foreign environment"
    foreach ($command in @("uv", "matlab", "octave")) {
        if (Get-Command $command -ErrorAction SilentlyContinue) { throw "$command leaked onto the test PATH" }
    }
    Push-Location -LiteralPath $stage
    try {
        & "$bundle/launch.ps1" --prepare
        if ($LASTEXITCODE -ne 0) { throw "Embedded runtime preparation failed" }
        & "$bundle/launch.ps1" --check
        if ($LASTEXITCODE -ne 0) { throw "Packaged launcher integrity check failed" }
        $listed = & "$bundle/launch.ps1" --list
        $actual = @($listed | ForEach-Object { ($_ -split " ", 2)[0] })
        $expected = @($manifest.apps.PSObject.Properties.Name)
        if ($Devices -and ($expected -join ",") -cne "mark10_monitor,ni_dmm_recorder") {
            throw "Expected the Mark-10 and NI-DMM recorder in the device bundle"
        }
        if ($LASTEXITCODE -ne 0 -or ($actual -join ",") -cne ($expected -join ",") -or
            $PWD.Path -ne $stage -or $env:UV_PROJECT_ENVIRONMENT -ne "$stage/foreign environment") {
            throw "Packaged launcher list or caller isolation failed"
        }
    } finally {
        Pop-Location
    }
    if ((Test-Path -LiteralPath "$bundle/app/.venv") -or (Test-Path -LiteralPath "$stage/foreign environment")) {
        throw "The embedded launcher tried to create an environment"
    }
    Push-Location -LiteralPath "$bundle/app"
    try {
        & $python -E -s -B -c @'
import platform
import sys
from pathlib import Path

import numpy
from PySide6.QtWidgets import QApplication

sys.path.insert(0, "..")
from launcher import ROOT, decode_manifest, open_app

runtime = ROOT / "app" / "runtime"
assert platform.machine() == "AMD64"
assert Path(sys.base_prefix).resolve() == runtime.resolve()
assert Path(numpy.__file__).resolve().is_relative_to(runtime)
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
app = QApplication([])
for app_id, info in manifest["apps"].items():
    window = open_app(info)
    assert not window.isVisible()
    window.close()
    print(f"PASS hidden Launcher startup and close: {app_id}")
'@
        $run = 'import os, runpy, sys; sys.path.insert(0, "labkit"); sys.argv.pop(0); sys.path.append(os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0], run_name="__main__")'
        if ($Devices) {
            & $python -E -s -B -c $run "$PSScriptRoot/verify_nidmm_bundle.py" $bundle --expect-windows-no-driver
            return
        }
        & $python -E -s -B -c $run "$PSScriptRoot/probe_chrono_import.py" "$PSScriptRoot/synthetic-pulse.DTA"
        & $python -E -s -B -c $run "$PSScriptRoot/verify_csc_import.py" "$PSScriptRoot/references/cvct normal.DTA" "$PSScriptRoot/references"
        & $python -E -s -B -c $run "$PSScriptRoot/verify_pulse_bundle.py" "$PSScriptRoot/synthetic-pulse.DTA" "$PSScriptRoot/references"
        & $python -E -s -B -c $run "$PSScriptRoot/verify_dic_bundle.py" "$PSScriptRoot/references/dic"
        foreach ($row in Get-Content -LiteralPath "$PSScriptRoot/workflow_apps.tsv") {
            $suite, $appPath, $script = $row -split "`t", 3
            $appId = ($appPath -split "/")[-1]
            if ($suite -in @("standalone", "mat-objects") -and $expected -ccontains $appId) {
                & $python -E -s -B -c $run (Join-Path $PSScriptRoot $script)
            }
        }
    } finally {
        Pop-Location
    }
} finally {
    foreach ($key in $previous.Keys) {
        if ($null -eq $previous[$key]) {
            Remove-Item -LiteralPath "Env:$key" -ErrorAction SilentlyContinue
        } else {
            Set-Item -LiteralPath "Env:$key" -Value $previous[$key].Value
        }
    }
    Remove-Item -LiteralPath $stage -Recurse -Force
}
