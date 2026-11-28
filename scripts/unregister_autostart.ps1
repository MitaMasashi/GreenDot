<#
.SYNOPSIS
    Remove GreenDot from Windows Startup folder.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$StartupDir = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $StartupDir "GreenDot.lnk"

if (Test-Path -LiteralPath $ShortcutPath) {
    Remove-Item -LiteralPath $ShortcutPath -Force
    Write-Host "Removed autostart shortcut: $ShortcutPath"
} else {
    Write-Host "Autostart shortcut not found: $ShortcutPath"
}
