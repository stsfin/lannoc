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
Write-Host "=== a server for the whole network, with the data of the user"
$dir = Join-Path $env:ProgramFiles "Z9 Control Center"
$data = Join-Path $env:ProgramData "Z9 Control Center"
function Install-Server([string[]]$more) {
    $p = Start-Process $Setup -ArgumentList (@("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ALLUSERS", "/LOG=$env:RUNNER_TEMP\server.log") + $more) -PassThru -Wait
    if ($p.ExitCode -ne 0) {
        $script:seen += Get-Content "$env:RUNNER_TEMP\server.log" | Select-String "service" | Select-Object -Last 3
        Get-Content "$data\z9.log" -Tail 30 -ErrorAction SilentlyContinue
        throw "the server installation ended with $($p.ExitCode)"
    }
}
function Ping-Z9([string]$at) { try { (Invoke-WebRequest "http://${at}/api/ping" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { $false } }
$ip = (Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | Select-Object -First 1).IPv4Address.IPAddress
Install-Server "/SERVER=1", "/PORT=18767"
$svc = Get-CimInstance Win32_Service -Filter "Name='Z9ControlCenter'"
Must ($svc.State -eq "Running" -and $svc.StartMode -eq "Auto") "the service runs and starts with Windows"
Must ($svc.StartName -eq "NT SERVICE\Z9ControlCenter") "with an account of its own"
Must (Ping-Z9 "${ip}:18767") "it answers on the address of the network"
Must ((Get-FileHash "$data\topology.json").Hash -eq $before) "the map of the user was copied"
Must ((Get-FileHash $map).Hash -eq $before) "and is still there"
$may = (Get-Acl $data).Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
Must (($may | Where-Object { $_ -notlike "S-1-5-80-*" }) -join " " -eq "S-1-5-18 S-1-5-32-544") "only administrators and the service may read the data"
$rule = Get-NetFirewallRule -DisplayName "Z9 Control Center"
Must ("$($rule.Profile)" -eq "Domain, Private") "the firewall lets in private and company networks only"
$p = Start-Process "$dir\Z9.exe" -ArgumentList "--no-browser" -PassThru
Must ($p.WaitForExit(20000)) "the start menu starts no second Z9"
Must (-not ((Get-ItemProperty "HKLM:\Software\Microsoft\Windows\CurrentVersion\Run")."Z9 Control Center")) "no start at sign-in"
Stop-Process -Id $svc.ProcessId -Force
$back = $false
foreach ($i in 1..60) { Start-Sleep 1; if (Ping-Z9 "127.0.0.1:18767") { $back = $true; break } }
Must $back "Windows starts it again after a crash"
foreach ($i in 1..60) { if ((Get-Service Z9ControlCenter).Status -eq "Running") { break }; Start-Sleep 1 }
$took = Measure-Command { Stop-Service Z9ControlCenter }
Must ([bool]((Get-Content "$data\z9.log" -Tail 5) -match "Server stopped cleanly")) "it stops cleanly, after $([int]$took.TotalSeconds) s"
Install-Server @()
Must (Ping-Z9 "${ip}:18767") "an update keeps the service and its port"
Must ((Get-FileHash "$data\topology.json").Hash -eq $before) "and the map"
# Update Now: the script that the RMM agent gets, see modules/core/z9_service_update.py
New-Item -ItemType Directory -Force "$data\updates" | Out-Null
$given = "$data\updates\Z9-Setup-test.exe"
Copy-Item $Setup $given
$order = python "$PSScriptRoot\..\..\modules\core\z9_service_update.py" $given | Out-String
$pid1 = (Get-CimInstance Win32_Service -Filter "Name='Z9ControlCenter'").ProcessId
Add-Content $given "x"
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command $order
Must ($LASTEXITCODE -ne 0 -and (Get-CimInstance Win32_Service -Filter "Name='Z9ControlCenter'").ProcessId -eq $pid1) "the agent does not run a changed installer"
Copy-Item $Setup $given
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command $order
Must ($LASTEXITCODE -eq 0) "the agent's update ends well"
Must ((Get-CimInstance Win32_Service -Filter "Name='Z9ControlCenter'").ProcessId -ne $pid1) "the service was started anew"
Must (Ping-Z9 "${ip}:18767") "and answers on its port"
Must (-not (Test-Path $given) -and -not (Get-ChildItem $env:ProgramFiles -Filter "Z9 update *")) "no installer stays behind"
Start-Process (Join-Path $dir "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
foreach ($i in 1..40) { if (-not (Test-Path "$dir\unins000.exe")) { break }; Start-Sleep -Milliseconds 500 }
Must (-not (Get-Service Z9ControlCenter -ErrorAction SilentlyContinue)) "removing takes the service away"
Must (-not (Get-NetFirewallRule -DisplayName "Z9 Control Center" -ErrorAction SilentlyContinue)) "and the firewall rule"
Must (-not (Test-Path "$dir\Z9.exe")) "and the program"
Must (Test-Path "$data\topology.json") "but not the data"

Write-Host "=== a server with the data of the Microsoft Store version"
Remove-Item $data -Recurse -Force
$store = Join-Path $env:USERPROFILE "Z9 Control Center"
Must (-not (Test-Path $store)) "no Store data yet"
New-Item -ItemType Directory $store | Out-Null
Copy-Item $map "$store\topology.json"
Add-Content "$store\topology.json" ""   # not the map of the ordinary installation
$wanted = (Get-FileHash "$store\topology.json").Hash
Install-Server "/SERVER=1", "/PORT=18767", "/COPYSTORE=1"
Must ((Get-FileHash "$data\topology.json").Hash -eq $wanted) "the map of the Store version was copied"
Must ((Get-FileHash "$store\topology.json").Hash -eq $wanted) "and is still there"
Must (Ping-Z9 "${ip}:18767") "and the server answers"
Start-Process (Join-Path $dir "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
Remove-Item $store -Recurse -Force   # test-msix.ps1 begins without it
Write-Host "=== all passed"
