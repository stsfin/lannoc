//! Native cross-platform system telemetry collectors (Linux & Windows).

use serde::{Deserialize, Serialize};
use std::process::Command;
use sysinfo::{Disks, System};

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

#[derive(Debug, Clone, Serialize)]
pub struct UserAccountInfo {
    pub name: String,
    pub disabled: bool,
    pub signed_in: bool,
}

#[derive(Debug, Clone, Default)]
struct HardwareInfo {
    serial_number: String,
    manufacturer: String,
    model: String,
    form_factor: String,
}

static HARDWARE_INFO: std::sync::OnceLock<HardwareInfo> = std::sync::OnceLock::new();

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
    /// How long ago the search behind available_updates ended: the list is sent with every check-in.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub updates_scan_age_sec: Option<u64>,
    pub containers: Vec<String>,
    pub logged_in_users: Vec<String>,
    pub user_accounts: Vec<UserAccountInfo>,
    pub critical_events: Vec<String>,
    /// Windows only, and only in the check-ins right after it was read; the server keeps the list until the next one.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub event_logs: Option<Vec<serde_json::Value>>,
    pub antivirus_active: Option<bool>,
    pub bitlocker_active: Option<bool>,
    /// The OS wants a restart (updates or a rename waiting for it); None when it cannot be told.
    pub reboot_pending: Option<bool>,
    pub reboot_reasons: Vec<String>,
    /// What this build can do beyond the basics, so the server knows before it asks (e.g. "fs-helper").
    pub features: Vec<String>,
    pub serial_number: String,
    pub manufacturer: String,
    pub model: String,
    pub form_factor: String,
    pub warranty_end: String,
    pub warranty_tier: String,
    pub package_managers: Vec<String>,
    pub safe_mode: String,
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

    let (users, user_accounts) = collect_users();
    let hw = collect_hardware_info();
    let (warranty_end, warranty_tier) = collect_local_warranty();

    let (services, pending_updates, security_updates, available_updates, containers, critical_events) =
        collect_os_specific();
    let (antivirus_active, bitlocker_active) = collect_windows_security_status();
    let (reboot_pending, reboot_reasons) = collect_reboot_pending();

    TelemetryReport {
        hostname: System::host_name().unwrap_or_else(|| "unknown-host".into()),
        os: std::env::consts::OS.to_string(),
        os_version: System::long_os_version().unwrap_or_default().trim().replacen("MacOS", "macOS", 1),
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
        updates_scan_age_sec: updates_scan_age_sec(),
        containers,
        logged_in_users: users,
        user_accounts,
        critical_events,
        event_logs: EVENT_LOG.lock().ok().and_then(|mut next| next.take()),
        antivirus_active,
        bitlocker_active,
        reboot_pending,
        reboot_reasons,
        features: {
            let mut f: Vec<String> = vec!["fs-helper".into(), "fs-own-config".into(), "rd-session-handover".into(), "reboot-pending".into(), "report-now".into()];
            #[cfg(feature = "rd-webrtc")]
            f.push("rd-webrtc".into());
            // Remote Desktop on a Mac (mac_rd.rs); the server only offers it to agents that report this.
            if cfg!(target_os = "macos") {
                f.push("mac-rd".into());
            }
            // `rd-helper --pin-sha256`: the server passes the pin to a helper running as the signed-in user.
            if cfg!(windows) {
                f.push("rd-pin-arg".into());
                f.push("native-win-collectors".into());
            }
            f
        },
        serial_number: hw.serial_number,
        manufacturer: hw.manufacturer,
        model: hw.model,
        form_factor: hw.form_factor,
        warranty_end,
        warranty_tier,
        package_managers: collect_package_managers(),
        safe_mode: {
            #[cfg(windows)]
            { crate::win_native::detect_safe_mode_native() }
            #[cfg(not(windows))]
            { String::new() }
        },
    }
}

fn has_bin(name: &str) -> bool {
    if let Ok(path_var) = std::env::var("PATH") {
        for dir in std::env::split_paths(&path_var) {
            let full = dir.join(name);
            if full.is_file() {
                return true;
            }
            #[cfg(windows)]
            if dir.join(format!("{name}.exe")).is_file() {
                return true;
            }
        }
    }
    #[cfg(unix)]
    for dir in ["/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin", "/opt/homebrew/bin"] {
        if std::path::Path::new(dir).join(name).is_file() {
            return true;
        }
    }
    false
}

