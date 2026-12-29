//! What the user of the endpoint reads during Remote Desktop, in the language of their computer.

use base64::Engine as _;
use std::time::Duration;

const ENV: &str = "Z9_RD_UI_B64"; // set by the start script, in the language of the technician's page; the chat window reads it too

/// Asks the server for the texts in one language. None with a server that does not have them.
pub fn fetch(client: &reqwest::blocking::Client, sync_url: &str, auth: &str, session_id: &str, lang: &str, other_user: bool) -> Option<serde_json::Value> {
    let mut answer: serde_json::Value = client
        .get(sync_url.replace("/rd/agent-sync", "/rd/agent-ui"))
        .query(&[("session_id", session_id), ("lang", lang), ("other", if other_user { "1" } else { "" })])
        .header("Authorization", auth)
        .timeout(Duration::from_secs(6))
        .send()
        .ok()?
        .error_for_status()
        .ok()?
        .json()
        .ok()?;
    let ui = answer.get_mut("ui")?.take();
    ui.is_object().then_some(ui)
}

/// Takes the texts in the language of this user. Call it before other threads start.
pub fn use_language(client: &reqwest::blocking::Client, sync_url: &str, auth: &str, session_id: &str, lang: &str) {
    if let Some(ui) = fetch(client, sync_url, auth, session_id, lang, false) {
        std::env::set_var(ENV, base64::engine::general_purpose::STANDARD.encode(ui.to_string()));
    }
}

pub fn get(key: &str, fallback: &str) -> String {
    std::env::var(ENV)
        .ok()
        .and_then(|b| base64::engine::general_purpose::STANDARD.decode(b.trim()).ok())
        .and_then(|bytes| serde_json::from_slice::<serde_json::Value>(&bytes).ok())
        .and_then(|v| v.get(key).and_then(|s| s.as_str()).filter(|s| !s.is_empty()).map(str::to_string))
        .unwrap_or_else(|| fallback.to_string())
}
