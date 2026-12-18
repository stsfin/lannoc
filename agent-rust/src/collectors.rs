//! Native cross-platform system telemetry collectors (Linux & Windows).

use serde::{Deserialize, Serialize};
use std::process::Command;
use sysinfo::{Disks, System, Users};

#[derive(Debug, Serialize)]
pub struct DiskInfo {
    pub mount: String,
    pub total_gb: f64,
    pub used_pct: f64,
}

/// The endpoint's "Choose drives" setting, sent by the server with every heartbeat reply.
#[derive(Debug, Clone, Default, Deserialize)]
pub struct DiskConfig {
    #[serde(default)]
    pub win_drives: Vec<String>,
    #[serde(default)]
    pub extra_mounts: Vec<String>,
    #[serde(default)]
    pub exclude_mounts: Vec<String>,
}

static DISK_CONFIG: std::sync::Mutex<Option<DiskConfig>> = std::sync::Mutex::new(None);

pub fn set_disk_config(dc: DiskConfig) {
    if let Ok(mut g) = DISK_CONFIG.lock() {
        *g = Some(dc);
    }
}

fn disk_config() -> DiskConfig {
    DISK_CONFIG.lock().ok().and_then(|g| g.clone()).unwrap_or_default()
}

/// A mount path compared loosely: "/srv/" == "/srv", and "c:\\" == "C:".
fn mount_key(mount: &str) -> String {
    let m = mount.trim().replace('\\', "/");
    let b = m.as_bytes();
    if (b.len() == 2 || (b.len() == 3 && b[2] == b'/')) && b[1] == b':' && b[0].is_ascii_alphabetic() {
        return format!("{}:", (b[0] as char).to_ascii_uppercase());
    }
    let t = m.trim_end_matches('/');
    if t.is_empty() { "/".to_string() } else { t.to_string() }
}

/// Size and use of a path the technician added by hand (e.g. an NFS share), measured with df.
#[cfg(unix)]
fn measure_mount(path: &str) -> Option<DiskInfo> {
    let out = run_capture("df", &["-kP", path]);
    let line = out.lines().nth(1)?;
    let f: Vec<&str> = line.split_whitespace().collect();
    if f.len() < 6 {
        return None;
    }
    let total_kb: f64 = f[1].parse().ok()?;
    let avail_kb: f64 = f[3].parse().ok()?;
    if total_kb <= 0.0 {
        return None;
    }
    Some(DiskInfo {
        mount: path.trim_end_matches('/').to_string(),
        total_gb: (total_kb / 1_048_576.0 * 10.0).round() / 10.0,
        used_pct: (((total_kb - avail_kb) / total_kb) * 1000.0).round() / 10.0,
    })
}

#[cfg(not(unix))]
fn measure_mount(_path: &str) -> Option<DiskInfo> {
    None
}

