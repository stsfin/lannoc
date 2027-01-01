# Removes the Z9 agent that came as an MSI. Installed as Uninstall-LanNocAgent.ps1: the agent starts it with -ForceSigned when
# Z9 removes the endpoint. The MSI itself calls it with -Check (uninstall PIN) and -Clean (what the agent has written).
param([switch]$ForceSigned, [switch]$Check, [switch]$Clean, [string]$Pin)
$ErrorActionPreference = 'SilentlyContinue'
$RegPath = 'HKLM:\SOFTWARE\LAN-NOC\Agent'

if ($Clean) {
    $DoKey = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization'
    $cacheHost = (Get-ItemProperty -Path $RegPath -Name 'UpdateCacheHost').UpdateCacheHost
    if ($cacheHost -and (Get-ItemProperty -Path $DoKey -Name 'DOCacheHost').DOCacheHost -eq $cacheHost) { Remove-ItemProperty -Path $DoKey -Name 'DOCacheHost' }
    netsh.exe advfirewall firewall delete rule name='Z9 update cache' | Out-Null
    netsh.exe advfirewall firewall delete rule name='Z9 decoy ports' | Out-Null
    Remove-Item -Path $RegPath, 'HKLM:\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent' -Recurse -Force
    foreach ($try in 1..10) {  # Windows frees the files of a stopped program a moment later
        Remove-Item -LiteralPath 'C:\ProgramData\LAN-NOC-Agent' -Recurse -Force
        if (-not (Test-Path 'C:\ProgramData\LAN-NOC-Agent')) { break }
        Start-Sleep -Milliseconds 500
    }
    exit 0
}

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    exit
}
$expectedHash = "$(Get-Content -LiteralPath 'C:\ProgramData\LAN-NOC-Agent\uninstall-pin.txt' -Raw)".Trim()
if (-not $expectedHash) { $expectedHash = (Get-ItemProperty -Path $RegPath -Name 'UninstallPinHash').UninstallPinHash }
if (-not $ForceSigned -and $expectedHash -and $expectedHash.Length -eq 64) {
    if (-not $Check) { $Pin = Read-Host 'Uninstall PIN of the Z9 agent' }
    $sha = [Security.Cryptography.SHA256]::Create()
    $actualHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes("$Pin".Trim()))) -replace '-', '').ToLower()
    if ($actualHash -ne $expectedHash.ToLower()) { [Console]::Error.WriteLine('The uninstall PIN is missing or wrong. The agent stays.'); exit 3 }
}
if ($Check) { exit 0 }
$code = (Get-ItemProperty -Path $RegPath -Name 'MsiProductCode').MsiProductCode
if ($code -notmatch '^\{[0-9A-Fa-f-]{36}\}$') { [Console]::Error.WriteLine('The installed package was not found.'); exit 1 }
Start-Sleep -Seconds 1
Start-Process msiexec.exe -ArgumentList "/x $code /qn /norestart SIGNED=1" -WindowStyle Hidden