fn collect_package_managers() -> Vec<String> {
    let mut out = Vec::new();
    #[cfg(target_os = "linux")]
    {
        if has_bin("apt-get") { out.push("apt".into()); }
        if has_bin("dnf") { out.push("dnf".into()); }
        else if has_bin("yum") { out.push("yum".into()); }
        if has_bin("zypper") { out.push("zypper".into()); }
        if has_bin("apk") { out.push("apk".into()); }
        if has_bin("pacman") { out.push("pacman".into()); }
        if has_bin("flatpak") { out.push("flatpak".into()); }
        if has_bin("snap") { out.push("snap".into()); }
    }
    #[cfg(target_os = "windows")]
    {
        out.push("windows-update".into());
        if has_bin("winget") { out.push("winget".into()); }
        if has_bin("choco") { out.push("choco".into()); }
    }
    #[cfg(target_os = "macos")]
    {
        out.push("softwareupdate".into());
        if has_bin("brew") { out.push("homebrew".into()); }
    }
    out
}

fn collect_local_warranty() -> (String, String) {
    #[cfg(target_os = "macos")]
    {
        let mut candidates: Vec<(std::time::SystemTime, std::path::PathBuf)> = Vec::new();
        let mut homes: Vec<std::path::PathBuf> = vec![std::path::PathBuf::from("/var/root")];
        if let Ok(rd) = std::fs::read_dir("/Users") {
            for ent in rd.flatten() {
                let p = ent.path();
                if p.is_dir() {
                    homes.push(p);
                }
            }
        }
        for home in homes {
            let dir = home.join("Library/Application Support/com.apple.NewDeviceOutreach");
            if let Ok(rd) = std::fs::read_dir(&dir) {
                for ent in rd.flatten() {
                    let name = ent.file_name().to_string_lossy().to_string();
                    if !name.contains("_Warranty") {
                        continue;
                    }
                    let path = ent.path();
                    if path.is_file() {
                        let mtime = ent.metadata().and_then(|m| m.modified()).unwrap_or(std::time::SystemTime::UNIX_EPOCH);
                        candidates.push((mtime, path));
                    }
                }
            }
        }
        candidates.sort_by(|a, b| b.0.cmp(&a.0));
        for (_, path) in candidates {
            let Some(p_str) = path.to_str() else { continue };
            let raw_end = run_capture("defaults", &["read", p_str, "coverageEndDate"]);
            let trimmed = raw_end.trim();
            if trimmed.is_empty() {
                continue;
            }
            let iso = if let Ok(epoch) = trimmed.parse::<f64>() {
                let secs = (epoch as i64).to_string();
                run_capture("date", &["-u", "-r", &secs, "+%Y-%m-%d"]).trim().to_string()
            } else if trimmed.len() >= 10 && trimmed.as_bytes()[4] == b'-' && trimmed.as_bytes()[7] == b'-' {
                trimmed[..10].to_string()
            } else {
                String::new()
            };
            if iso.len() == 10 {
                let label = run_capture("defaults", &["read", p_str, "coverageLocalizedLabel"]).trim().to_string();
                let tier = if !label.is_empty() { label } else { "AppleCare / Limited Warranty".to_string() };
                return (iso, tier);
            }
        }
        (String::new(), String::new())
    }
    #[cfg(not(target_os = "macos"))]
    {
        (String::new(), String::new())
    }
}

fn clean_hw_str(raw: &str) -> String {
    let s = raw.trim_matches(|c: char| c.is_whitespace() || c == '\0').trim().to_string();
    let low = s.to_ascii_lowercase();
    if s.is_empty()
        || matches!(
            low.as_str(),
            "to be filled by o.e.m."
                | "default string"
                | "system manufacturer"
                | "system product name"
                | "system version"
                | "not specified"
                | "not applicable"
                | "none"
                | "n/a"
                | "invalid"
                | "00000000"
                | "0"
                | "o.e.m."
        )
    {
        return String::new();
    }
    s
}