#[derive(Debug, Serialize)]
pub struct ServiceInfo {
    pub name: String,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpdateInfo {
    pub id: String,
    pub name: String,
    pub current_version: String,
    pub available_version: String,
    pub severity: String,
    pub source: String,
}

#[derive(Debug, Serialize)]
pub struct TelemetryReport {
    pub hostname: String,
    pub os: String,
    pub os_version: String,
    pub arch: String,
    pub agent_version: String,
    pub cpu_pct: f32,
    pub mem_pct: f64,
    pub mem_used_mb: u64,
    pub mem_total_mb: u64,
    pub load_1m: f64,
    pub uptime_sec: u64,
    pub disks: Vec<DiskInfo>,
    pub services: Vec<ServiceInfo>,
    pub pending_updates: u32,
    pub security_updates: u32,
    pub available_updates: Vec<UpdateInfo>,
    /// False while no update scan has finished yet (Windows scans in the background), so the server
    /// keeps the list it has instead of treating the empty list as "fully patched".
    pub updates_scanned: bool,
    pub containers: Vec<String>,
    pub logged_in_users: Vec<String>,
    pub critical_events: Vec<String>,
    pub antivirus_active: Option<bool>,
    pub bitlocker_active: Option<bool>,
    /// The OS wants a restart (updates or a rename waiting for it); None when it cannot be told.
    pub reboot_pending: Option<bool>,
    pub reboot_reasons: Vec<String>,
    /// What this build can do beyond the basics, so the server knows before it asks (e.g. "fs-helper").
    pub features: Vec<String>,
    pub serial_number: String,
}

pub fn collect_telemetry() -> TelemetryReport {
    let mut sys = System::new_all();
    sys.refresh_all();
    std::thread::sleep(std::time::Duration::from_millis(200));
    sys.refresh_cpu_usage();

    let total_mem = sys.total_memory().max(1);
    let used_mem = sys.used_memory();
    let mem_pct = ((used_mem as f64) / (total_mem as f64) * 1000.0).round() / 10.0;

    let dcfg = disk_config();
    let excl: std::collections::HashSet<String> = dcfg.exclude_mounts.iter().map(|m| mount_key(m)).collect();
    // Windows: the drive letters the technician picked (none = every fixed drive). A picked letter is
    // shown even when Windows calls it removable.
    let picked: std::collections::HashSet<String> = if cfg!(windows) {
        dcfg.win_drives.iter().map(|m| mount_key(m)).collect()
    } else {
        Default::default()
    };
    let mut disks: Vec<DiskInfo> = Disks::new_with_refreshed_list()
        .list()
        .iter()
        .filter(|d| {
            let key = mount_key(&d.mount_point().to_string_lossy());
            if excl.contains(&key) {
                return false;
            }
            if !picked.is_empty() {
                return picked.contains(&key);
            }
            if d.is_removable() {
                return false;
            }
            let fs = d.file_system().to_string_lossy().to_lowercase();
            !matches!(fs.as_str(), "tmpfs" | "devtmpfs" | "squashfs" | "overlay" | "iso9660" | "udf")
        })
        .take(16)
        .map(|d| {
            let tot = d.total_space().max(1) as f64;
            let avail = d.available_space() as f64;
            let used_pct = (((tot - avail) / tot) * 1000.0).round() / 10.0;
            DiskInfo {
                mount: d.mount_point().to_string_lossy().to_string(),
                total_gb: (tot / 1_073_741_824.0 * 10.0).round() / 10.0,
                used_pct,
            }
        })
        .collect();
    for m in dcfg.extra_mounts.iter().take(16) {
        let key = mount_key(m);
        if disks.len() >= 16 || excl.contains(&key) || disks.iter().any(|d| mount_key(&d.mount) == key) {
            continue;
        }
        if let Some(di) = measure_mount(m.trim()) {
            disks.push(di);
        }
    }

    #[cfg(unix)]
    let users: Vec<String> = {
        let mut seen = std::collections::HashSet::new();
        run_capture("who", &[])
            .lines()
            .filter_map(|l| l.split_whitespace().next())
            .filter(|u| seen.insert((*u).to_string()))
            .take(12)
            .map(|u| u.to_string())
            .collect()
    };
    #[cfg(not(unix))]
    let users = Users::new_with_refreshed_list()
        .list()
        .iter()
        .take(12)
        .map(|u| u.name().to_string())
        .collect();

    let (services, pending_updates, security_updates, available_updates, containers, critical_events) =
        collect_os_specific();
    let (antivirus_active, bitlocker_active) = collect_windows_security_status();
    let (reboot_pending, reboot_reasons) = collect_reboot_pending();

    TelemetryReport {
        hostname: System::host_name().unwrap_or_else(|| "unknown-host".into()),
        os: std::env::consts::OS.to_string(),
        os_version: System::long_os_version().unwrap_or_default(),
        arch: std::env::consts::ARCH.to_string(),
        agent_version: env!("CARGO_PKG_VERSION").to_string(),
        cpu_pct: (sys.global_cpu_usage() * 10.0).round() / 10.0,
        mem_pct,
        mem_used_mb: used_mem / (1024 * 1024),
        mem_total_mb: total_mem / (1024 * 1024),
        load_1m: (System::load_average().one * 100.0).round() / 100.0,
        uptime_sec: System::uptime(),
        disks,
        services,
        pending_updates,
        security_updates,
        available_updates,
        updates_scanned: updates_scanned(),
        containers,
        logged_in_users: users,
        critical_events,
        antivirus_active,
        bitlocker_active,
        reboot_pending,
        reboot_reasons,
        features: {
            let mut f: Vec<String> = vec!["fs-helper".into(), "rd-session-handover".into(), "reboot-pending".into(), "report-now".into()];
            // Remote Desktop on a Mac (mac_rd.rs); the server only offers it to agents that report this.
            if cfg!(target_os = "macos") {
                f.push("mac-rd".into());
            }
            // `rd-helper --pin-sha256`: the server passes the pin to a helper running as the signed-in user.
            if cfg!(windows) {
                f.push("rd-pin-arg".into());
            }
            f
        },
        serial_number: collect_hardware_serial(),
    }
}

fn collect_hardware_serial() -> String {
    #[cfg(target_os = "windows")]
    {
        let out = run_capture("powershell", &["-NoProfile", "-Command", "(Get-CimInstance Win32_BIOS -EA SilentlyContinue).SerialNumber"]);
        let s = out.trim().to_string();
        if !s.is_empty() && !s.eq_ignore_ascii_case("to be filled by o.e.m.") && !s.eq_ignore_ascii_case("default string") {
            return s;
        }
        return String::new();
    }
    #[cfg(target_os = "linux")]
    {
        for p in ["/sys/class/dmi/id/product_serial", "/proc/device-tree/serial-number"] {
            if let Ok(raw) = std::fs::read_to_string(p) {
                let s = raw.trim_matches(|c: char| c.is_whitespace() || c == '\0').to_string();
                if !s.is_empty() && !s.eq_ignore_ascii_case("to be filled by o.e.m.") && !s.eq_ignore_ascii_case("none") {
                    return s;
                }
            }
        }
        return String::new();
    }
    #[cfg(target_os = "macos")]
    {
        let out = run_capture("ioreg", &["-rd1", "-c", "IOPlatformExpertDevice"]);
        for line in out.lines() {
            if line.contains("IOPlatformSerialNumber") {
                if let Some(val) = line.split('"').nth(3) {
                    return val.trim().to_string();
                }
            }
        }
        return String::new();
    }
    #[cfg(not(any(target_os = "windows", target_os = "linux", target_os = "macos")))]
    {
        String::new()
    }
}

fn run_capture(bin: &str, args: &[&str]) -> String {
    let mut cmd = Command::new(bin);
    cmd.args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd.output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| String::from_utf8_lossy(&o.stdout).to_string())
        .unwrap_or_default()
}

