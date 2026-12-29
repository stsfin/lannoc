//! Support with a PIN, for a computer without an agent (z9_sos.py on the server): what Windows and macOS share.
//!
//! The server hands out this same program with a note: its own address and a one-time key. Opened without arguments, such
//! a copy waits until a technician has typed the PIN that the user reads from the web page, asks the user, and runs one
//! Remote Desktop session with the rights of that user. It installs nothing.

use std::time::Duration;

use base64::Engine as _;
use serde::Deserialize;

const MAX_FAILS: u32 = 20;

#[derive(Deserialize, Debug, PartialEq)]
pub struct Note {
    pub(super) server: String,
    pub(super) key: String,
    #[serde(default)]
    pub(super) pin_sha256: String,
    #[serde(default)]
    pub(super) title: String,
    #[serde(default)]
    pub(super) lost: String,
}

#[derive(Deserialize)]
pub(super) struct Answer {
    state: String,
    #[serde(default)]
    pub(super) session_id: String,
    #[serde(default)]
    pub(super) token: String,
    #[serde(default)]
    pub(super) operator: String,
    #[serde(default)]
    pub(super) reason: String,
    #[serde(default)]
    ui: serde_json::Value,
    /// The user has already allowed this session: a Mac closed the program and opened it again.
    #[serde(default)]
    pub(super) agreed: bool,
}

/// Waits for the technician and calls `session`. False when the server cannot be reached.
pub(super) fn wait_and_run(note: &Note, host: &str, session: impl Fn(&Answer)) -> bool {
    let Ok(client) = crate::tls_pin::server_client_builder().timeout(Duration::from_secs(40)).build() else {
        return false;
    };
    let url = format!("{}/api/sos/wait", note.server.trim_end_matches('/'));
    let mut fails = 0;
    while fails < MAX_FAILS {
        let answer = client
            .post(&url)
            .json(&serde_json::json!({ "key": note.key, "host": host }))
            .send()
            .and_then(|r| r.error_for_status())
            .and_then(|r| r.json::<Answer>());
        match answer {
            Ok(a) if a.state == "start" => {
                // The texts of the question and the chat, in the language of the user.
                std::env::set_var("Z9_RD_UI_B64", base64::engine::general_purpose::STANDARD.encode(a.ui.to_string()));
                session(&a);
                return true;
            }
            Ok(a) if a.state == "over" => return true,
            Ok(_) => {
                fails = 0;
                std::thread::sleep(Duration::from_secs(1));
            }
            Err(_) => {
                fails += 1;
                std::thread::sleep(Duration::from_secs(3));
            }
        }
    }
    false
}
