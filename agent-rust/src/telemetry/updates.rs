//! Background update-scan cache shared across OS collectors.

use super::UpdateInfo;

#[cfg(target_os = "linux")]
use super::linux as os_updates;
#[cfg(target_os = "macos")]
use super::macos as os_updates;
#[cfg(target_os = "windows")]
use super::windows as os_updates;

/// The last search and when it ended.
static UPDATE_CACHE: std::sync::Mutex<Option<(Vec<UpdateInfo>, std::time::Instant)>> = std::sync::Mutex::new(None);
/// A Windows Update search takes minutes; the package tools of Linux and macOS take seconds.
const UPDATE_SCAN_EVERY_SEC: u64 = if cfg!(target_os = "windows") { 6 * 3600 } else { 15 * 60 };

static RESCAN_UPDATES: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Missing updates, from a search in a background thread right after the agent starts and then every
/// UPDATE_SCAN_EVERY_SEC. A check-in never waits for it: also `softwareupdate --no-scan`, flatpak or zypper use the network,
/// and on an isolated endpoint they hang, while "Restore network" waits for the next check-in.
pub(super) fn update_cache() -> (Vec<UpdateInfo>, bool) {
    static START: std::sync::Once = std::sync::Once::new();
    START.call_once(|| {
        std::thread::spawn(|| loop {
            #[cfg(any(target_os = "linux", target_os = "windows", target_os = "macos"))]
            let found = os_updates::scan_updates();
            #[cfg(not(any(target_os = "linux", target_os = "windows", target_os = "macos")))]
            let found: Option<Vec<UpdateInfo>> = None;
            if let Some(list) = found {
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

/// A command that has run may have installed updates: search again soon. Not on Windows, where a search takes minutes.
pub fn rescan_updates() {
    if !cfg!(target_os = "windows") {
        RESCAN_UPDATES.store(true, std::sync::atomic::Ordering::SeqCst);
    }
}

pub(super) fn security_count(updates: &[UpdateInfo]) -> u32 {
    updates.iter().filter(|u| matches!(u.severity.as_str(), "security" | "critical" | "important")).count() as u32
}

pub(super) fn updates_scanned() -> bool {
    UPDATE_CACHE.lock().map(|c| c.is_some()).unwrap_or(false)
}

pub(super) fn updates_scan_age_sec() -> Option<u64> {
    UPDATE_CACHE.lock().ok().and_then(|c| c.as_ref().map(|(_, at)| at.elapsed().as_secs()))
}
