# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---
$script:_lmCfg = $null
foreach ($_lmP in @('C:\ProgramData\LAN-NOC-Agent\config.json','C:\ProgramData\LAN-NOC\agent.json')) { if (Test-Path $_lmP) { $script:_lmCfg = Get-Content $_lmP -Raw | ConvertFrom-Json; break } }
$script:_lmPin = if ($script:_lmCfg) { ('' + $script:_lmCfg.pin_sha256) -replace '[^0-9a-fA-F]', '' } else { '' }
if ($script:_lmPin.Length -eq 64) { try { if (-not ('LanNocPin' -as [type])) { Add-Type -TypeDefinition @'
using System; using System.Net; using System.Net.Security; using System.Security.Cryptography; using System.Security.Cryptography.X509Certificates; using System.Text;
public static class LanNocPin {
  static string pin = "";
  static int[] Tl(byte[] d, int i) { int n = d[i + 1], h = 2; if ((n & 0x80) != 0) { int k = n & 0x7f; n = 0; for (int j = 0; j < k; j++) n = (n << 8) | d[i + 2 + j]; h = 2 + k; } return new int[] { i + h, i + h + n }; }
  static string Hex(byte[] b) { StringBuilder s = new StringBuilder(); foreach (byte x in b) s.Append(x.ToString("x2")); return s.ToString(); }
  // A certificate the system trusts is accepted as before; one it does not trust only when it matches the pin.
  public static bool Ok(object o, X509Certificate c, X509Chain ch, SslPolicyErrors e) {
    if (e == SslPolicyErrors.None) return true;
    if (c == null || pin.Length != 64) return false;
    byte[] d = c.GetRawCertData();
    using (SHA256 sha = SHA256.Create()) {
      if (Hex(sha.ComputeHash(d)) == pin) return true;
      try { int s = Tl(d, Tl(d, 0)[0])[0]; if (d[s] == 0xA0) s = Tl(d, s)[1]; for (int i = 0; i < 5; i++) s = Tl(d, s)[1]; int t = Tl(d, s)[1]; byte[] k = new byte[t - s]; Array.Copy(d, s, k, 0, t - s); return Hex(sha.ComputeHash(k)) == pin; } catch { return false; }
    }
  }
  public static void Install(string p) { pin = (p ?? "").ToLowerInvariant(); ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; ServicePointManager.ServerCertificateValidationCallback = Ok; }
}
'@ }; [LanNocPin]::Install($script:_lmPin) } catch {} }
function Invoke-RmmCallback([hashtable]$Payload, [string]$Path = '/api/v56/rmm-agent/script-callback') {
  if (-not $script:_lmCfg) { return }
  Invoke-RestMethod -Uri (('' + $script:_lmCfg.server).TrimEnd('/') + $Path) -Method Post -Headers @{ Authorization = "Bearer $($script:_lmCfg.agent_token)" } -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes(($Payload | ConvertTo-Json -Depth 6 -Compress))) -TimeoutSec 25 | Out-Null
}
function Rmm-Alert([string]$Title, [string]$Message='', [string]$Severity='warn', [switch]$Clear) { Invoke-RmmCallback @{ action = $(if($Clear){'clear_alert'}else{'alert'}); title=$Title; message=$Message; severity=$Severity } }
function Rmm-Log([string]$Message) { Invoke-RmmCallback @{ action='log'; message=$Message } }
function Rmm-SetCustomField([string]$Name, [string]$Value) { Invoke-RmmCallback @{ action='set_field'; name=$Name; value=$Value } }
function Rmm-CreateTicket([string]$Subject, [string]$Description='', [string]$Priority='normal') { Invoke-RmmCallback @{ action='create_ticket'; subject=$Subject; description=$Description; priority=$Priority } }
function Rmm-UploadArtifact([string]$Name, [string]$Content) { Invoke-RmmCallback @{ action='upload_artifact'; name=$Name; content=$Content } }
# --- User Script ---
$sw = New-Object System.Collections.ArrayList
foreach ($r in @(@('64','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall'), @('32','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'))) {
  Get-ChildItem -LiteralPath $r[1] -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    # Same list as Settings > Apps: no hidden system components and no updates of other products.
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry'; uid=('reg' + $r[0] + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
# Phase 23.7: Also scan loaded per-user hives (HKU\*\Software\...\Uninstall) for VS Code User, Discord, Teams, Spotify, etc.
Get-ChildItem -LiteralPath 'Registry::HKEY_USERS' -EA SilentlyContinue | Where-Object { $_.PSChildName -match '^S-1-5-21-' -and $_.PSChildName -notlike '*_Classes' } | ForEach-Object {
  $sid = $_.PSChildName
  $uPath = "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows\CurrentVersion\Uninstall"
  Get-ChildItem -LiteralPath $uPath -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry_user'; uid=('regu:' + $sid + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
$sw = @($sw | Sort-Object { $_.name } | Select-Object -First 1500)
$enc = @{ status='unknown'; method='BitLocker'; recovery_key='' }
try {
  $bl = Get-BitLockerVolume -MountPoint 'C:' -EA Stop
  $enc.status = [string]$bl.ProtectionStatus
} catch {}
$disks = @()
try {
  Get-PhysicalDisk -EA Stop | ForEach-Object {
    $rc = $null
    try { $rc = $_ | Get-StorageReliabilityCounter -EA SilentlyContinue } catch {}
    $wear = if ($rc -and $null -ne $rc.Wear) { [int]$rc.Wear } else { $null }
    $temp = if ($rc -and $null -ne $rc.Temperature -and [int]$rc.Temperature -gt 0) { [int]$rc.Temperature } else { $null }
    $poh = if ($rc -and $null -ne $rc.PowerOnHours) { [int]$rc.PowerOnHours } else { $null }
    $rErr = if ($rc -and $null -ne $rc.ReadErrorsTotal) { [int]$rc.ReadErrorsTotal } else { $null }
    $wErr = if ($rc -and $null -ne $rc.WriteErrorsTotal) { [int]$rc.WriteErrorsTotal } else { $null }
    $szGb = if ($_.Size) { [math]::Round([double]$_.Size / 1GB, 1) } else { $null }
    $disks += @{
      model=[string]$_.FriendlyName; serial=([string]$_.SerialNumber).Trim();
      health=[string]$_.HealthStatus; media=[string]$_.MediaType; bus=[string]$_.BusType;
      size_gb=$szGb; wear_pct=$wear; temp_c=$temp; power_on_hours=$poh;
      read_errors=$rErr; write_errors=$wErr
    }
  }
} catch {}
$batPct = $null; $batH = ''
try { $b = Get-CimInstance Win32_Battery -EA Stop | Select-Object -First 1; if ($b) { $batPct = [int]$b.EstimatedChargeRemaining; $batH = [string]$b.Status } } catch {}
$osb = ''
try {
  $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -EA Stop
  $cap = (Get-CimInstance Win32_OperatingSystem -EA SilentlyContinue).Caption
  if (-not $cap) { $cap = [string]$cv.ProductName }
  $osb = ('{0} {1} (build {2}.{3})' -f $cap, [string]$cv.DisplayVersion, [string]$cv.CurrentBuild, [string]$cv.UBR) -replace '\s+', ' '
} catch {}
$adm = $null
try {
  $gn = (New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544').Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
  $adm = @(([ADSI]"WinNT://$env:COMPUTERNAME/$gn,group").psbase.Invoke('Members') | ForEach-Object {
    $w = @(([string]([ADSI]$_).Path -replace '^WinNT://', '') -split '/')
    if ($w.Count -lt 2 -or $w[-2] -eq $env:COMPUTERNAME) { $w[-1] } else { $w[-2] + '\' + $w[-1] }
  } | Sort-Object -Unique)
} catch {}
Invoke-RmmCallback @{ action='report_inventory'; software=$sw; local_admins=$adm; encryption=$enc; os_build=$osb; hardware_health=@{ disks=$disks; battery_pct=$batPct; battery_health=$batH } }
Write-Output "Collected $($sw.Count) apps, encryption=$($enc.status), disks=$($disks.Count)."
