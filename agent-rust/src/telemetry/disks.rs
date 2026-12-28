//! Disk and mount-point telemetry, honoring the server's per-endpoint drive filter.

use serde::{Deserialize, Serialize};
use sysinfo::Disks;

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
    let out = super::run_capture("df", &["-kP", path]);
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

pub(super) fn collect_disks() -> Vec<DiskInfo> {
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
    disks
}

#[cfg(test)]
mod tests {
    use super::mount_key;

    #[test]
    fn mount_key_normalizes_paths_and_drive_letters() {
        assert_eq!(mount_key("/srv/"), "/srv");
        assert_eq!(mount_key("/"), "/");
        assert_eq!(mount_key("c:\\"), "C:");
        assert_eq!(mount_key("d:/"), "D:");
        assert_eq!(mount_key("E:"), "E:");
    }
}