fn classify_form_factor(manufacturer: &str, model: &str, chassis_types: &[u32], has_battery: bool) -> String {
    let combo = format!("{} {}", manufacturer, model).to_ascii_lowercase();
    for vm_kw in [
        "vmware",
        "virtualbox",
        "qemu",
        "kvm",
        "bochs",
        "xen",
        "parallels",
        "virtual machine",
        "openstack",
        "google compute",
        "amazon ec2",
        "hvm domu",
        "bhyve",
        "proxmox",
    ] {
        if combo.contains(vm_kw) {
            return "VM".to_string();
        }
    }
    for &ct in chassis_types {
        match ct {
            8 | 9 | 10 | 11 | 12 | 14 | 18 | 21 | 30 | 31 | 32 => return "Laptop".to_string(),
            17 | 23 | 28 | 29 => return "Server".to_string(),
            3 | 4 | 5 | 6 | 7 | 13 | 15 | 16 | 24 | 34 | 35 | 36 => return "Desktop".to_string(),
            _ => {}
        }
    }
    if combo.contains("raspberry pi") || combo.contains("orange pi") || combo.contains("rock pi") || combo.contains("jetson") {
        return "Single-Board".to_string();
    }
    if has_battery
        || ["macbook", "thinkpad", "latitude", "elitebook", "probook", "zbook", "zenbook", "ideapad", "yoga", "laptop", "notebook", "surface book", "surface laptop"]
            .iter()
            .any(|kw| combo.contains(kw))
    {
        return "Laptop".to_string();
    }
    if ["poweredge", "proliant", "thinksystem", "thinkserver", "primergy", "rack", "server"]
        .iter()
        .any(|kw| combo.contains(kw))
    {
        return "Server".to_string();
    }
    if ["macmini", "imac", "macpro", "macstudio", "optiplex", "thinkcentre", "prodesk", "elitedesk", "nuc"]
        .iter()
        .any(|kw| combo.contains(kw))
    {
        return "Desktop".to_string();
    }
    String::new()
}

fn collect_hardware_info() -> HardwareInfo {
    HARDWARE_INFO.get_or_init(query_hardware_info).clone()
}

fn query_hardware_info() -> HardwareInfo {
    #[cfg(target_os = "windows")]
    {
        // Phase 24.2: Try native Win32 SMBIOS + PowerStatus + Registry BIOS first (zero PowerShell, <2ms).
        if let Some((raw_serial, raw_mfr, raw_model, chassis, has_battery)) = crate::win_native::collect_hardware_native() {
            let serial_number = clean_hw_str(&raw_serial);
            let manufacturer = clean_hw_str(&raw_mfr);
            let model = clean_hw_str(&raw_model);
            let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
            return HardwareInfo { serial_number, manufacturer, model, form_factor };
        }
        let ps = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;\
                  $cs=Get-CimInstance Win32_ComputerSystem -EA SilentlyContinue;\
                  $enc=Get-CimInstance Win32_SystemEnclosure -EA SilentlyContinue|Select-Object -First 1;\
                  $bios=Get-CimInstance Win32_BIOS -EA SilentlyContinue;\
                  $bat=[bool](Get-CimInstance Win32_Battery -EA SilentlyContinue);\
                  [PSCustomObject]@{serial=[string]$bios.SerialNumber;manufacturer=[string]$cs.Manufacturer;model=[string]$cs.Model;chassis=@($enc.ChassisTypes);battery=$bat}|ConvertTo-Json -Compress";
        let out = run_capture("powershell", &["-NoProfile", "-Command", ps]);
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(out.trim()) {
            let serial_number = clean_hw_str(v.get("serial").and_then(|x| x.as_str()).unwrap_or(""));
            let manufacturer = clean_hw_str(v.get("manufacturer").and_then(|x| x.as_str()).unwrap_or(""));
            let model = clean_hw_str(v.get("model").and_then(|x| x.as_str()).unwrap_or(""));
            let chassis: Vec<u32> = match v.get("chassis") {
                Some(serde_json::Value::Array(arr)) => arr.iter().filter_map(|x| x.as_u64().map(|n| n as u32)).collect(),
                Some(serde_json::Value::Number(n)) => n.as_u64().map(|x| vec![x as u32]).unwrap_or_default(),
                _ => Vec::new(),
            };
            let has_battery = v.get("battery").and_then(|x| x.as_bool()).unwrap_or(false);
            let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
            return HardwareInfo { serial_number, manufacturer, model, form_factor };
        }
        return HardwareInfo::default();
    }
    #[cfg(target_os = "linux")]
    {
        let read_first = |paths: &[&str]| -> String {
            for p in paths {
                if let Ok(raw) = std::fs::read_to_string(p) {
                    let s = clean_hw_str(&raw);
                    if !s.is_empty() {
                        return s;
                    }
                }
            }
            String::new()
        };
        let serial_number = read_first(&["/sys/class/dmi/id/product_serial", "/proc/device-tree/serial-number"]);
        let mut manufacturer = read_first(&["/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/board_vendor"]);
        let model = read_first(&["/sys/class/dmi/id/product_name", "/sys/class/dmi/id/board_name", "/proc/device-tree/model"]);
        if manufacturer.is_empty() && model.to_ascii_lowercase().contains("raspberry pi") {
            manufacturer = "Raspberry Pi".to_string();
        }
        let mut chassis = Vec::new();
        if let Ok(raw) = std::fs::read_to_string("/sys/class/dmi/id/chassis_type") {
            if let Ok(ct) = raw.trim().parse::<u32>() {
                chassis.push(ct);
            }
        }
        let has_battery = std::fs::read_dir("/sys/class/power_supply")
            .ok()
            .map(|rd| {
                rd.filter_map(|e| e.ok())
                    .any(|e| e.file_name().to_string_lossy().starts_with("BAT"))
            })
            .unwrap_or(false);
        let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
        return HardwareInfo { serial_number, manufacturer, model, form_factor };
    }
    #[cfg(target_os = "macos")]
    {
        let mut serial_number = String::new();
        let out = run_capture("ioreg", &["-rd1", "-c", "IOPlatformExpertDevice"]);
        for line in out.lines() {
            if line.contains("IOPlatformSerialNumber") {
                if let Some(val) = line.split('"').nth(3) {
                    serial_number = clean_hw_str(val);
                    break;
                }
            }
        }
        let manufacturer = "Apple".to_string();
        let model = clean_hw_str(&run_capture("sysctl", &["-n", "hw.model"]));
        let has_battery = run_capture("ioreg", &["-rc", "AppleSmartBattery"]).contains("BatteryInstalled");
        let form_factor = classify_form_factor(&manufacturer, &model, &[], has_battery);
        return HardwareInfo { serial_number, manufacturer, model, form_factor };
    }
    #[cfg(not(any(target_os = "windows", target_os = "linux", target_os = "macos")))]
    {
        HardwareInfo::default()
    }
}

