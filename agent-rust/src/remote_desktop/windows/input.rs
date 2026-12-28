//! Windows input injection (mouse, keyboard, clipboard, privacy curtain, Ctrl+Alt+Del, session switch).
#![cfg(windows)]

use serde::Deserialize;
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU8, Ordering};
use std::thread;
use std::time::Duration;

use super::capture::{RD_MONITOR, RD_MON_ORIGIN, RD_QUALITY};
use super::ffi::{
    allow_software_sas, keybd_event, mouse_event, system32_exe, to_wide, BlockInput,
    CloseClipboard, CloseHandle, EmptyClipboard, FreeLibrary, GetClipboardData,
    GetClipboardSequenceNumber, GetProcAddress, GlobalAlloc, GlobalFree, GlobalLock, GlobalSize,
    GlobalUnlock, Input, InputUnion, IsClipboardFormatAvailable, KeybdInput, LoadLibraryA,
    OpenClipboard, OpenEventW, PostMessageW, SendInput, SetClipboardData, SetCursorPos, SetEvent,
    VkKeyScanW, CF_UNICODETEXT,
};

pub(super) static RD_CODEC: AtomicU8 = AtomicU8::new(0); // 0=tiles/jpeg, 1=h264, 2=vp9, 3=vp8
pub(super) static RD_TARGET_FPS: AtomicU8 = AtomicU8::new(30);
pub(super) static RD_PRIVACY: AtomicBool = AtomicBool::new(false);

#[derive(Debug, Deserialize)]
pub(super) struct RdInput {
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub x: i32,
    #[serde(default)]
    pub y: i32,
    #[serde(default)]
    pub delta: i32,
    #[serde(default)]
    pub btn: u8,
    #[serde(default)]
    pub key: String,
    #[serde(default)]
    pub ctrl: bool,
    #[serde(default)]
    pub alt: bool,
    #[serde(default)]
    pub shift: bool,
    #[serde(default)]
    pub meta: bool,
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub level: String,
    #[serde(default)]
    pub index: usize,
    #[serde(default)]
    pub codec: String,
    #[serde(default)]
    pub fps: u8,
    #[serde(default)]
    pub sdp: String,
    #[serde(default)]
    pub enabled: bool,
    #[serde(default)]
    pub wts_session_id: u32,
}

#[derive(Debug, Deserialize)]
pub(super) struct RdSyncResp {
    #[serde(default)]
    pub stop: bool,
    #[serde(default)]
    pub inputs: Vec<RdInput>,
}

pub(super) fn set_privacy_curtain(enable: bool) {
    RD_PRIVACY.store(enable, Ordering::Relaxed);
    // SAFETY: `BlockInput` and `PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, ...)` take scalar args.
    unsafe {
        let _ = BlockInput(if enable { 1 } else { 0 });
        // HWND_BROADCAST = 0xFFFF, WM_SYSCOMMAND = 0x0112, SC_MONITORPOWER = 0xF170 (2=off, -1=on)
        let _ = PostMessageW(0xFFFF, 0x0112, 0xF170, if enable { 2 } else { -1 });
    }
}

fn send_inputs(list: &[Input]) {
    if !list.is_empty() {
        // SAFETY: `list` is a contiguous slice of `Input` structs whose element size matches `size_of::<Input>()`.
        unsafe {
            SendInput(list.len() as u32, list.as_ptr(), std::mem::size_of::<Input>() as i32);
        }
    }
}

fn key_input(vk: u16, scan: u16, flags: u32) -> Input {
    Input {
        kind: 1,
        u: InputUnion {
            ki: KeybdInput { w_vk: vk, w_scan: scan, dw_flags: flags, time: 0, extra: 0 },
        },
    }
}

/// Type text as Unicode key events: independent of the remote keyboard layout.
pub(super) fn type_text(text: &str) {
    let mut list: Vec<Input> = Vec::new();
    let mut prev_cr = false;
    for unit in text.encode_utf16() {
        match unit {
            0x0A if prev_cr => {}
            0x0D | 0x0A => {
                list.push(key_input(0x0D, 0, 0));
                list.push(key_input(0x0D, 0, 0x02));
            }
            0x09 => {
                list.push(key_input(0x09, 0, 0));
                list.push(key_input(0x09, 0, 0x02));
            }
            u => {
                list.push(key_input(0, u, 0x04)); // KEYEVENTF_UNICODE
                list.push(key_input(0, u, 0x04 | 0x02));
            }
        }
        prev_cr = unit == 0x0D;
        if list.len() >= 200 {
            send_inputs(&list);
            list.clear();
            thread::sleep(Duration::from_millis(5));
        }
    }
    send_inputs(&list);
}

