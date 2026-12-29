//! USB guard: the list of USB devices for the log of the server, and on a Mac the block of USB drives.

mod devices;
#[cfg(target_os = "macos")]
mod mac_block;

pub use devices::{devices, UsbDevice};
#[cfg(target_os = "macos")]
pub use mac_block::start as start_mac_block;

/// Off until it has been tried on a real Mac; the server has the same switch (MAC_BLOCK in z9_rmm_usb_guard.py).
pub const MAC_BLOCK: bool = false;

use reqwest::blocking::Client;
use std::sync::Mutex;
use std::time::Duration;

/// How often the computer is asked what is plugged in.
const EVERY: Duration = Duration::from_secs(10);

/// Where to report, while the server wants the log: (server, token).
static TO: Mutex<Option<(String, String)>> = Mutex::new(None);
/// Drives this computer refused since the last report.
static REFUSED: Mutex<Vec<String>> = Mutex::new(Vec::new());
static RUNNING: Mutex<bool> = Mutex::new(false);

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub fn note_refused(name: String) {
    let wanted = TO.lock().is_ok_and(|t| t.is_some());
    if let Ok(mut all) = REFUSED.lock() {
        if wanted && all.len() < 50 && !all.contains(&name) {
            all.push(name);
        }
    }
}

/// Runs at every check-in. The whole list goes to the server when it has changed; the server finds what came and went, so that
/// it also notices what happened while the computer was off.
pub fn reconcile_log(wanted: bool, client: &Client, base: &str, token: &str) {
    if let Ok(mut to) = TO.lock() {
        *to = wanted.then(|| (base.to_string(), token.to_string()));
    }
    let Ok(mut running) = RUNNING.lock() else { return };
    if !wanted || *running {
        return;
    }
    *running = true;
    let client = client.clone();
    std::thread::spawn(move || {
        let mut told: Option<Vec<UsbDevice>> = None;
        loop {
            let Some((base, token)) = TO.lock().ok().and_then(|t| t.clone()) else { break };
            let refused = REFUSED.lock().map(|r| r.clone()).unwrap_or_default();
            // None: this computer could not be asked. That is not "nothing is plugged in".
            let now = devices().or_else(|| told.clone());
            if let Some(now) = now.filter(|n| told.as_ref() != Some(n) || !refused.is_empty()) {
                let sent = client
                    .post(format!("{base}/api/v56/rmm-agent/usb-devices"))
                    .bearer_auth(&token)
                    .json(&serde_json::json!({ "devices": now, "refused": refused }))
                    .send();
                if sent.is_ok_and(|r| r.status().is_success()) {
                    told = Some(now);
                    if let Ok(mut all) = REFUSED.lock() {
                        all.retain(|n| !refused.contains(n));
                    }
                }
            }
            std::thread::sleep(EVERY);
        }
        if let Ok(mut running) = RUNNING.lock() {
            *running = false;
        }
    });
}
