//! The users signed in to this Windows computer: who they are, which language they use, and showing the desktop of another one.
#![cfg(windows)]

use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};

use super::ffi::{running_as_system, system32_exe, to_wide, CloseHandle, GetCurrentProcessId, ProcessIdToSessionId, RegGetValueW};
use crate::rd_texts;

const HKCU: isize = 0x8000_0001u32 as i32 as isize;
const ANSWER_SEC: u32 = 60;

/// Each user is asked before their desktop is shown: the session asked for consent when it started.
pub(super) static ASK_EACH: AtomicBool = AtomicBool::new(false);
/// This helper follows one in another Windows session, whose user is not here any more.
pub(super) static FOLLOWS: AtomicBool = AtomicBool::new(false);
/// The Windows session to show next, which was picked (and whose user agreed). 0: none.
static PICKED: AtomicU32 = AtomicU32::new(0);
static SWITCHING: AtomicBool = AtomicBool::new(false);

#[repr(C)]
struct WtsInfo {
    session_id: u32,
    station: *const u16,
    state: u32,
}

#[link(name = "wtsapi32")]
extern "system" {
    fn WTSEnumerateSessionsW(server: isize, reserved: u32, version: u32, list: *mut *mut WtsInfo, count: *mut u32) -> i32;
    fn WTSQuerySessionInformationW(server: isize, session: u32, class: u32, buf: *mut *mut u16, bytes: *mut u32) -> i32;
    fn WTSFreeMemory(ptr: *mut std::ffi::c_void);
    fn WTSQueryUserToken(session: u32, token: *mut isize) -> i32;
    fn WTSSendMessageW(
        server: isize,
        session: u32,
        title: *const u16,
        title_bytes: u32,
        text: *const u16,
        text_bytes: u32,
        style: u32,
        timeout_sec: u32,
        answer: *mut u32,
        wait: i32,
    ) -> i32;
}

#[link(name = "advapi32")]
extern "system" {
    fn ImpersonateLoggedOnUser(token: isize) -> i32;
    fn RevertToSelf() -> i32;
    fn RegOpenCurrentUser(access: u32, key: *mut isize) -> i32;
    fn RegCloseKey(key: isize) -> i32;
}

#[link(name = "kernel32")]
extern "system" {
    fn GetSystemDefaultUILanguage() -> u16;
    fn LCIDToLocaleName(lcid: u32, name: *mut u16, len: i32, flags: u32) -> i32;
}

pub(super) struct WinSession {
    pub id: u32,
    pub user: String,
    pub station: String,
    pub active: bool,
}

/// Reads a NUL-terminated string.
///
/// # Safety
/// `p` must be null or point to NUL-terminated UTF-16.
unsafe fn from_ptr(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    let mut n = 0;
    while *p.add(n) != 0 {
        n += 1;
    }
    String::from_utf16_lossy(std::slice::from_raw_parts(p, n))
}

/// The Windows sessions somebody is signed in to.
pub(super) fn sessions() -> Vec<WinSession> {
    let mut out = Vec::new();
    // SAFETY: `list` is allocated by Windows with `count` valid entries and freed with `WTSFreeMemory`, as is each name.
    unsafe {
        let mut list: *mut WtsInfo = std::ptr::null_mut();
        let mut count = 0u32;
        if WTSEnumerateSessionsW(0, 0, 1, &mut list, &mut count) == 0 || list.is_null() {
            return out;
        }
        for s in std::slice::from_raw_parts(list, count as usize) {
            let mut name: *mut u16 = std::ptr::null_mut();
            let mut bytes = 0u32;
            // WTSUserName = 5
            if s.session_id == 0 || WTSQuerySessionInformationW(0, s.session_id, 5, &mut name, &mut bytes) == 0 || name.is_null() {
                continue;
            }
            let user = from_ptr(name);
            WTSFreeMemory(name.cast());
            if !user.is_empty() {
                out.push(WinSession { id: s.session_id, user, station: from_ptr(s.station), active: s.state == 0 });
            }
        }
        WTSFreeMemory(list.cast());
    }
    out
}

pub(super) fn own_session() -> u32 {
    let mut own = 0u32;
    // SAFETY: `own` is a valid out-pointer.
    unsafe { ProcessIdToSessionId(GetCurrentProcessId(), &mut own) };
    own
}

/// For the server. Only SYSTEM can show the desktop of another user, so nobody else offers it.
pub(super) fn report() -> Option<serde_json::Value> {
    running_as_system().then(|| {
        sessions()
            .iter()
            .map(|s| serde_json::json!({ "id": s.id, "user": s.user, "station": s.station, "active": s.active, "state": if s.active { "active" } else { "disconnected" } }))
            .collect()
    })
}