fn is_service_account(name: &str) -> bool {
    let n = name.trim();
    if n.is_empty() || n.ends_with('$') {
        return true;
    }
    let low = n.to_ascii_lowercase();
    if matches!(
        low.as_str(),
        "defaultaccount"
            | "wdagutilityaccount"
            | "wsiaccount"
            | "system"
            | "local service"
            | "network service"
            | "anonymous logon"
            | "iusr"
            | "iwam"
            | "aspnet"
            | "sqldebugger"
            | "sshd"
            | "inteltelemetryagent"
            | "defaultapppool"
            | "iis_iusrs"
            | "nobody"
            | "daemon"
    ) {
        return true;
    }
    for pfx in [
        "dwm-",
        "umfd-",
        "iusr_",
        "iwam_",
        "nt authority\\",
        "nt service\\",
        "font driver host\\",
        "window manager\\",
        "healthmailbox",
        "sm_",
        "mssql",
        "sql",
        "sshd_",
        "__vmware",
        "inteltelemetry",
    ] {
        if low.starts_with(pfx) {
            return true;
        }
    }
    false
}

fn collect_users() -> (Vec<String>, Vec<UserAccountInfo>) {
    #[cfg(target_os = "windows")]
    {
        // Phase 24.2: Native Win32 NetUserEnum + WTSQuerySessionInformationW (zero PowerShell, native UTF-16 -> UTF-8).
        if let Some((signed_vals, raw_accts)) = crate::win_native::collect_users_native() {
            let mut accounts: Vec<UserAccountInfo> = Vec::new();
            let mut seen = std::collections::HashSet::new();
            let mut signed_set = std::collections::HashSet::new();
            for s in &signed_vals {
                let n = s.trim();
                if !is_service_account(n) {
                    signed_set.insert(n.to_ascii_lowercase());
                }
            }
            for (raw_name, disabled) in raw_accts {
                let name = raw_name.trim().to_string();
                if is_service_account(&name) || !seen.insert(name.to_ascii_lowercase()) {
                    continue;
                }
                let signed_in = signed_set.contains(&name.to_ascii_lowercase());
                accounts.push(UserAccountInfo { name, disabled, signed_in });
            }
            for s in &signed_vals {
                let name = s.trim().to_string();
                if !is_service_account(&name) && seen.insert(name.to_ascii_lowercase()) {
                    accounts.push(UserAccountInfo { name, disabled: false, signed_in: true });
                }
            }
            accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.to_ascii_lowercase().cmp(&b.name.to_ascii_lowercase())));
            accounts.truncate(24);
            let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
            return (names, accounts);
        }
        let ps = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;\
                  $signed=@();\
                  $cs=(Get-CimInstance Win32_ComputerSystem -EA SilentlyContinue).UserName;\
                  if($cs){$signed+=($cs -split '\\\\')[-1]};\
                  try{foreach($l in (quser 2>$null)){if($l -match '^\\s*>?(\\S+)\\s+.*Active'){$signed+=$Matches[1]}}}catch{};\
                  $accts=@(Get-CimInstance Win32_UserAccount -Filter 'LocalAccount=True' -EA SilentlyContinue|ForEach-Object{\
                    [PSCustomObject]@{name=[string]$_.Name;disabled=[bool]$_.Disabled}\
                  });\
                  [PSCustomObject]@{signed=$signed;accounts=$accts}|ConvertTo-Json -Compress -Depth 3";
        let out = run_capture("powershell", &["-NoProfile", "-Command", ps]);
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(out.trim()) {
            let mut signed_set = std::collections::HashSet::new();
            let signed_vals: Vec<&str> = match v.get("signed") {
                Some(serde_json::Value::Array(arr)) => arr.iter().filter_map(|x| x.as_str()).collect(),
                Some(serde_json::Value::String(s)) => vec![s.as_str()],
                _ => Vec::new(),
            };
            for s in &signed_vals {
                let n = s.trim();
                if !is_service_account(n) {
                    signed_set.insert(n.to_ascii_lowercase());
                }
            }
            let acct_vals: Vec<&serde_json::Value> = match v.get("accounts") {
                Some(serde_json::Value::Array(arr)) => arr.iter().collect(),
                Some(obj @ serde_json::Value::Object(_)) => vec![obj],
                _ => Vec::new(),
            };
            for a in acct_vals {
                let name = a.get("name").and_then(|x| x.as_str()).unwrap_or("").trim().to_string();
                if is_service_account(&name) || !seen.insert(name.to_ascii_lowercase()) {
                    continue;
                }
                let disabled = a.get("disabled").and_then(|x| x.as_bool()).unwrap_or(false);
                let signed_in = signed_set.contains(&name.to_ascii_lowercase());
                accounts.push(UserAccountInfo { name, disabled, signed_in });
            }
            for s in signed_vals {
                let name = s.trim().to_string();
                if !is_service_account(&name) && seen.insert(name.to_ascii_lowercase()) {
                    accounts.push(UserAccountInfo { name, disabled: false, signed_in: true });
                }
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.to_ascii_lowercase().cmp(&b.name.to_ascii_lowercase())));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(target_os = "linux")]
    {
        let mut signed_set = std::collections::HashSet::new();
        for l in run_capture("who", &[]).lines() {
            if let Some(u) = l.split_whitespace().next() {
                if !is_service_account(u) {
                    signed_set.insert(u.to_string());
                }
            }
        }
        let mut locked_set = std::collections::HashSet::new();
        if let Ok(shadow) = std::fs::read_to_string("/etc/shadow") {
            for line in shadow.lines() {
                let mut parts = line.split(':');
                if let (Some(u), Some(pw)) = (parts.next(), parts.next()) {
                    if pw.starts_with('!') || pw.starts_with('*') {
                        locked_set.insert(u.to_string());
                    }
                }
            }
        }
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        if let Ok(passwd) = std::fs::read_to_string("/etc/passwd") {
            for line in passwd.lines() {
                let parts: Vec<&str> = line.split(':').collect();
                if parts.len() < 7 {
                    continue;
                }
                let name = parts[0];
                let uid: u32 = match parts[2].parse() {
                    Ok(v) => v,
                    Err(_) => continue,
                };
                let shell = parts[6];
                let nologin = shell.ends_with("/nologin") || shell.ends_with("/false") || shell.ends_with("/sync");
                if is_service_account(name) {
                    continue;
                }
                let is_human = uid >= 1000 && uid < 65000;
                let is_signed = signed_set.contains(name);
                if (is_human || is_signed) && seen.insert(name.to_ascii_lowercase()) {
                    let disabled = !is_signed && (nologin || locked_set.contains(name));
                    accounts.push(UserAccountInfo {
                        name: name.to_string(),
                        disabled,
                        signed_in: is_signed,
                    });
                }
            }
        }
        for u in &signed_set {
            if seen.insert(u.to_ascii_lowercase()) {
                accounts.push(UserAccountInfo { name: u.clone(), disabled: false, signed_in: true });
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.cmp(&b.name)));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(target_os = "macos")]
    {
        let mut signed_set = std::collections::HashSet::new();
        for l in run_capture("who", &[]).lines() {
            if let Some(u) = l.split_whitespace().next() {
                if !is_service_account(u) {
                    signed_set.insert(u.to_string());
                }
            }
        }
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        for line in run_capture("dscl", &[".", "-list", "/Users", "UniqueID"]).lines() {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() < 2 {
                continue;
            }
            let name = parts[0];
            let uid: i32 = match parts[1].parse() {
                Ok(v) => v,
                Err(_) => continue,
            };
            if name.starts_with('_') || uid < 500 || is_service_account(name) {
                continue;
            }
            if seen.insert(name.to_ascii_lowercase()) {
                let is_signed = signed_set.contains(name);
                let shell = run_capture("dscl", &[".", "-read", &format!("/Users/{}", name), "UserShell"]);
                let auth = run_capture("dscl", &[".", "-read", &format!("/Users/{}", name), "AuthenticationAuthority"]);
                let disabled = !is_signed && (shell.contains("/usr/bin/false") || auth.contains("DisabledUser"));
                accounts.push(UserAccountInfo {
                    name: name.to_string(),
                    disabled,
                    signed_in: is_signed,
                });
            }
        }
        for u in &signed_set {
            if seen.insert(u.to_ascii_lowercase()) {
                accounts.push(UserAccountInfo { name: u.clone(), disabled: false, signed_in: true });
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.cmp(&b.name)));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(not(any(target_os = "windows", target_os = "linux", target_os = "macos")))]
    {
        (Vec::new(), Vec::new())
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
    let (updates, _scanned) = update_cache();
    let sec = security_count(&updates);
    (services, updates.len() as u32, sec, updates, containers, events)
}

