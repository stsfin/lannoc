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
$updates = @()
try {
  $sess = New-Object -ComObject Microsoft.Update.Session
  $searcher = $sess.CreateUpdateSearcher()
  $searcher.Online = $true
  $job = $searcher.BeginSearch("IsInstalled=0 and Type='Software' and IsHidden=0", $null, $null)
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  while (-not $job.IsCompleted -and $sw.Elapsed.TotalSeconds -lt 75) { Start-Sleep -Milliseconds 500 }
  if ($job.IsCompleted) {
    $res = $searcher.EndSearch($job)
  } else {
    try { $job.RequestAbort() } catch {}
    Write-Output "Online WUA search >75s; falling back to local Windows Update cache."
    $searcher.Online = $false
    $res = $searcher.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
  }
  foreach ($u in $res.Updates) {
    $kb = if ($u.KBArticleIDs.Count -gt 0) { "KB" + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }
    $sev = if ($u.MsrcSeverity) { $u.MsrcSeverity.ToLower() } elseif ($u.Title -match 'Security|Defender') { 'security' } else { 'recommended' }
    $updates += @{ id = $kb; name = [string]$u.Title; current_version = ""; available_version = $kb; severity = $sev; source = "windows_update"; kb = $kb }
  }
} catch { Write-Output "WUA scan note: $($_.Exception.Message)" }
$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source
if (-not $wg) { $wg = (Get-ChildItem 'C:\Program Files\WindowsApps\Microsoft.DesktopAppInstaller_*\winget.exe' -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }
if ($wg) {
  try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $wg
    $psi.Arguments = "upgrade --source winget --accept-source-agreements --disable-interactivity"
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $proc = [System.Diagnostics.Process]::Start($psi)
    if ($proc.WaitForExit(20000)) {
      $wgOut = $proc.StandardOutput.ReadToEnd() -split "`r?`n"
      foreach ($ln in $wgOut) {
        if ($ln -match '^\S.+\s{2,}([A-Za-z0-9._-]+(?:\.[A-Za-z0-9._-]+)+)\s+(\S+)\s+(\S+)\s+winget\s*$') {
          $updates += @{ id = $Matches[1]; name = $Matches[1]; current_version = $Matches[2]; available_version = $Matches[3]; severity = "recommended"; source = "winget"; kb = "" }
        }
      }
    } else {
      try { $proc.Kill() } catch {}
      Write-Output "winget upgrade check timed out after 20s (skipped)."
    }
  } catch {}
}
Invoke-RmmCallback @{ action = "report_updates"; updates = $updates }
Write-Output ("Found " + $updates.Count + " available update(s).")
