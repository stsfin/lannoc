//! Linux-specific telemetry: systemd failed units, Docker containers, journalctl errors, and package updates.

use super::{has_bin, run_capture, updates, ServiceInfo, UpdateInfo};

pub(super) fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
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
    let (avail, _scanned) = updates::update_cache();
    let sec = updates::security_count(&avail);
    (services, avail.len() as u32, sec, avail, containers, events)
}

pub(super) fn scan_updates() -> Option<Vec<UpdateInfo>> {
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
