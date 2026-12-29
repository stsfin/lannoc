//! macOS native consent dialog and Live Support Chat reply dialog via `osascript`.
#![cfg(target_os = "macos")]

use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

use super::escape_applescript_str;

/// The first language in the System Settings of the signed-in user, such as "fi-FI".
pub(super) fn user_language() -> String {
    let out = Command::new("/usr/bin/defaults").args(["read", "-g", "AppleLanguages"]).stdin(Stdio::null()).output();
    let text = out.map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    first_language(&text)
}

fn first_language(text: &str) -> String {
    text.split(|c: char| !c.is_ascii_alphanumeric() && c != '-').find(|w| !w.is_empty()).unwrap_or_default().to_string()
}

/// Asks the signed-in user with a standard macOS dialog. Returns whether they allow it, or None when nobody answered.
/// No button is the default one: whoever is typing when the question appears must not answer it with Enter.
pub(super) fn ask_consent(operator: &str, reason: &str) -> Option<bool> {
    let clean = |s: &str| s.replace(['"', '\\'], "").replace('\n', "\\n").chars().take(600).collect::<String>();
    let default_body = format!(
        "Z9 Control Center Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
        clean(operator),
        clean(reason)
    );
    let body = clean(&crate::rd_texts::get("consent_body", &default_body));
    let title = clean(&crate::rd_texts::get("consent_title", "Z9 Control Center Remote Access Confirmation"));
    let allow_b = clean(&crate::rd_texts::get("allow_btn", "Allow"));
    let deny_b = clean(&crate::rd_texts::get("deny_btn", "Deny"));
    let script = format!(
        "display dialog \"{body}\" \
         with title \"{title}\" buttons {{\"{deny_b}\", \"{allow_b}\"}} \
         cancel button \"{deny_b}\" with icon caution giving up after 120"
    );
    match Command::new("/usr/bin/osascript").args(["-e", &script]).stdin(Stdio::null()).output() {
        Ok(o) => {
            let out_s = String::from_utf8_lossy(&o.stdout).trim().to_string();
            let err_s = String::from_utf8_lossy(&o.stderr).trim().to_string();
            eprintln!("[lannoc-rd] ask_consent: ok={} stdout={:?} stderr={:?}", o.status.success(), out_s, err_s);
            if out_s.contains("gave up:true") {
                return None;
            }
            Some(o.status.success() && out_s.contains(&format!("button returned:{allow_b}")))
        }
        Err(e) => {
            eprintln!("[lannoc-rd] ask_consent: osascript spawn failed: {e}");
            Some(false)
        }
    }
}

/// Show a macOS reply dialog for an incoming IT Support chat message and POST any reply back via the pinned TLS client.
/// A reply that could not be sent is shown again.
pub(super) fn spawn_mac_chat_reply(chat_url: String, auth_hdr: String, sid: String, msg: String) {
    thread::spawn(move || {
        let ui_get = |k: &str, fb: &str| crate::rd_texts::get(k, fb).replace(['\\', '"'], "");
        let chat_t = ui_get("chat_title", "Z9 Control Center Live Support Chat");
        let close_b = ui_get("chat_close", "Close");
        let send_b = ui_get("chat_send", "Send Reply");
        let author = std::env::var("USER").ok().filter(|u| !u.is_empty()).unwrap_or_else(|| "Mac".to_string());
        let esc = escape_applescript_str(&msg);
        let mut reply = String::new();
        for _ in 0..5 {
            let script = format!(
                "text returned of (display dialog \"{esc}\" default answer \"{}\" with title \"{chat_t}\" buttons {{\"{close_b}\", \"{send_b}\"}} default button \"{send_b}\" cancel button \"{close_b}\")",
                escape_applescript_str(&reply)
            );
            let Ok(out) = Command::new("/usr/bin/osascript").args(["-e", &script]).output() else { return };
            reply = String::from_utf8_lossy(&out.stdout).trim().to_string();
            if !out.status.success() || reply.is_empty() {
                return;
            }
            let Ok(client) = crate::tls_pin::server_client_builder().timeout(Duration::from_secs(10)).build() else { return };
            let sent = client
                .post(&chat_url)
                .header("Authorization", &auth_hdr)
                .json(&serde_json::json!({ "session_id": sid, "author": author, "text": reply }))
                .send();
            if sent.is_ok_and(|r| r.status().is_success()) {
                return;
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::first_language;

    #[test]
    fn first_language_of_the_settings() {
        assert_eq!(first_language("(\n    \"fi-FI\",\n    \"en-US\"\n)\n"), "fi-FI");
        assert_eq!(first_language("(\n    en\n)\n"), "en");
        assert_eq!(first_language(""), "");
    }
}
