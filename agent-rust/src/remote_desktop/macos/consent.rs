//! macOS native consent dialog and Live Support Chat reply dialog via `osascript`.
#![cfg(target_os = "macos")]

use base64::Engine as _;
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

use super::escape_applescript_str;

fn read_ui_strings() -> Option<serde_json::Value> {
    std::env::var("Z9_RD_UI_B64")
        .ok()
        .and_then(|b| base64::engine::general_purpose::STANDARD.decode(b.trim()).ok())
        .and_then(|bytes| serde_json::from_slice(&bytes).ok())
}

/// Asks the signed-in user with a standard macOS dialog. Returns true when they allow it.
pub(super) fn ask_consent(operator: &str, reason: &str) -> bool {
    let ui_val = read_ui_strings();
    let ui_get = |k: &str, fb: &str| -> String {
        ui_val
            .as_ref()
            .and_then(|v| v.get(k))
            .and_then(|s| s.as_str())
            .filter(|s| !s.is_empty())
            .unwrap_or(fb)
            .to_string()
    };
    let clean = |s: &str| s.replace(['"', '\\'], "").replace('\n', "\\n").chars().take(600).collect::<String>();
    let default_body = format!(
        "Z9 Control Center Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
        clean(operator),
        clean(reason)
    );
    let body = clean(&ui_get("consent_body", &default_body));
    let title = clean(&ui_get("consent_title", "Z9 Control Center Remote Access Confirmation"));
    let allow_b = clean(&ui_get("allow_btn", "Allow"));
    let deny_b = clean(&ui_get("deny_btn", "Deny"));
    let script = format!(
        "display dialog \"{body}\" \
         with title \"{title}\" buttons {{\"{deny_b}\", \"{allow_b}\"}} default button \"{allow_b}\" \
         cancel button \"{deny_b}\" with icon caution giving up after 120"
    );
    match Command::new("/usr/bin/osascript").args(["-e", &script]).stdin(Stdio::null()).output() {
        Ok(o) => {
            let out_s = String::from_utf8_lossy(&o.stdout).trim().to_string();
            let err_s = String::from_utf8_lossy(&o.stderr).trim().to_string();
            eprintln!("[lannoc-rd] ask_consent: ok={} stdout={:?} stderr={:?}", o.status.success(), out_s, err_s);
            o.status.success() && out_s.contains(&format!("button returned:{allow_b}"))
        }
        Err(e) => {
            eprintln!("[lannoc-rd] ask_consent: osascript spawn failed: {e}");
            false
        }
    }
}

/// Show a macOS reply dialog for an incoming IT Support chat message and POST any reply back via the pinned TLS client.
pub(super) fn spawn_mac_chat_reply(chat_url: String, auth_hdr: String, sid: String, msg: String) {
    thread::spawn(move || {
        let ui_val = read_ui_strings();
        let ui_get = |k: &str, fb: &str| -> String {
            ui_val
                .as_ref()
                .and_then(|v| v.get(k))
                .and_then(|s| s.as_str())
                .filter(|s| !s.is_empty())
                .unwrap_or(fb)
                .replace(['\\', '"'], "")
        };
        let chat_t = ui_get("chat_title", "Z9 Control Center Live Support Chat");
        let close_b = ui_get("chat_close", "Close");
        let send_b = ui_get("chat_send", "Send Reply");
        let esc = escape_applescript_str(&msg);
        let script = format!(
            "text returned of (display dialog \"IT Support: {esc}\" default answer \"\" with title \"{chat_t}\" buttons {{\"{close_b}\", \"{send_b}\"}} default button \"{send_b}\")"
        );
        if let Ok(out) = Command::new("/usr/bin/osascript").args(["-e", &script]).output() {
            if out.status.success() {
                let reply = String::from_utf8_lossy(&out.stdout).trim().to_string();
                if !reply.is_empty() {
                    if let Ok(chat_client) = crate::tls_pin::server_client_builder()
                        .timeout(Duration::from_secs(10))
                        .build()
                    {
                        let _ = chat_client
                            .post(&chat_url)
                            .header("Authorization", &auth_hdr)
                            .json(&serde_json::json!({ "session_id": sid, "author": "Mac User", "text": reply }))
                            .send();
                    }
                }
            }
        }
    });
}
