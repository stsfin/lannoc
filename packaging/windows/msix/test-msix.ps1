<#
.SYNOPSIS
  Registers the packed files as the Store app and tries its command, its second start menu entry, and its switches for the start
  with Windows and for the network. Only for a throwaway computer: GitHub's build runs it, after build-msix.ps1.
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
    Stop-Z9

    # Its two switches: modules/core/z9_store_app.py
    Start-Process explorer.exe "shell:AppsFolder\$($app.PackageFamilyName)!Z9ControlCenter"
    $z9 = "http://127.0.0.1:8765"
    $up = $false
    foreach ($i in 1..120) {
        try { Invoke-RestMethod "$z9/api/ping" -TimeoutSec 2 | Out-Null; $up = $true; break } catch { Start-Sleep -Milliseconds 500 }
    }
    Must $up "it starts from the start menu"
    $token = (Get-Content (Join-Path $codes "setup-token.txt") -Raw).Trim()
    $password = [guid]::NewGuid().ToString()
    $made = Invoke-RestMethod "$z9/api/auth/setup" -Method Post -ContentType application/json -Body (@{ setupToken = $token; username = "admin"; password = $password; pin = "482615" } | ConvertTo-Json)
    $me = @{ "X-Z9-Token" = $made.token }
    function Set-Switch($what) { Invoke-RestMethod "$z9/api/store-app" -Method Post -Headers $me -ContentType application/json -Body ($what | ConvertTo-Json) }
    $now = Invoke-RestMethod "$z9/api/store-app" -Headers $me
    Must ($now.storeApp -and $now.startup -eq "off" -and -not $now.network) "both switches are off at first ($($now | ConvertTo-Json -Compress))"
    Must ((Set-Switch @{ startup = $true }).startup -eq "on") "it can start with Windows"
    Must ((Set-Switch @{ startup = $false }).startup -eq "off") "and that can be turned off"

    function Get-Listener { @(Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue).LocalAddress }
    Must ("0.0.0.0" -notin (Get-Listener)) "it answers only its own computer"
    $open = Set-Switch @{ network = $true }
    Must ($open.network -and "0.0.0.0" -in (Get-Listener)) "it answers the network"
    $ip = @($open.addresses)[-1]
    Must ((Invoke-WebRequest "$($ip)api/ping" -UseBasicParsing -TimeoutSec 10).StatusCode -eq 200) "at the address it shows"
    # By port and not by program: this package runs from the build folder, and an installed one from WindowsApps.
    $rules = @(Get-NetFirewallPortFilter -PolicyStore ActiveStore | Where-Object { $_.LocalPort -eq "8765" } | Get-NetFirewallRule)
    $rules | ForEach-Object { Write-Host "rule: $($_.DisplayName) | $($_.Profile) | $($_.Direction) | $($_.Action) | $($_.Enabled) | $(($_ | Get-NetFirewallApplicationFilter).Program)" }
    if (-not $rules) {
        foreach ($key in "FirewallRules", "RestrictedServices\AppIso\FirewallRules") {
            $kept = Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\$key" -ErrorAction SilentlyContinue
            $kept.PSObject.Properties | Where-Object { "$($_.Value)" -match "8765|Z9" } | ForEach-Object { Write-Host "kept in ${key}: $($_.Value)" }
        }
    }
    Must (@($rules | Where-Object { "$($_.Action)" -eq "Allow" -and "$($_.Direction)" -eq "Inbound" }).Count -ge 1) "the firewall lets them in"
    Set-Switch @{ network = $false } | Out-Null
    Start-Sleep 3
    Must ("0.0.0.0" -notin (Get-Listener)) "and it is closed again"
}
finally {
    Stop-Z9
    Remove-AppxPackage $app.PackageFullName
    Remove-Item $codes -Recurse -Force -ErrorAction SilentlyContinue
}
