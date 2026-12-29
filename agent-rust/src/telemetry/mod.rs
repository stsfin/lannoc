//! Native cross-platform system telemetry collectors (Linux, Windows & macOS).

mod disks;
mod hardware;
#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "macos")]
mod macos;
mod reboot;
mod threat_ioc;
mod updates;
mod users;
#[cfg(windows)]
pub mod win_native;
#[cfg(any(target_os = "windows", test))]
mod windows;

use serde::{Deserialize, Serialize};
use std::process::Command;
use sysinfo::System;

pub use disks::{set_disk_config, DiskConfig, DiskInfo};
pub use threat_ioc::{ConnectionInfo, FileHashInfo};
pub use updates::rescan_updates;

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

/// The event log for the next check-in. Only there when it has just been read, so that not every check-in carries it.
pub(super) static EVENT_LOG: std::sync::Mutex<Option<Vec<serde_json::Value>>> = std::sync::Mutex::new(None);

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
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub open_connections: Vec<ConnectionInfo>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub dns_queries: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub file_hashes: Vec<FileHashInfo>,
}

pub fn collect_telemetry() -> TelemetryReport {
    let mut sys = System::new_all();
    sys.refresh_all();
    let iocs = threat_ioc::collect_cached_iocs();
    std::thread::sleep(std::time::Duration::from_millis(200));
    sys.refresh_cpu_usage();

    let total_mem = sys.total_memory().max(1);
    let used_mem = sys.used_memory();
    let mem_pct = ((used_mem as f64) / (total_mem as f64) * 1000.0).round() / 10.0;

    let disks = disks::collect_disks();
    let (users, user_accounts) = users::collect_users();
    let hw = hardware::collect_hardware_info();
    let (warranty_end, warranty_tier) = hardware::collect_local_warranty();

    let (services, pending_updates, security_updates, available_updates, containers, critical_events) =
        collect_os_specific();
    let (antivirus_active, bitlocker_active) = collect_windows_security_status();
    let (reboot_pending, reboot_reasons) = reboot::collect_reboot_pending();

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
        updates_scanned: updates::updates_scanned(),
        updates_scan_age_sec: updates::updates_scan_age_sec(),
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
            let mut f: Vec<String> = vec!["fs-helper".into(), "fs-own-config".into(), "rd-session-handover".into(), "reboot-pending".into(), "report-now".into(), "update-cache".into(), "package-mirror".into(), "network-scan".into(), "usb-log".into()];
            #[cfg(feature = "rd-webrtc")]
            f.push("rd-webrtc".into());
            // Remote Desktop on a Mac (mac_rd.rs); the server only offers it to agents that report this.
            if cfg!(target_os = "macos") {
                f.push("mac-rd".into());
                if crate::usb::MAC_BLOCK {
                    f.push("usb-guard".into());
                }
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
            { crate::windows::registry::detect_safe_mode_native() }
            #[cfg(not(windows))]
            { String::new() }
        },
        open_connections: iocs.open_connections,
        dns_queries: iocs.dns_queries,
        file_hashes: iocs.file_hashes,
    }
}

pub(super) fn has_bin(name: &str) -> bool {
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

pub(super) fn run_capture(bin: &str, args: &[&str]) -> String {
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

fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
    #[cfg(target_os = "linux")]
    { linux::collect_os_specific() }
    #[cfg(target_os = "windows")]
    { windows::collect_os_specific() }
    #[cfg(target_os = "macos")]
    { macos::collect_os_specific() }
    #[cfg(not(any(target_os = "linux", target_os = "windows", target_os = "macos")))]
    { (Vec::new(), 0, 0, Vec::new(), Vec::new(), Vec::new()) }
}

fn collect_windows_security_status() -> (Option<bool>, Option<bool>) {
    #[cfg(target_os = "windows")]
    { windows::collect_windows_security_status() }
    #[cfg(not(target_os = "windows"))]
    { (None, None) }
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
            open_connections: vec![],
            dns_queries: vec![],
            file_hashes: vec![],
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