/// The first language in a value of the registry that holds one or more.
///
/// # Safety
/// `root` must be an open registry key.
unsafe fn language_in(root: isize, key: &str, name: &str) -> Option<String> {
    let (key, name) = (to_wide(key), to_wide(name));
    let mut buf = [0u16; 256];
    let mut size = (buf.len() * 2) as u32;
    // RRF_RT_REG_SZ | RRF_RT_REG_MULTI_SZ
    if RegGetValueW(root, key.as_ptr(), name.as_ptr(), 0x02 | 0x20, std::ptr::null_mut(), buf.as_mut_ptr().cast(), &mut size) != 0 {
        return None;
    }
    let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    (end > 0).then(|| String::from_utf16_lossy(&buf[..end]))
}

/// The language in which this user sees Windows, such as "fi-FI".
pub(super) fn language_of(session: u32) -> String {
    // SAFETY: Handles and keys are closed after use, and buffers are given with their size.
    unsafe {
        let (mut root, mut opened) = (HKCU, 0isize);
        if running_as_system() {
            root = 0;
            let mut token = 0isize;
            if WTSQueryUserToken(session, &mut token) != 0 {
                if ImpersonateLoggedOnUser(token) != 0 {
                    // KEY_READ
                    if RegOpenCurrentUser(0x0002_0019, &mut opened) == 0 {
                        root = opened;
                    }
                    RevertToSelf();
                }
                CloseHandle(token);
            }
        }
        let mut found = None;
        if root != 0 {
            found = language_in(root, "Control Panel\\Desktop", "PreferredUILanguages")
                .or_else(|| language_in(root, "Control Panel\\Desktop\\MuiCached", "MachinePreferredUILanguages"));
        }
        if opened != 0 {
            RegCloseKey(opened);
        }
        found.unwrap_or_else(|| {
            let mut buf = [0u16; 86];
            let n = LCIDToLocaleName(GetSystemDefaultUILanguage() as u32, buf.as_mut_ptr(), buf.len() as i32, 0);
            String::from_utf16_lossy(&buf[..(n.max(1) - 1) as usize])
        })
    }
}

/// Asks a user in their own Windows session. True only when they press Yes.
fn agrees(session: u32, title: &str, text: &str) -> bool {
    let (title, text) = (to_wide(title), to_wide(text));
    let mut answer = 0u32;
    // MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND
    // SAFETY: Both texts are valid for the given number of bytes, and the call waits, so `answer` outlives it.
    let sent = unsafe {
        WTSSendMessageW(
            0,
            session,
            title.as_ptr(),
            ((title.len() - 1) * 2) as u32,
            text.as_ptr(),
            ((text.len() - 1) * 2) as u32,
            0x04 | 0x20 | 0x40000 | 0x10000,
            ANSWER_SEC,
            &mut answer,
            1,
        )
    };
    sent != 0 && answer == 6 // IDYES
}

fn user_of(session: u32) -> Option<WinSession> {
    sessions().into_iter().find(|s| s.id == session)
}

/// Shows the desktop of another user: asks them first when the session needs consent. The main loop then hands over
/// to a helper in their Windows session.
pub(super) fn switch_to(client: &reqwest::blocking::Client, sync_url: &str, auth: &str, session_id: &str, wanted: u32) {
    if wanted == own_session() || SWITCHING.swap(true, Ordering::SeqCst) {
        return;
    }
    let tell = |answer: &str| {
        let _ = client
            .post(sync_url)
            .header("Authorization", auth)
            .json(&serde_json::json!({ "session_id": session_id, "no_inputs": true, "session_answer": answer }))
            .send();
    };
    let answer = match user_of(wanted) {
        None => "failed",
        Some(_) if !running_as_system() => "failed",
        Some(who) => {
            let mut ok = true;
            if ASK_EACH.load(Ordering::SeqCst) {
                tell("asked");
                // Without the texts nobody could tell what they agree to.
                ok = rd_texts::fetch(client, sync_url, auth, session_id, &language_of(wanted), true).is_some_and(|ui| {
                    let text = |k: &str| ui.get(k).and_then(|v| v.as_str()).unwrap_or_default().to_string();
                    !text("consent_body").is_empty() && agrees(wanted, &text("consent_title"), &text("consent_body"))
                });
            }
            if !ok {
                "no"
            } else {
                match user_of(wanted) {
                    // The same person is still there. A disconnected session has no picture until it gets the console.
                    Some(now) if now.user == who.user && (now.active || to_console(wanted)) => {
                        PICKED.store(wanted, Ordering::SeqCst);
                        "yes"
                    }
                    _ => "failed",
                }
            }
        }
    };
    tell(answer);
    SWITCHING.store(false, Ordering::SeqCst);
}

fn to_console(session: u32) -> bool {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    std::process::Command::new(system32_exe("tscon.exe"))
        .args([session.to_string().as_str(), "/dest:console"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .is_ok_and(|o| o.status.success())
}

/// The Windows session that was picked, once.
pub(super) fn take_picked() -> Option<u32> {
    match PICKED.swap(0, Ordering::SeqCst) {
        0 => None,
        id => Some(id),
    }
}
