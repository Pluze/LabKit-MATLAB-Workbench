@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0launch.ps1" %*
if not errorlevel 1 exit /b 0
set "code=%errorlevel%"
if not "%~1"=="" exit /b %code%
if "%LABKIT_GUI_TEST_MODE%"=="hidden" exit /b %code%
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [void][System.Windows.MessageBox]::Show('Extract the entire LabKit ZIP and try again. First setup needs an internet connection. Your computer may restrict downloaded scripts.','LabKit could not open')"
exit /b %code%
