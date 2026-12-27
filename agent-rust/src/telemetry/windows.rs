//! Windows-specific telemetry: stopped auto services, Event Log, Windows Update, AV & BitLocker.

#[cfg(target_os = "windows")]
use super::{run_capture, updates, ServiceInfo, UpdateInfo, EVENT_LOG};

#[cfg(target_os = "windows")]
pub(super) fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    let mut services = Vec::new();
    // Native Win32 SCM enumeration (zero PowerShell, skips delayed-auto & trigger-start).
    if let Some(native_svcs) = crate::win_native::collect_stopped_auto_services_native() {
        for name in native_svcs {
            services.push(ServiceInfo { name, status: "stopped".into() });
        }
    } else {
        let ps = run_capture(
            "powershell",
            &[
                "-NoProfile",
                "-Command",
                r#"Get-CimInstance Win32_Service -Filter "StartMode='Auto' AND State<>'Running'" | Where-Object { -not $_.DelayedAutoStart -and -not (Test-Path ('HKLM:\SYSTEM\CurrentControlSet\Services\' + $_.Name + '\TriggerInfo')) } | Select-Object -First 20 -ExpandProperty Name"#,
            ],
        );
        for line in ps.lines() {
            let trimmed = line.trim();
            if !trimmed.is_empty() {
                services.push(ServiceInfo {
                    name: trimmed.to_string(),
                    status: "stopped".into(),
                });
            }
        }
    }
    let events = collect_windows_events();
    let (avail, _scanned) = updates::update_cache();
    let sec = updates::security_count(&avail);
    (services, avail.len() as u32, sec, avail, Vec::new(), events)
}

