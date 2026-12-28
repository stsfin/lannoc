//! Long-poll `/api/v56/rmm-agent/wake` listener so queued commands and live sessions start within seconds.

use reqwest::blocking::Client;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

/// Set by the wake listener when the server has work queued: the agent loop then checks in at once.
pub static WAKE_NOW: AtomicBool = AtomicBool::new(false);
/// The server the agent loop currently talks to (empty while the loop is not running).
pub static WAKE_BASE: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());

/// Keep one long-poll request open on the server's /wake endpoint, so queued commands, remote desktop and
/// terminal sessions start within a second or two instead of at the next check-in.
pub fn start_wake_listener(client: Client, token: String) {
    std::thread::spawn(move || loop {
        let base = WAKE_BASE.lock().map(|b| b.clone()).unwrap_or_default();
        if base.is_empty() {
            std::thread::sleep(Duration::from_secs(2));
            continue;
        }
        let started = Instant::now();
        let resp = client
            .post(format!("{base}/api/v56/rmm-agent/wake"))
            .bearer_auth(&token)
            .timeout(Duration::from_secs(40))
            .json(&serde_json::json!({}))
            .send();
        match resp {
            Ok(r) if r.status().is_success() => {
                let wake = r
                    .json::<serde_json::Value>()
                    .ok()
                    .and_then(|v| v.get("wake").and_then(|w| w.as_bool()))
                    .unwrap_or(false);
                if wake {
                    WAKE_NOW.store(true, Ordering::SeqCst);
                    std::thread::sleep(Duration::from_secs(2));
                } else if started.elapsed() < Duration::from_secs(2) {
                    std::thread::sleep(Duration::from_secs(5));
                }
            }
            // A server without the wake channel (older than 5.10.8): try again much later.
            Ok(r) if r.status().as_u16() == 404 => std::thread::sleep(Duration::from_secs(600)),
            _ => std::thread::sleep(Duration::from_secs(15)),
        }
    });
}
