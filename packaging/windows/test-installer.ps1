<#
.SYNOPSIS
  Installs, updates and removes the built installer on this computer. Only for a throwaway one: GitHub's build runs it.
#>
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = "Stop"
# GitHub shows ::error:: to everybody, the log only to people who are signed in.
trap { Write-Host "::error::line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message) $(($script:seen | Select-Object -Last 6) -join ' | ')"; exit 1 }
$script:seen = @()
$oldVersion = "5.40.0"   # the last version that had only the old names
$local = $env:LOCALAPPDATA
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$menu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
Remove-Item Env:DATA_DIR -ErrorAction SilentlyContinue
$env:PORT = "18766"

function Install([string]$exe) {
    $p = Start-Process $exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/TASKS=autostart" -PassThru -Wait
    if ($p.ExitCode -ne 0) { throw "$exe ended with $($p.ExitCode)" }
}
function Must([bool]$ok, [string]$what) { if (-not $ok) { throw "Not so: $what" }; $script:seen += $what; Write-Host "ok: $what" }
function Try-Program([string]$exe) {
    $p = Start-Process $exe -ArgumentList "--no-browser" -PassThru
    $ok = $false
    foreach ($i in 1..120) {
        try { if ((Invoke-WebRequest "http://127.0.0.1:18766/api/ping" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { $ok = $true; break } } catch {}
        Start-Sleep -Milliseconds 500
    }
    Must $ok "$exe answers"
    $p   # left running: the update and the removal have to stop it
}
function Uninstall([string]$dir, $program) {
    Start-Process (Join-Path $dir "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
    foreach ($i in 1..40) { if (-not (Test-Path (Join-Path $dir "unins000.exe"))) { break }; Start-Sleep -Milliseconds 500 }
    Must $program.HasExited "removing stopped the program"
}

Write-Host "=== a new installation has the new names"
$dir = Join-Path $local "Programs\Z9 Control Center"
Install $Setup
Must (Test-Path "$dir\Z9.exe") "Z9.exe is in $dir"
Must (-not (Test-Path "$dir\LAN-NOC.exe")) "no LAN-NOC.exe"
Must ((Get-ItemProperty $run)."Z9 Control Center" -like "*\Z9.exe*") "starts with Windows as Z9 Control Center"
Must (Test-Path "$menu\Z9 Control Center\Z9 Control Center.lnk") "start menu"
$p = Try-Program "$dir\Z9.exe"
Must (Test-Path "$local\Z9 Control Center\setup-token.txt") "data folder"
Must (-not (Test-Path "$local\LAN NOC")) "no old data folder"
Uninstall $dir $p
Must (-not (Test-Path "$dir\Z9.exe")) "removed"
Must (Test-Path "$local\Z9 Control Center\setup-token.txt") "the data stays"

Write-Host "=== an installation from before the new names keeps its own"
$old = Join-Path $env:RUNNER_TEMP "LAN-NOC-Setup-$oldVersion.exe"
Invoke-WebRequest "https://github.com/stsfin/lannoc/releases/download/v$oldVersion/LAN-NOC-Setup-$oldVersion.exe" -OutFile $old
$dir = Join-Path $local "Programs\LAN NOC"
Install $old
$p = Try-Program "$dir\LAN-NOC.exe"
# The map is kept, with a line more than a new one has. The token is made anew at every start, in the folder that is in use.
$map = "$local\LAN NOC\topology.json"
Add-Content $map ""
$before = (Get-FileHash $map).Hash
$token = Get-Content "$local\LAN NOC\setup-token.txt"
Install $Setup
Must $p.HasExited "the update stopped the old program"
Must (Test-Path "$dir\LAN-NOC.exe") "still LAN-NOC.exe in $dir"
Must (-not (Test-Path "$dir\Z9.exe")) "no second program"
Must (-not (Test-Path "$local\Programs\Z9 Control Center\Z9.exe")) "no second installation"
Must ($null -eq (Get-ItemProperty $run)."Z9 Control Center") "no second start with Windows"
Must (Test-Path "$menu\LAN NOC\LAN NOC.lnk") "the same start menu entry"
Must (-not (Test-Path "$menu\Z9 Control Center")) "no second start menu group"
$p = Try-Program "$dir\LAN-NOC.exe"
Must ((Get-FileHash $map).Hash -eq $before) "the same map"
Must ((Get-Content "$local\LAN NOC\setup-token.txt") -ne $token) "the new program uses the same folder"
Must (Test-Path "$dir\_internal\modules\core\z9-core.js") "it is the new version"
Uninstall $dir $p
Must (-not (Test-Path "$dir\LAN-NOC.exe")) "removed"
Write-Host "=== all passed"