#[cfg(target_os = "linux")]
fn scan_updates() -> Option<Vec<UpdateInfo>> {
    let mut avail_updates = Vec::new();
    if has_bin("apt") {
        let upd_lines = run_capture("apt", &["list", "--upgradable"]);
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
    } else if has_bin("pacman") {
        let out = if has_bin("checkupdates") { run_capture("checkupdates", &[]) } else { run_capture("pacman", &["-Qu"]) };
        for line in out.lines().take(200) {
            let p: Vec<&str> = line.split_whitespace().collect();
            if p.len() >= 4 && p[2] == "->" {
                avail_updates.push(UpdateInfo {
                    id: p[0].to_string(),
                    name: p[0].to_string(),
                    current_version: p[1].to_string(),
                    available_version: p[3].to_string(),
                    severity: "recommended".into(),
                    source: "pacman".into(),
                });
            }
        }
    } else if has_bin("zypper") {
        let out = run_capture("zypper", &["--non-interactive", "list-updates"]);
        for line in out.lines().take(250) {
            let cols: Vec<&str> = line.split('|').map(|s| s.trim()).collect();
            if cols.len() >= 5 && cols[0] == "v" {
                avail_updates.push(UpdateInfo {
                    id: cols[2].to_string(),
                    name: cols[2].to_string(),
                    current_version: cols[3].to_string(),
                    available_version: cols[4].to_string(),
                    severity: "recommended".into(),
                    source: "zypper".into(),
                });
            }
        }
    } else if has_bin("apk") {
        let out = run_capture("apk", &["list", "-u"]);
        for line in out.lines().take(200) {
            if let Some(first) = line.split_whitespace().next() {
                let pkg = first.split('-').next().unwrap_or(first);
                if !pkg.is_empty() {
                    avail_updates.push(UpdateInfo {
                        id: pkg.to_string(),
                        name: first.to_string(),
                        current_version: String::new(),
                        available_version: first.to_string(),
                        severity: "recommended".into(),
                        source: "apk".into(),
                    });
                }
            }
        }
    }
    if has_bin("flatpak") && avail_updates.len() < 200 {
        let out = run_capture("flatpak", &["remote-ls", "--updates", "--columns=application,version"]);
        for line in out.lines().take(60) {
            let cols: Vec<&str> = line.split('\t').collect();
            let app = cols.first().map(|s| s.trim()).unwrap_or("");
            if !app.is_empty() {
                avail_updates.push(UpdateInfo {
                    id: format!("flatpak:{app}"),
                    name: app.to_string(),
                    current_version: String::new(),
                    available_version: cols.get(1).map(|s| s.trim().to_string()).unwrap_or_default(),
                    severity: "recommended".into(),
                    source: "flatpak".into(),
                });
            }
        }
    }
    if has_bin("snap") && avail_updates.len() < 200 {
        let out = run_capture("snap", &["refresh", "--list"]);
        for line in out.lines().skip(1).take(60) {
            let cols: Vec<&str> = line.split_whitespace().collect();
            if cols.len() >= 2 && !cols[0].is_empty() {
                avail_updates.push(UpdateInfo {
                    id: format!("snap:{}", cols[0]),
                    name: cols[0].to_string(),
                    current_version: String::new(),
                    available_version: cols[1].to_string(),
                    severity: "recommended".into(),
                    source: "snap".into(),
                });
            }
        }
    }
    Some(avail_updates)
}

