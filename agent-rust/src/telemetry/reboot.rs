//! Pending-reboot detection across Windows and Linux/Unix endpoints.

/// Windows: the registry keys Windows Update and component servicing leave until the next restart, and a
/// computer rename waiting for one. Read with reg.exe (no PowerShell).
#[cfg(target_os = "windows")]
pub(super) fn collect_reboot_pending() -> (Option<bool>, Vec<String>) {
    let key_exists = |k: &str| super::run_capture("reg", &["query", k]).contains("HKEY_LOCAL_MACHINE");
    let mut why = Vec::new();
    if key_exists(r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired") {
        why.push("Windows Update".to_string());
    }
    if key_exists(r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending") {
        why.push("Component servicing".to_string());
    }
    let name = |k: &str| {
        super::run_capture("reg", &["query", k, "/v", "ComputerName"])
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
pub(super) fn collect_reboot_pending() -> (Option<bool>, Vec<String>) {
    if std::path::Path::new("/var/run/reboot-required").exists() {
        let pkgs = std::fs::read_to_string("/var/run/reboot-required.pkgs").unwrap_or_default();
        let mut why: Vec<String> = pkgs.lines().map(|l| l.trim().to_string()).filter(|l| !l.is_empty()).take(5).collect();
        if why.is_empty() {
            why.push("Package updates".to_string());
        }
        return (Some(true), why);
    }
    match std::process::Command::new("needs-restarting").arg("-r").output() {
        Ok(o) => match o.status.code() {
            Some(1) => (Some(true), vec!["Package updates".to_string()]),
            Some(0) => (Some(false), Vec::new()),
            _ => (None, Vec::new()),
        },
        // Neither mechanism exists (e.g. Alpine, Arch, macOS): unknown, not "no".
        Err(_) => (Some(false).filter(|_| std::path::Path::new("/var/lib/dpkg").exists()), Vec::new()),
    }
}
