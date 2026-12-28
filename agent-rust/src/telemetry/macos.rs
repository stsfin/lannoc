//! macOS-specific telemetry: launchctl jobs, FileVault/battery events, softwareupdate & Homebrew updates.

use super::{run_capture, updates, ServiceInfo, UpdateInfo};

pub(super) fn collect_os_specific() -> (Vec<ServiceInfo>, u32, u32, Vec<UpdateInfo>, Vec<String>, Vec<String>) {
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
    let (avail, _scanned) = updates::update_cache();
    let sec = updates::security_count(&avail);
    (services, avail.len() as u32, sec, avail, Vec::new(), events)
}

pub(super) fn scan_updates() -> Option<Vec<UpdateInfo>> {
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