#[cfg(target_os = "windows")]
fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    let mut services = Vec::new();
    // Phase 24.2: Native Win32 SCM enumeration (zero PowerShell, skips delayed-auto & trigger-start).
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
    let (updates, _scanned) = update_cache();
    let sec = security_count(&updates);
    (services, updates.len() as u32, sec, updates, Vec::new(), events)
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

/// The event log for the next check-in. Only there when it has just been read, so that not every check-in carries it.
static EVENT_LOG: std::sync::Mutex<Option<Vec<serde_json::Value>>> = std::sync::Mutex::new(None);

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

#[cfg(test)]
mod event_log_tests {
    #[test]
    fn only_errors_of_the_system_log_are_listed() {
        let ev = |log: &str, level: &str| serde_json::json!({"log": log, "level": level, "event_id": "7034", "source": "SCM", "message": "ended"});
        let lines = super::system_error_lines(&[ev("System", "Error"), ev("System", "Warning"), ev("Application", "Error"), ev("System", "Critical")]);
        assert_eq!(lines, vec!["7034: SCM - ended", "7034: SCM - ended"]);
    }
}

/// The last search and when it ended.
static UPDATE_CACHE: std::sync::Mutex<Option<(Vec<UpdateInfo>, std::time::Instant)>> = std::sync::Mutex::new(None);
/// A Windows Update search takes minutes; the package tools of Linux and macOS take seconds.
const UPDATE_SCAN_EVERY_SEC: u64 = if cfg!(target_os = "windows") { 6 * 3600 } else { 15 * 60 };