pub(super) fn set_clipboard(text: &str) -> bool {
    let wide: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
    // SAFETY: `hmem` is allocated for `wide.len() * 2` bytes; memory is copied while locked, unlocked before
    // `SetClipboardData`, and freed on every failure path (Windows owns `hmem` only on `SetClipboardData` success).
    unsafe {
        let hmem = GlobalAlloc(0x0002, wide.len() * 2); // GMEM_MOVEABLE
        if hmem == 0 {
            return false;
        }
        let p = GlobalLock(hmem);
        if p.is_null() {
            GlobalFree(hmem);
            return false;
        }
        std::ptr::copy_nonoverlapping(wide.as_ptr(), p, wide.len());
        GlobalUnlock(hmem);
        let mut opened = false;
        for _ in 0..10 {
            if OpenClipboard(0) != 0 {
                opened = true;
                break;
            }
            thread::sleep(Duration::from_millis(20));
        }
        if !opened {
            GlobalFree(hmem);
            return false;
        }
        EmptyClipboard();
        let ok = SetClipboardData(CF_UNICODETEXT, hmem) != 0;
        if !ok {
            GlobalFree(hmem); // the clipboard owns the memory only on success
        }
        CloseClipboard();
        ok
    }
}

pub(super) fn get_clipboard() -> Option<String> {
    // SAFETY: Clipboard handle is locked and scanned for NUL within `GlobalSize(hmem) / 2` (capped at 100,000 u16s),
    // then unlocked and closed before returning.
    unsafe {
        if IsClipboardFormatAvailable(CF_UNICODETEXT) == 0 || OpenClipboard(0) == 0 {
            return None;
        }
        let mut out = None;
        let hmem = GetClipboardData(CF_UNICODETEXT);
        if hmem != 0 {
            let p = GlobalLock(hmem);
            if !p.is_null() {
                let max = (GlobalSize(hmem) / 2).min(100_000);
                let mut len = 0;
                while len < max && *p.add(len) != 0 {
                    len += 1;
                }
                out = Some(String::from_utf16_lossy(std::slice::from_raw_parts(p, len)));
                GlobalUnlock(hmem);
            }
        }
        CloseClipboard();
        out
    }
}

fn press_key(ev: &RdInput) {
    // (virtual key, extended-key flag)
    let vk_opt: Option<(u8, bool)> = match ev.key.as_str() {
        "Enter" => Some((0x0D, false)),
        "Backspace" => Some((0x08, false)),
        "Tab" => Some((0x09, false)),
        "Escape" => Some((0x1B, false)),
        "Delete" => Some((0x2E, true)),
        "Insert" => Some((0x2D, true)),
        "ArrowLeft" => Some((0x25, true)),
        "ArrowUp" => Some((0x26, true)),
        "ArrowRight" => Some((0x27, true)),
        "ArrowDown" => Some((0x28, true)),
        "Home" => Some((0x24, true)),
        "End" => Some((0x23, true)),
        "PageUp" => Some((0x21, true)),
        "PageDown" => Some((0x22, true)),
        "ContextMenu" => Some((0x5D, true)),
        "Meta" => Some((0x5B, true)),
        "PrintScreen" => Some((0x2C, true)),
        " " => Some((0x20, false)),
        s if s.starts_with('F') && s.len() <= 3 && s.len() >= 2 => {
            s[1..].parse::<u8>().ok().filter(|n| (1..=12).contains(n)).map(|n| (0x6F + n, false))
        }
        s if s.chars().count() == 1 => {
            let ch = s.encode_utf16().next().unwrap_or(0);
            // SAFETY: `VkKeyScanW` takes a single UTF-16 code unit.
            let vk = unsafe { VkKeyScanW(ch) };
            if vk != -1 { Some(((vk & 0xFF) as u8, false)) } else { None }
        }
        _ => None,
    };
    let Some((code, ext)) = vk_opt else { return };
    let ef = if ext { 0x01 } else { 0 };
    // SAFETY: `keybd_event` takes scalar virtual-key codes and flags.
    unsafe {
        if ev.ctrl { keybd_event(0x11, 0, 0, 0); }
        if ev.alt { keybd_event(0x12, 0, 0, 0); }
        if ev.shift { keybd_event(0x10, 0, 0, 0); }
        if ev.meta && code != 0x5B { keybd_event(0x5B, 0, 0x01, 0); }
        keybd_event(code, 0, ef, 0);
        keybd_event(code, 0, ef | 0x02, 0);
        if ev.meta && code != 0x5B { keybd_event(0x5B, 0, 0x01 | 0x02, 0); }
        if ev.shift { keybd_event(0x10, 0, 0x02, 0); }
        if ev.alt { keybd_event(0x12, 0, 0x02, 0); }
        if ev.ctrl { keybd_event(0x11, 0, 0x02, 0); }
    }
}

