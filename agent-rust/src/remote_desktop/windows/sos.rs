//! Support with a PIN, for a Windows computer without an agent (z9_sos.py on the server).
//!
//! The server hands out this same program with a note behind its last byte: its own address and a one-time key. Opened
//! without arguments, such a copy waits until a technician has typed the PIN that the user reads from the web page, asks
//! the user, runs one Remote Desktop session with the rights of that user, and deletes itself. It installs nothing.
//!
//! The end of the file: note (JSON) | its length (8 bytes, little endian) | MAGIC.

use std::io::{Read, Seek, SeekFrom};
use std::os::windows::process::CommandExt;
use std::time::Duration;

use base64::Engine as _;
use serde::Deserialize;

use super::ffi::{system32_exe, to_wide, FreeConsole, GetConsoleWindow, MessageBoxW, ShowWindow};

const MAGIC: &[u8; 8] = b"Z9SOS\x01\x00\x00";
const MAX_NOTE: u64 = 16 * 1024;
const MAX_FAILS: u32 = 20;

#[derive(Deserialize, Debug, PartialEq)]
pub struct Note {
    server: String,
    key: String,
    #[serde(default)]
    pin_sha256: String,
    #[serde(default)]
    title: String,
    #[serde(default)]
    lost: String,
}

#[derive(Deserialize)]
struct Answer {
    state: String,
    #[serde(default)]
    session_id: String,
    #[serde(default)]
    token: String,
    #[serde(default)]
    operator: String,
    #[serde(default)]
    reason: String,
    #[serde(default)]
    ui: serde_json::Value,
}

fn read_note(f: &mut (impl Read + Seek)) -> Option<Note> {
    let size = f.seek(SeekFrom::End(0)).ok()?;
    let mut end = [0u8; 16];
    f.seek(SeekFrom::Start(size.checked_sub(16)?)).ok()?;
    f.read_exact(&mut end).ok()?;
    if &end[8..] != MAGIC {
        return None;
    }
    let len = u64::from_le_bytes(end[..8].try_into().ok()?);
    if len > MAX_NOTE {
        return None;
    }
    f.seek(SeekFrom::Start(size.checked_sub(16 + len)?)).ok()?;
    let mut raw = vec![0u8; len as usize];
    f.read_exact(&mut raw).ok()?;
    serde_json::from_slice(&raw).ok()
}

/// The note of this program, when it is such a copy.
pub fn own_note() -> Option<Note> {
    read_note(&mut std::fs::File::open(std::env::current_exe().ok()?).ok()?)
}

pub fn run(note: &Note) {
    // SAFETY: Hides and leaves the console window that Windows opened for this program.
    unsafe {
        let con = GetConsoleWindow();
        if con != 0 {
            ShowWindow(con, 0); // SW_HIDE
            FreeConsole();
        }
    }
    crate::tls_pin::set_pin(&note.pin_sha256);
    if !wait_and_run(note) {
        let (text, title) = (to_wide(&note.lost), to_wide(&note.title));
        // SAFETY: Both are NUL-terminated UTF-16 buffers that outlive the call. MB_ICONWARNING | MB_TOPMOST
        unsafe { MessageBoxW(0, text.as_ptr(), title.as_ptr(), 0x30 | 0x40000) };
    }
    delete_this_program();
}

/// False when the server cannot be reached.
fn wait_and_run(note: &Note) -> bool {
    let Ok(client) = crate::tls_pin::server_client_builder().timeout(Duration::from_secs(40)).build() else {
        return false;
    };
    let url = format!("{}/api/sos/wait", note.server.trim_end_matches('/'));
    let host = std::env::var("COMPUTERNAME").unwrap_or_default();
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
                super::run_rd_helper(&note.server, &a.token, &a.session_id, &a.operator, &a.reason, true, None);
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

/// Windows does not delete a program that is running, so a command does it a moment later.
fn delete_this_program() {
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    if let Ok(me) = std::env::current_exe() {
        let _ = std::process::Command::new(system32_exe("cmd.exe"))
            .raw_arg(format!("/d /s /c \"ping -n 4 127.0.0.1 >nul & del /f /q \"{}\"\"", me.display()))
            .creation_flags(CREATE_NO_WINDOW)
            .spawn();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    fn program(note: &[u8]) -> Vec<u8> {
        [b"MZ a program", note, &(note.len() as u64).to_le_bytes(), MAGIC].concat()
    }

    #[test]
    fn the_note_behind_the_program_is_read() {
        let raw = program(br#"{"server":"https://z9.example.com","key":"synthetic","lost":"x"}"#);
        let note = read_note(&mut Cursor::new(raw)).expect("a note");
        assert_eq!((note.server.as_str(), note.key.as_str(), note.pin_sha256.as_str()), ("https://z9.example.com", "synthetic", ""));
    }

    #[test]
    fn the_installed_agent_has_none() {
        let mut too_long = program(b"{}");
        let at = too_long.len() - 16;
        too_long[at..at + 8].copy_from_slice(&u64::MAX.to_le_bytes());
        for raw in [b"MZ".to_vec(), vec![0; 64], program(b"no json"), too_long] {
            assert_eq!(read_note(&mut Cursor::new(raw)), None);
        }
        assert_eq!(own_note(), None);
    }
}