#[cfg(target_os = "linux")]
fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    let mut services = Vec::new();
    let failed = run_capture("systemctl", &["--failed", "--no-legend", "--plain"]);
    for line in failed.lines().take(20) {
        if let Some(name) = line.split_whitespace().next() {
            services.push(ServiceInfo {
                name: name.to_string(),
                status: "failed".into(),
            });
        }
    }
    let containers: Vec<String> = run_capture("docker", &["ps", "--format", "{{.Names}}:{{.Status}}"])
        .lines()
        .take(24)
        .map(|s| s.to_string())
        .collect();
    let events: Vec<String> = run_capture("journalctl", &["-p", "err", "-n", "10", "--no-pager", "-o", "short"])
        .lines()
        .map(|s| s.to_string())
        .collect();
    let upd_lines = run_capture("apt", &["list", "--upgradable"]);
    let mut avail_updates = Vec::new();
    let mut sec_count: u32 = 0;
    for line in upd_lines.lines().skip(1).take(200) {
        if let Some((pkg_repo, rest)) = line.split_once(' ') {
            if let Some((pkg, repo)) = pkg_repo.split_once('/') {
                let avail_v = rest.split_whitespace().next().unwrap_or("").to_string();
                let cur_v = rest
                    .split("upgradable from:")
                    .nth(1)
                    .map(|s| s.trim().trim_end_matches(']').to_string())
                    .unwrap_or_default();
                let is_sec = repo.to_lowercase().contains("security");
                if is_sec {
                    sec_count += 1;
                }
                avail_updates.push(UpdateInfo {
                    id: pkg.to_string(),
                    name: pkg.to_string(),
                    current_version: cur_v,
                    available_version: avail_v,
                    severity: if is_sec { "security".into() } else { "recommended".into() },
                    source: "apt".into(),
                });
            }
        }
    }
    let pending = avail_updates.len() as u32;
    (services, pending, sec_count, avail_updates, containers, events)
}