/// Newest warnings and errors of System and Application, and failed audits (such as failed sign-ins) of Security.
/// The times are written with the invariant culture: a plain "HH:mm" follows the system language (09.50 in Finnish).
#[cfg(target_os = "windows")]
const EVENT_LOG_PS: &str = r#"$ErrorActionPreference='SilentlyContinue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$inv=[Globalization.CultureInfo]::InvariantCulture
$out=@()
foreach ($q in @(@{LogName='System';Level=1,2,3},@{LogName='Application';Level=1,2,3},@{LogName='Security';Keywords=4503599627370496})) {
  $max = if ($q.LogName -eq 'Security') { 20 } else { 50 }
  $out += @(Get-WinEvent -FilterHashtable $q -MaxEvents $max -ErrorAction SilentlyContinue | ForEach-Object {
    $lv = switch ([int]$_.Level) { 1 {'Critical'} 2 {'Error'} 3 {'Warning'} default {'AuditFailure'} }
    $m = [string]$_.Message
    if (-not $m) { $m = (@($_.Properties | ForEach-Object { [string]$_.Value }) -join ' | ') }
    $m = ($m -replace '\s+',' ').Trim()
    [pscustomobject]@{ time=$_.TimeCreated.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ',$inv); log=[string]$_.LogName; level=$lv; event_id=[string]$_.Id; source=[string]$_.ProviderName; message=$m.Substring(0,[Math]::Min(500,$m.Length)) }
  })
}
ConvertTo-Json -InputObject @($out) -Compress"#;

#[cfg(target_os = "windows")]
const EVENT_LOG_EVERY_SEC: u64 = 120;

/// Reads the event log every EVENT_LOG_EVERY_SEC into EVENT_LOG. Returns the newest errors of the System log as one line each.
#[cfg(target_os = "windows")]
fn collect_windows_events() -> Vec<String> {
    static LAST: std::sync::Mutex<Option<(std::time::Instant, Vec<String>)>> = std::sync::Mutex::new(None);
    let mut last = LAST.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((at, lines)) = last.as_ref() {
        if at.elapsed().as_secs() < EVENT_LOG_EVERY_SEC {
            return lines.clone();
        }
    }
    let raw = run_capture("powershell", &["-NoProfile", "-NonInteractive", "-Command", EVENT_LOG_PS]);
    let events = raw
        .lines()
        .rev()
        .find(|l| l.trim_start().starts_with('['))
        .and_then(|l| serde_json::from_str::<Vec<serde_json::Value>>(l.trim()).ok());
    let lines = match events {
        Some(events) => {
            let lines = system_error_lines(&events);
            if let Ok(mut next) = EVENT_LOG.lock() {
                *next = Some(events);
            }
            lines
        }
        None => last.as_ref().map(|(_, lines)| lines.clone()).unwrap_or_default(),
    };
    *last = Some((std::time::Instant::now(), lines.clone()));
    lines
}

/// "7034: Service Control Manager - The … service terminated unexpectedly." for the 8 newest errors of the System log.
#[cfg(any(target_os = "windows", test))]
fn system_error_lines(events: &[serde_json::Value]) -> Vec<String> {
    let text = |e: &serde_json::Value, k: &str| e.get(k).and_then(|v| v.as_str()).unwrap_or("").to_string();
    events
        .iter()
        .filter(|e| text(e, "log") == "System" && matches!(text(e, "level").as_str(), "Error" | "Critical"))
        .take(8)
        .map(|e| format!("{}: {} - {}", text(e, "event_id"), text(e, "source"), text(e, "message")))
        .collect()
}

/// Read-only, so it works without remote script execution.
#[cfg(target_os = "windows")]
pub(super) fn scan_updates() -> Option<Vec<UpdateInfo>> {
    let out = run_capture("powershell", &["-NoProfile", "-NonInteractive", "-Command", WU_SCAN_PS]);
    let line = out.lines().rev().find(|l| l.trim_start().starts_with('['))?;
    serde_json::from_str::<Vec<UpdateInfo>>(line.trim()).ok()
}

#[cfg(target_os = "windows")]
const WU_SCAN_PS: &str = r#"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$list = @()
$s = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$r = $s.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
foreach ($u in $r.Updates) {
  $kb = if ($u.KBArticleIDs.Count -gt 0) { 'KB' + $u.KBArticleIDs.Item(0) } else { [string]$u.Identity.UpdateID }
  $sev = if ($u.MsrcSeverity) { ([string]$u.MsrcSeverity).ToLower() } elseif ($u.Title -match 'Security|Defender') { 'security' } else { 'recommended' }
  $list += [pscustomobject]@{ id = $kb; name = [string]$u.Title; current_version = ''; available_version = $kb; severity = $sev; source = 'windows_update' }
}
ConvertTo-Json -InputObject @($list) -Compress -Depth 3
"#;

#[cfg(target_os = "windows")]
pub(super) fn collect_windows_security_status() -> (Option<bool>, Option<bool>) {
    let out = run_capture(
        "powershell",
        &[
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$av=$false; try { $p=Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop; foreach($x in $p){ if(([int]$x.productState -band 0x1000) -ne 0){ $av=$true } } } catch {}; if(-not $av){ try { $mp=Get-MpComputerStatus -ErrorAction Stop; if($mp.RealTimeProtectionEnabled -or $mp.AntivirusEnabled){ $av=$true } } catch {} }; $bl=$false; try { if((Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop).ProtectionStatus -eq 'On'){ $bl=$true } } catch { try { if((manage-bde -status $env:SystemDrive 2>$null | Out-String) -match 'Protection On'){ $bl=$true } } catch {} }; Write-Output \"AV=$av|BL=$bl\"",
        ],
    );
    let mut av: Option<bool> = None;
    let mut bl: Option<bool> = None;
    for part in out.trim().split('|') {
        if let Some(v) = part.strip_prefix("AV=") {
            av = Some(v.eq_ignore_ascii_case("true"));
        } else if let Some(v) = part.strip_prefix("BL=") {
            bl = Some(v.eq_ignore_ascii_case("true"));
        }
    }
    (av, bl)
}

#[cfg(test)]
mod event_log_tests {
    #[test]
    fn only_errors_of_the_system_log_are_listed() {
        let ev = |log: &str, level: &str| serde_json::json!({"log": log, "level": level, "event_id": "7034", "source": "SCM", "message": "ended"});
        let lines = super::system_error_lines(&[ev("System", "Error"), ev("System", "Warning"), ev("Application", "Error"), ev("System", "Critical")]);
        assert_eq!(lines, vec!["7034: SCM - ended", "7034: SCM - ended"]);
    }
}
