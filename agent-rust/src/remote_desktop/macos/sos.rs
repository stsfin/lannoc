//! Support with a PIN on a Mac: the app *Z9 Support* (macos-support-app.sh makes it, z9_sos.py adds the note).
//!
//! The note is a file that macOS leaves out of the seal of a signed app, so the signature stays valid. The app cannot
//! delete itself: macOS runs a downloaded app from a hidden copy. The web page asks the user to move it to the Trash.
#![cfg(target_os = "macos")]

use std::path::Path;
use std::process::{Command, Stdio};

use super::escape_applescript_str;
use crate::remote_desktop::sos::{wait_and_run, Note};

const NOTE: &str = "Resources/en.lproj/locversion.plist"; // MAC_NOTE in z9_sos.py
const PARENT: &str = "Z9_SOS_PARENT";

/// `exe` is `Z9 Support.app/Contents/MacOS/z9-support`.
fn read_note(exe: &Path) -> Option<Note> {
    serde_json::from_slice(&std::fs::read(exe.parent()?.parent()?.join(NOTE)).ok()?).ok()
}

pub fn own_note() -> Option<Note> {
    read_note(&std::env::current_exe().ok()?)
}

pub fn run(note: &Note) {
    crate::tls_pin::set_pin(&note.pin_sha256);
    let name = Command::new("/usr/sbin/scutil").args(["--get", "ComputerName"]).stdin(Stdio::null()).output();
    let host = name.map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default();
    std::env::set_var(PARENT, std::process::id().to_string());
    let reached = wait_and_run(note, &host, |a| {
        // The permissions belong to the app, so it stays open while the copy with the new permissions runs.
        if let Some(mut copy) = super::run_rd_helper(&note.server, &a.token, &a.session_id, &a.operator, &a.reason, !a.agreed) {
            let _ = copy.wait();
        }
    });
    if !reached {
        let script = format!(
            "display dialog \"{}\" with title \"{}\" buttons {{\"OK\"}} default button 1 with icon caution",
            escape_applescript_str(&note.lost),
            escape_applescript_str(&note.title)
        );
        let _ = Command::new("/usr/bin/osascript").args(["-e", &script]).stdin(Stdio::null()).output();
    }
}

/// In the copy: ends with the app. macOS may close and reopen the app, which then goes on with the session itself.
pub(super) fn end_with_the_app() {
    let Some(app) = std::env::var(PARENT).ok().and_then(|p| p.parse::<u32>().ok()).filter(|p| *p != std::process::id()) else {
        return;
    };
    std::thread::spawn(move || {
        while std::os::unix::process::parent_id() == app {
            std::thread::sleep(std::time::Duration::from_secs(1));
        }
        std::process::exit(0);
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_note_in_the_app_is_read() {
        let app = std::env::temp_dir().join(format!("z9-sos-{}.app", std::process::id()));
        let exe = app.join("Contents/MacOS/z9-support");
        assert_eq!(read_note(&exe), None);
        let file = app.join("Contents").join(NOTE);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(&file, br#"{"server":"https://z9.example.com","key":"synthetic"}"#).unwrap();
        let note = read_note(&exe).expect("a note");
        assert_eq!((note.server.as_str(), note.key.as_str()), ("https://z9.example.com", "synthetic"));
        std::fs::remove_dir_all(&app).unwrap();
        assert_eq!(own_note(), None, "the installed agent has none");
    }
}