/// Missing updates, from a search in a background thread right after the agent starts and then every
/// UPDATE_SCAN_EVERY_SEC. A check-in never waits for it: also `softwareupdate --no-scan`, flatpak or zypper use the network,
/// and on an isolated endpoint they hang, while "Restore network" waits for the next check-in.
fn update_cache() -> (Vec<UpdateInfo>, bool) {
    static START: std::sync::Once = std::sync::Once::new();
    START.call_once(|| {
        std::thread::spawn(|| loop {
            if let Some(list) = scan_updates() {
                if let Ok(mut c) = UPDATE_CACHE.lock() {
                    *c = Some((list, std::time::Instant::now()));
                }
            }
            let next = std::time::Instant::now() + std::time::Duration::from_secs(UPDATE_SCAN_EVERY_SEC);
            while std::time::Instant::now() < next && !RESCAN_UPDATES.swap(false, std::sync::atomic::Ordering::SeqCst) {
                std::thread::sleep(std::time::Duration::from_secs(1));
            }
        });
    });
    match UPDATE_CACHE.lock().ok().and_then(|c| c.clone()) {
        Some((list, _)) => (list, true),
        None => (Vec::new(), false),
    }
}

static RESCAN_UPDATES: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// A command that has run may have installed updates: search again soon. Not on Windows, where a search takes minutes.
pub fn rescan_updates() {
    if !cfg!(target_os = "windows") {
        RESCAN_UPDATES.store(true, std::sync::atomic::Ordering::SeqCst);
    }
}

fn security_count(updates: &[UpdateInfo]) -> u32 {
    updates.iter().filter(|u| matches!(u.severity.as_str(), "security" | "critical" | "important")).count() as u32
}

/// Read-only, so it works without remote script execution.
#[cfg(target_os = "windows")]
fn scan_updates() -> Option<Vec<UpdateInfo>> {
    let out = run_capture("powershell", &["-NoProfile", "-NonInteractive", "-Command", WU_SCAN_PS]);
    let line = out.lines().rev().find(|l| l.trim_start().starts_with('['))?;
    serde_json::from_str::<Vec<UpdateInfo>>(line.trim()).ok()
}