#[cfg(target_os = "windows")]
fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    let mut services = Vec::new();
    let ps = run_capture(
        "powershell",
        &[
            "-NoProfile",
            "-Command",
            // Delayed-start and trigger-start services are normally stopped (sppsvc, MapsBroker, gupdate ...):
            // only plain Automatic services that are not running count as unhealthy.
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
    let events: Vec<String> = run_capture(
        "powershell",
        &[
            "-NoProfile",
            "-Command",
            "Get-EventLog -LogName System -EntryType Error -Newest 8 -ErrorAction SilentlyContinue | ForEach-Object { \"$($_.EventID): $($_.Source) - $($_.Message.Split([char]10)[0])\" }",
        ],
    )
    .lines()
    .map(|s| s.to_string())
    .collect();
    let (updates, _scanned) = windows_update_cache();
    let sec = updates.iter().filter(|u| u.severity == "security" || u.severity == "critical" || u.severity == "important").count() as u32;
    (services, updates.len() as u32, sec, updates, Vec::new(), events)
}

#[cfg(target_os = "windows")]
static WU_CACHE: std::sync::Mutex<Option<Vec<UpdateInfo>>> = std::sync::Mutex::new(None);

/// Missing Windows updates from a Windows Update Agent search that runs in a background thread right
/// after the agent starts and then every 6 hours (a search can take minutes, so telemetry never waits).
/// Read-only, so it works without remote script execution.
#[cfg(target_os = "windows")]
fn windows_update_cache() -> (Vec<UpdateInfo>, bool) {
    static START: std::sync::Once = std::sync::Once::new();
    START.call_once(|| {
        std::thread::spawn(|| loop {
            let out = run_capture("powershell", &["-NoProfile", "-NonInteractive", "-Command", WU_SCAN_PS]);
            if let Some(line) = out.lines().rev().find(|l| l.trim_start().starts_with('[')) {
                if let Ok(list) = serde_json::from_str::<Vec<UpdateInfo>>(line.trim()) {
                    if let Ok(mut c) = WU_CACHE.lock() {
                        *c = Some(list);
                    }
                }
            }
            std::thread::sleep(std::time::Duration::from_secs(6 * 3600));
        });
    });
    match WU_CACHE.lock().ok().and_then(|c| c.clone()) {
        Some(list) => (list, true),
        None => (Vec::new(), false),
    }
}

#[cfg(target_os = "windows")]
const WU_SCAN_PS: &str = r#"$ErrorActionPreference = 'Stop'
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
fn updates_scanned() -> bool {
    WU_CACHE.lock().map(|c| c.is_some()).unwrap_or(false)
}

#[cfg(not(target_os = "windows"))]
fn updates_scanned() -> bool {
    true
}

#[cfg(target_os = "macos")]
fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    let mut services = Vec::new();
    let lc = run_capture("launchctl", &["list"]);
    for line in lc.lines().skip(1).take(120) {
        let cols: Vec<&str> = line.split_whitespace().collect();
        // Not running and last exit > 0. Negative values are signals launchd itself sends to idle on-demand
        // jobs, and Apple's own jobs (com.apple.*) exit that way all the time: only third-party jobs that
        // failed with an error count as unhealthy.
        let failed = cols.len() >= 3
            && cols[0] == "-"
            && cols[1].parse::<i64>().map(|c| c > 0).unwrap_or(false)
            && !cols[2].starts_with("com.apple.");
        if failed {
            services.push(ServiceInfo {
                name: cols[2].to_string(),
                status: format!("exit:{}", cols[1]),
            });
            if services.len() >= 20 {
                break;
            }
        }
    }
    let mut avail_updates = Vec::new();
    let mut sec_count: u32 = 0;
    let su = run_capture("softwareupdate", &["--list", "--no-scan"]);
    for line in su.lines() {
        let t = line.trim();
        if let Some(rest) = t.strip_prefix("* Label:") {
            let lbl = rest.trim().to_string();
            let is_sec = lbl.to_lowercase().contains("security") || lbl.to_lowercase().contains("rapid");
            if is_sec {
                sec_count += 1;
            }
            avail_updates.push(UpdateInfo {
                id: lbl.clone(),
                name: lbl,
                current_version: String::new(),
                available_version: "macOS".into(),
                severity: if is_sec { "security".into() } else { "recommended".into() },
                source: "softwareupdate".into(),
            });
        }
    }
    let brew = {
        let mut out = String::new();
        for bpath in ["/opt/homebrew/bin/brew", "/usr/local/bin/brew"] {
            if std::path::Path::new(bpath).exists() {
                let dir = std::path::Path::new(bpath).parent().and_then(|p| p.to_str()).unwrap_or("/opt/homebrew/bin");
                let owner = run_capture("stat", &["-f", "%Su", dir]).trim().to_string();
                if !owner.is_empty() && owner != "root" {
                    out = run_capture("sudo", &["-u", &owner, "-H", bpath, "outdated", "--verbose"]);
                } else {
                    out = run_capture(bpath, &["outdated", "--verbose"]);
                }
                break;
            }
        }
        out
    };
    for line in brew.lines().take(100) {
        let parts: Vec<&str> = line.split_whitespace().collect();
        if !parts.is_empty() {
            avail_updates.push(UpdateInfo {
                id: parts[0].to_string(),
                name: parts[0].to_string(),
                current_version: parts.get(1).unwrap_or(&"").trim_matches(&['(', ')'][..]).to_string(),
                available_version: parts.last().unwrap_or(&"").to_string(),
                severity: "recommended".into(),
                source: "homebrew".into(),
            });
        }
    }
    let mut events = Vec::new();
    let fv = run_capture("fdesetup", &["status"]);
    if !fv.trim().is_empty() {
        events.push(format!("FileVault: {}", fv.trim()));
    }
    let batt = run_capture("pmset", &["-g", "batt"]);
    // `pmset -g batt` says e.g. "-InternalBattery-0 (id=…) 53%; discharging; 1:46 remaining present: true";
    // only the percentage is worth showing. Macs without a battery print no percentage.
    if let Some(pct) = batt
        .lines()
        .nth(1)
        .and_then(|line| line.split_whitespace().find(|w| w.trim_end_matches(';').ends_with('%')))
    {
        events.push(format!("Battery: {}", pct.trim_end_matches(';')));
    }
    let pending = avail_updates.len() as u32;
    (services, pending, sec_count, avail_updates, Vec::new(), events)
}