pub(super) fn apply_input(ev: &RdInput, clip_seen: &AtomicU32) {
    let (ox, oy) = RD_MON_ORIGIN.lock().map(|g| *g).unwrap_or((0, 0));
    let (ax, ay) = (ox + ev.x, oy + ev.y);
    // SAFETY: All Win32 input calls take scalar coordinates/flags or static NUL-terminated C strings;
    // `sas.dll!SendSAS` matches `VOID WINAPI SendSAS(BOOL)` and `hmod` is freed afterwards.
    unsafe {
        match ev.kind.as_str() {
            "click" | "dblclick" => {
                SetCursorPos(ax, ay);
                mouse_event(0x02, 0, 0, 0, 0);
                mouse_event(0x04, 0, 0, 0, 0);
                if ev.kind == "dblclick" {
                    thread::sleep(Duration::from_millis(60));
                    mouse_event(0x02, 0, 0, 0, 0);
                    mouse_event(0x04, 0, 0, 0, 0);
                }
            }
            "rclick" => {
                SetCursorPos(ax, ay);
                mouse_event(0x08, 0, 0, 0, 0);
                mouse_event(0x10, 0, 0, 0, 0);
            }
            "mousedown" => {
                SetCursorPos(ax, ay);
                mouse_event(match ev.btn { 2 => 0x08, 1 => 0x20, _ => 0x02 }, 0, 0, 0, 0);
            }
            "mouseup" => {
                SetCursorPos(ax, ay);
                mouse_event(match ev.btn { 2 => 0x10, 1 => 0x40, _ => 0x04 }, 0, 0, 0, 0);
            }
            "move" => {
                SetCursorPos(ax, ay);
            }
            "wheel" => {
                SetCursorPos(ax, ay);
                mouse_event(0x0800, 0, 0, ev.delta as u32, 0); // MOUSEEVENTF_WHEEL
            }
            "text" => type_text(&ev.text),
            "paste" => {
                // Put the operator's text on the remote clipboard and press Ctrl+V; fall back to typing it.
                if set_clipboard(&ev.text) {
                    clip_seen.store(GetClipboardSequenceNumber(), Ordering::SeqCst);
                    keybd_event(0x11, 0, 0, 0);
                    keybd_event(0x56, 0, 0, 0);
                    keybd_event(0x56, 0, 0x02, 0);
                    keybd_event(0x11, 0, 0x02, 0);
                } else {
                    type_text(&ev.text);
                }
            }
            "key" => press_key(ev),
            "quality" => {
                let q = match ev.level.as_str() {
                    "low" => 0,
                    "high" => 2,
                    "full" => 3,
                    _ => 1,
                };
                RD_QUALITY.store(q, Ordering::Relaxed);
            }
            "monitor" => {
                RD_MONITOR.store(ev.index.min(15), Ordering::Relaxed);
            }
            "codec" => {
                let c = match ev.codec.as_str() { "h264" => 1, "vp9" => 2, "vp8" => 3, "auto" => 4, _ => 0 };
                RD_CODEC.store(c, Ordering::Relaxed);
            }
            "fps" => {
                RD_TARGET_FPS.store(ev.fps.clamp(8, 60), Ordering::Relaxed);
            }
            "privacy" => {
                set_privacy_curtain(ev.enabled);
            }
            "session" => {
                use std::os::windows::process::CommandExt;
                const CREATE_NO_WINDOW: u32 = 0x0800_0000;
                let sid_str = ev.wts_session_id.to_string();
                let tscon_exe = system32_exe("tscon.exe");
                let _ = std::process::Command::new(&tscon_exe)
                    .args([&sid_str, "/dest:console"])
                    .creation_flags(CREATE_NO_WINDOW)
                    .output();
            }
            "cad" => {
                // Secure Attention Sequence via sas.dll!SendSAS(FALSE). Windows ignores it unless the
                // policy SoftwareSASGeneration lets services send it (default: nobody may), and
                // unless it comes from session 0: from the user's session it is silently dropped
                // (tested on Server 2025). So the agent service sends it when we set its event;
                // calling it here is only the fallback for agents without that listener.
                allow_software_sas();
                let ev_name = to_wide("Global\\LANNOCSendSAS");
                let ev = OpenEventW(0x0002, 0, ev_name.as_ptr()); // EVENT_MODIFY_STATE
                if ev != 0 {
                    SetEvent(ev);
                    CloseHandle(ev);
                    return;
                }
                let hmod = LoadLibraryA(b"sas.dll\0".as_ptr());
                if hmod != 0 {
                    let proc = GetProcAddress(hmod, b"SendSAS\0".as_ptr());
                    if proc != 0 {
                        let send_sas: extern "system" fn(i32) = std::mem::transmute(proc);
                        send_sas(0);
                    }
                    FreeLibrary(hmod);
                }
            }
            _ => {}
        }
    }
}
