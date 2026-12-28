//! Built-in inventory and update scans bundled in `agent-rust/scripts/`.

use super::scripts::execute_signed_script;
use std::sync::atomic::{AtomicBool, Ordering};

// Built-in scans: the inventory and update scans ship inside the agent (agent-rust/scripts/, written by
// packaging/gen_agent_scripts.py) and run when the server asks for a report, also in read-only mode.
// The server only names the scan; it never sends the code. Results go to /script-callback with our token.
#[cfg(windows)]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "powershell", include_str!("../../scripts/windows-inventory.ps1"), 180),
    ("updates", "powershell", include_str!("../../scripts/windows-updates.ps1"), 240),
];
#[cfg(target_os = "macos")]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "bash", include_str!("../../scripts/macos-inventory.sh"), 180),
    ("updates", "bash", include_str!("../../scripts/macos-updates.sh"), 300),
];
#[cfg(not(any(windows, target_os = "macos")))]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "bash", include_str!("../../scripts/linux-inventory.sh"), 180),
    ("updates", "bash", include_str!("../../scripts/linux-updates.sh"), 180),
];

static SCAN_RUNNING: [AtomicBool; 2] = [AtomicBool::new(false), AtomicBool::new(false)];

/// Start the built-in scans the server asked for, each at most once at a time.
pub fn run_builtin_scans(names: &[String]) {
    for (i, (what, shell, script, timeout)) in BUILTIN_SCANS.iter().enumerate() {
        if !names.iter().any(|n| n == what) || SCAN_RUNNING[i].swap(true, Ordering::SeqCst) {
            continue;
        }
        std::thread::spawn(move || {
            #[cfg(windows)]
            if *what == "inventory" {
                use super::config::{build_http_client, AgentConfig};
                use std::time::Duration;
                let apps = crate::windows::registry::collect_installed_software_native();
                if !apps.is_empty() {
                    if let Ok(raw) = std::fs::read_to_string(r"C:\ProgramData\LAN-NOC-Agent\config.json") {
                        if let Ok(cfg) = serde_json::from_str::<AgentConfig>(raw.trim_start_matches('\u{feff}')) {
                            let base = cfg.server.trim_end_matches('/');
                            let client = build_http_client();
                            let payload = serde_json::json!({
                                "kind": "inventory",
                                "apps": apps,
                                "native": true,
                            });
                            if client
                                .post(format!("{base}/api/v56/rmm-agent/script-callback"))
                                .bearer_auth(&cfg.agent_token)
                                .timeout(Duration::from_secs(20))
                                .json(&payload)
                                .send()
                                .map(|r| r.status().is_success())
                                .unwrap_or(false)
                            {
                                SCAN_RUNNING[i].store(false, Ordering::SeqCst);
                                return;
                            }
                        }
                    }
                }
            }
            let (code, stdout, stderr, _ms) = execute_signed_script(shell, script, *timeout, None);
            if code != 0 {
                let msg = if stderr.trim().is_empty() { stdout } else { stderr };
                let tail: String = msg.trim().chars().rev().take(300).collect::<Vec<_>>().into_iter().rev().collect();
                eprintln!("[lannoc-agent] Built-in {what} scan exited with {code}: {tail}");
            }
            SCAN_RUNNING[i].store(false, Ordering::SeqCst);
        });
    }
}
