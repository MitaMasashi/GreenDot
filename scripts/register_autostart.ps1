<#
.SYNOPSIS
    Register GreenDot to Windows Startup folder.
.PARAMETER StartNow
    Also launch GreenDot immediately after registration.
#>
[CmdletBinding()]
param(
    [switch]$StartNow
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonwPath = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"

if (-not (Test-Path -LiteralPath $PythonwPath)) {
    Write-Error "Virtual environment not found: $PythonwPath`nRun 'uv sync' in the project root first."
    exit 1
}

$StartupDir = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $StartupDir "GreenDot.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonwPath
$Shortcut.Arguments = "-m green_dot"
$Shortcut.WorkingDirectory = $ProjectRoot
$Shortcut.Description = "Keep Discord/Slack status active"
$Shortcut.Save()

Write-Host "Registered autostart shortcut: $ShortcutPath"

if ($StartNow) {
    Start-Process -FilePath $PythonwPath -ArgumentList "-m green_dot" -WorkingDirectory $ProjectRoot
    Write-Host "Started GreenDot."
}