#[cfg(not(any(target_os = "linux", target_os = "windows", target_os = "macos")))]
fn scan_updates() -> Option<Vec<UpdateInfo>> {
    None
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

fn updates_scanned() -> bool {
    UPDATE_CACHE.lock().map(|c| c.is_some()).unwrap_or(false)
}

fn updates_scan_age_sec() -> Option<u64> {
    UPDATE_CACHE.lock().ok().and_then(|c| c.as_ref().map(|(_, at)| at.elapsed().as_secs()))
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
    let (updates, _scanned) = update_cache();
    let sec = security_count(&updates);
    (services, updates.len() as u32, sec, updates, Vec::new(), events)
}

#[cfg(target_os = "macos")]
fn scan_updates() -> Option<Vec<UpdateInfo>> {
    let mut avail_updates = Vec::new();
    let su = run_capture("softwareupdate", &["--list", "--no-scan"]);
    for line in su.lines() {
        let t = line.trim();
        if let Some(rest) = t.strip_prefix("* Label:") {
            let lbl = rest.trim().to_string();
            let is_sec = lbl.to_lowercase().contains("security") || lbl.to_lowercase().contains("rapid");
            avail_updates.push(UpdateInfo {
                id: lbl.clone(),
                name: lbl,
                current_version: String::new(),
                available_version: String::new(),
                severity: if is_sec { "security".into() } else { "recommended".into() },
                source: "softwareupdate".into(),
            });
        } else if let (Some(u), Some((_, v))) = (avail_updates.last_mut(), t.split_once("Version: ")) {
            // The line under the label: "Title: macOS Syn 14.6, Version: 14.6, Size: ..."
            u.available_version = v.split(',').next().unwrap_or("").trim().to_string();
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
    Some(avail_updates)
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

#[cfg(test)]
mod telemetry_contract_tests {
    use super::*;

    #[test]
    fn telemetry_report_serializes_all_expected_fields() {
        let rep = TelemetryReport {
            hostname: "node-01.example.invalid".to_string(),
            os: "linux".to_string(),
            os_version: "Ubuntu 24.04".to_string(),
            arch: "x86_64".to_string(),
            agent_version: env!("CARGO_PKG_VERSION").to_string(),
            cpu_pct: 5.5,
            mem_pct: 40.0,
            mem_used_mb: 1024,
            mem_total_mb: 2560,
            load_1m: 0.25,
            uptime_sec: 3600,
            disks: vec![DiskInfo { mount: "/".to_string(), total_gb: 50.0, used_pct: 20.0 }],
            services: vec![ServiceInfo { name: "sshd".to_string(), status: "running".to_string() }],
            pending_updates: 1,
            security_updates: 1,
            available_updates: vec![UpdateInfo {
                id: "pkg-1".to_string(),
                name: "pkg".to_string(),
                current_version: "1.0".to_string(),
                available_version: "1.1".to_string(),
                severity: "security".to_string(),
                source: "apt".to_string(),
            }],
            updates_scanned: true,
            updates_scan_age_sec: Some(30),
            containers: vec!["nginx:latest".to_string()],
            logged_in_users: vec!["ops".to_string()],
            user_accounts: vec![UserAccountInfo { name: "ops".to_string(), disabled: false, signed_in: true }],
            critical_events: vec![],
            event_logs: None,
            antivirus_active: Some(true),
            bitlocker_active: Some(false),
            reboot_pending: Some(false),
            reboot_reasons: vec![],
            features: vec!["fs-helper".to_string(), "report-now".to_string()],
            serial_number: "SYN-0001".to_string(),
            manufacturer: "Synthetic".to_string(),
            model: "Box".to_string(),
            form_factor: "server".to_string(),
            warranty_end: String::new(),
            warranty_tier: String::new(),
            package_managers: vec!["apt".to_string()],
            safe_mode: "read_only_telemetry".to_string(),
        };
        let v = serde_json::to_value(&rep).expect("serialize TelemetryReport");
        let obj = v.as_object().expect("JSON object");
        for k in [
            "hostname", "os", "os_version", "arch", "agent_version",
            "cpu_pct", "mem_pct", "mem_used_mb", "mem_total_mb", "load_1m", "uptime_sec",
            "disks", "services", "pending_updates", "security_updates", "available_updates",
            "updates_scanned", "updates_scan_age_sec", "containers", "logged_in_users",
            "user_accounts", "critical_events", "antivirus_active", "bitlocker_active",
            "reboot_pending", "reboot_reasons", "features", "serial_number", "manufacturer",
            "model", "form_factor", "warranty_end", "warranty_tier", "package_managers", "safe_mode",
        ] {
            assert!(obj.contains_key(k), "missing key {k}");
        }
        assert!(!obj.contains_key("event_logs"), "None event_logs must be omitted");
    }
}