#[cfg(not(any(target_os = "linux", target_os = "windows", target_os = "macos")))]
fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    (Vec::new(), 0, 0, Vec::new(), Vec::new(), Vec::new())
}

#[cfg(target_os = "windows")]
fn collect_windows_security_status() -> (Option<bool>, Option<bool>) {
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

#[cfg(not(target_os = "windows"))]
fn collect_windows_security_status() -> (Option<bool>, Option<bool>) {
    (None, None)
}

/// Windows: the registry keys Windows Update and component servicing leave until the next restart, and a
/// computer rename waiting for one. Read with reg.exe (no PowerShell).
#[cfg(target_os = "windows")]
fn collect_reboot_pending() -> (Option<bool>, Vec<String>) {
    let key_exists = |k: &str| run_capture("reg", &["query", k]).contains("HKEY_LOCAL_MACHINE");
    let mut why = Vec::new();
    if key_exists(r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired") {
        why.push("Windows Update".to_string());
    }
    if key_exists(r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending") {
        why.push("Component servicing".to_string());
    }
    let name = |k: &str| {
        run_capture("reg", &["query", k, "/v", "ComputerName"])
            .lines()
            .find(|l| l.contains("REG_SZ"))
            .and_then(|l| l.split_whitespace().last().map(|x| x.to_ascii_lowercase()))
    };
    let active = name(r"HKLM\SYSTEM\CurrentControlSet\Control\ComputerName\ActiveComputerName");
    let pending = name(r"HKLM\SYSTEM\CurrentControlSet\Control\ComputerName\ComputerName");
    if let (Some(a), Some(p)) = (active, pending) {
        if a != p {
            why.push("Computer rename".to_string());
        }
    }
    (Some(!why.is_empty()), why)
}

/// Linux: Debian/Ubuntu write /var/run/reboot-required; RHEL-likes answer `needs-restarting -r` with exit 1.
#[cfg(not(target_os = "windows"))]
fn collect_reboot_pending() -> (Option<bool>, Vec<String>) {
    if std::path::Path::new("/var/run/reboot-required").exists() {
        let pkgs = std::fs::read_to_string("/var/run/reboot-required.pkgs").unwrap_or_default();
        let mut why: Vec<String> = pkgs.lines().map(|l| l.trim().to_string()).filter(|l| !l.is_empty()).take(5).collect();
        if why.is_empty() {
            why.push("Package updates".to_string());
        }
        return (Some(true), why);
    }
    match Command::new("needs-restarting").arg("-r").output() {
        Ok(o) => match o.status.code() {
            Some(1) => (Some(true), vec!["Package updates".to_string()]),
            Some(0) => (Some(false), Vec::new()),
            _ => (None, Vec::new()),
        },
        // Neither mechanism exists (e.g. Alpine, Arch): unknown, not "no".
        Err(_) => (Some(false).filter(|_| std::path::Path::new("/var/lib/dpkg").exists()), Vec::new()),
    }
}
