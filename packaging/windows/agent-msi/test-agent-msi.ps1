<#
.SYNOPSIS
  Installs, repairs, updates and removes the MSI of the agent, with a Z9 server on this computer. Only for a throwaway one: GitHub's build runs it.
#>
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = "Stop"
trap { Write-Host "::error::line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message) $(($script:seen | Select-Object -Last 4) -join ' | ')$script:why"; Stop-Z9; exit 1 }
$script:seen = @(); $script:why = ""; $script:z9 = $null
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
$work = Join-Path $env:RUNNER_TEMP "agent-msi"
$app = "C:\Program Files\LAN-NOC-Agent"
$data = "C:\ProgramData\LAN-NOC-Agent"
$reg = "HKLM:\SOFTWARE\LAN-NOC\Agent"
$url = "http://127.0.0.1:18769"
New-Item -ItemType Directory -Force $work, "$work\data" | Out-Null

function Stop-Z9 { if ($script:z9 -and -not $script:z9.HasExited) { Stop-Process -Id $script:z9.Id -Force } }
function Must([bool]$ok, [string]$what) { if (-not $ok) { throw "Not so: $what" }; $script:seen += $what; Write-Host "ok: $what" }
function Run-Msi([string]$more, [int]$wanted = 0) {
    $p = Start-Process msiexec.exe -ArgumentList "$more /qn /norestart /l*v `"$work\msi.log`"" -PassThru -Wait
    if ($p.ExitCode -ne $wanted) {
        $script:why = "%0A" + ((Get-Content "$work\msi.log" | Select-String "Return value 3|Error \d{4}|returned actual error" -Context 4, 1 | Out-String) -replace "\r?\n", "%0A")
        throw "msiexec ended with $($p.ExitCode), not $wanted"
    }
}
function Until([scriptblock]$so, [int]$sec = 60) { foreach ($i in 1..($sec * 2)) { if (& $so) { return $true }; Start-Sleep -Milliseconds 500 }; $false }
function Products { @(Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue | Where-Object DisplayName -eq "Z9 Control Center RMM Agent") }
function Runs { (Get-Service LANNOCAgent -ErrorAction SilentlyContinue).Status -eq "Running" }
function New-Token {
    $py = "import sys; sys.path.insert(0, r'$root\tests'); import _paths, pathlib, z9_rmm_enrollment as e; print(e.create_enrollment_token(pathlib.Path(r'$work\data'), allow_remote_exec=True)['enroll_token'])"
    (python -c $py | Select-Object -Last 1).Trim()
}
function Agents { ((Get-Content "$work\data\rmm_agents.json" -Raw | ConvertFrom-Json).agents.PSObject.Properties | ForEach-Object Value) }

$version = [regex]::Match((Get-Content "$root\agent-rust\Cargo.toml" -Raw), '(?m)^version = "([^"]+)"').Groups[1].Value
$first = "$work\first.msi"; $second = "$work\second.msi"
& "$PSScriptRoot\build-agent-msi.ps1" -Exe $Exe -Out $first
& "$PSScriptRoot\build-agent-msi.ps1" -Exe $Exe -Out $second -Version ($version -replace '\d+$', { [int]$_.Value + 1 })
& "$PSScriptRoot\build-agent-msi.ps1" -Exe $Exe -Out "$work\arm.msi" -Arch arm64

Write-Host "=== install"
$token = New-Token
$env:HOST = "127.0.0.1"; $env:PORT = "18769"; $env:DATA_DIR = "$work\data"
$script:z9 = Start-Process python -ArgumentList "`"$root\serve_map.py`"" -PassThru -RedirectStandardOutput "$work\z9.txt" -RedirectStandardError "$work\z9-err.txt"
Must (Until { try { (Invoke-WebRequest "$url/api/ping" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $false } }) "the server answers"
# Before its first account the server lets no agent in.
$first_account = @{ setupToken = (Get-Content "$work\data\setup-token.txt" -Raw).Trim(); username = "admin"; password = "msi-test-pin-1"; pin = "msi-test-pin-1" } | ConvertTo-Json
Must ((Invoke-RestMethod "$url/api/auth/setup" -Method Post -ContentType "application/json" -Body $first_account).ok) "the server is set up"
Run-Msi "/i `"$first`"" 1603
Must (-not (Test-Path "$app\lannoc-agent.exe")) "without address and token nothing is installed"
Run-Msi "/i `"$first`" SERVER=$url TOKEN=lnrmm_enr_wrong" 1603
Must (-not (Get-Service LANNOCAgent -ErrorAction SilentlyContinue)) "with a wrong token nothing stays"
Run-Msi "/i `"$first`" SERVER=$url TOKEN=$token ALLOWEXEC=1"
Must (-not (Select-String -Path "$work\msi.log" -Pattern $token -SimpleMatch -Quiet)) "the log does not show the token"
Must (Runs) "the service runs"
Must ((Get-CimInstance Win32_Service -Filter "Name='LANNOCAgent'").StartMode -eq "Auto") "and starts with Windows"
Must ((sc.exe qfailure LANNOCAgent | Out-String) -match "RESTART.*5000") "Windows starts it again after a crash"
Must ((Get-ItemProperty $reg).ServerUrl -eq $url) "the tray icon knows the server"
$may = (Get-Acl $data).Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
Must (($may -join " ") -eq "S-1-5-18 S-1-5-32-544") "only administrators may read the agent's token"
Must (Until { @(Agents | Where-Object { $_.hostname -and $_.last_seen_ts }).Count -eq 1 } 90) "the computer is in Z9"
Must ([bool](Agents | Select-Object -First 1).capabilities.remote_exec) "and may run commands"
Must ((Products).Count -eq 1) "one entry under Apps"
$config = (Get-Content "$data\config.json" -Raw | ConvertFrom-Json).agent_id

Write-Host "=== repair"
Stop-Service LANNOCAgent
Remove-Item "$app\lannoc-agent.exe"
Run-Msi "/fa `"$first`""
Must (Runs) "the program is back and the service runs"
Must ((Get-Content "$data\config.json" -Raw | ConvertFrom-Json).agent_id -eq $config) "as the same endpoint"

Write-Host "=== update, with the tray icon open"
$tray = Start-Process "$app\lannoc-agent.exe" -ArgumentList "tray" -PassThru -WindowStyle Hidden
Run-Msi "/i `"$second`" SERVER=$url TOKEN=$token"   # the same line as at the first installation, as Intune does it
Must ($tray.WaitForExit(5000)) "the old program was stopped"
Must (Runs) "the service runs"
Must ((Products).Count -eq 1 -and (Products)[0].DisplayVersion -ne $version) "one entry under Apps, with the new version"
Must ((Get-Content "$data\config.json" -Raw | ConvertFrom-Json).agent_id -eq $config) "still the same endpoint"
Must ((Get-ItemProperty $reg).ServerUrl -eq $url) "and the same server"

Write-Host "=== remove"
Stop-Service LANNOCAgent   # it would take the PIN away: the server has none
$pinHash = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes("2468"))) -replace "-", ""
Set-Content "$data\uninstall-pin.txt" $pinHash.ToLower()
$code = (Get-ItemProperty $reg).MsiProductCode
Run-Msi "/x $code" 1603
Must (Test-Path "$app\lannoc-agent.exe") "without the PIN the agent stays"
Run-Msi "/x $code UNINSTALLPIN=2468"
foreach ($gone in $app, $data, $reg, "HKLM:\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent") { Must (-not (Test-Path $gone)) "gone: $gone" }
Must (-not (Get-Service LANNOCAgent -ErrorAction SilentlyContinue)) "no service"
Must ((Products).Count -eq 0) "no entry under Apps"
Must (-not ((Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run").LANNOCAgentTray)) "no tray icon at sign-in"

Write-Host "=== removed from the Z9 page"
Run-Msi "/i `"$second`" SERVER=$url TOKEN=$(New-Token)"
Must (Runs) "installed again"
$signed = python -c "import sys; sys.path.insert(0, r'$root\tests'); import _paths, z9_rmm_agent_removal as r; print(r._WINDOWS_UNINSTALL_SCRIPT)" | Out-String
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command $signed
Must (Until { (Products).Count -eq 0 -and -not (Test-Path $app) -and -not (Test-Path $data) } 90) "the order of the server removes the package"
Stop-Z9
Write-Host "=== all passed"
