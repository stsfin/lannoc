<#
.SYNOPSIS
  Registers the packed files as the Store app and tries its command and its second start menu entry. Only for a throwaway
  computer: GitHub's build runs it, after build-msix.ps1.
#>
$ErrorActionPreference = "Stop"
trap { Write-Host "::error::line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"; exit 1 }
function Must([bool]$ok, [string]$what) { if (-not $ok) { throw "Not so: $what" }; Write-Host "ok: $what" }
$stage = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path "build\msix-stage"
$codes = Join-Path $env:USERPROFILE "Z9 Control Center"
Remove-Item Env:DATA_DIR, Env:PORT -ErrorAction SilentlyContinue

# A package without a signature may only be registered in developer mode.
$dev = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
New-Item $dev -Force | Out-Null
Set-ItemProperty $dev AllowDevelopmentWithoutDevLicense 1 -Type DWord
Import-Module Appx -UseWindowsPowerShell -WarningAction SilentlyContinue
Add-AppxPackage -Register (Join-Path $stage "AppxManifest.xml")
$app = Get-AppxPackage Z9.FI.Z9ControlCenter
Must ([bool]$app) "the package is accepted"

function Get-Z9 { Get-Process Z9 -ErrorAction SilentlyContinue }
function Stop-Z9 { Get-Z9 | Stop-Process -Force; Start-Sleep 1 }
function Wait-Code {
    foreach ($i in 1..60) {
        $found = Get-ChildItem $codes -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object Name -like "*break*glass*"
        if ($found) { return $found }
        Start-Sleep -Milliseconds 500
    }
}
try {
    $alias = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\z9.exe"
    Must ([bool](Get-Item $alias -Force -ErrorAction SilentlyContinue)) "z9 is a command"
    Start-Process cmd.exe "/c `"`"$alias`" --break-glass`"" # not waited for: the code stands in a message box until somebody closes it
    $made = Wait-Code
    Must ([bool]$made) "z9 --break-glass makes a code"
    Stop-Z9
    $made | Remove-Item -Force
    Start-Process explorer.exe "shell:AppsFolder\$($app.PackageFamilyName)!Z9EmergencyCode"
    Must ([bool](Wait-Code)) "so does the start menu entry"
}
finally {
    Stop-Z9
    Remove-AppxPackage $app.PackageFullName
    Remove-Item $codes -Recurse -Force -ErrorAction SilentlyContinue
}
