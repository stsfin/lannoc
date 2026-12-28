//! macOS CoreGraphics mouse, keyboard, and clipboard (pbcopy/pbpaste) handling.
#![cfg(target_os = "macos")]

use serde::Deserialize;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU8, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use super::capture::{RD_MONITOR, RD_MON_ORIGIN, RD_QUALITY};
use super::ffi::{
    CFRelease, CGEventCreateKeyboardEvent, CGEventCreateMouseEvent, CGEventCreateScrollWheelEvent,
    CGEventKeyboardSetUnicodeString, CGEventPost, CGEventRef, CGEventSetFlags,
    CGEventSetIntegerValueField, CGPoint,
};

const HID_TAP: u32 = 0; // kCGHIDEventTap
const EV_LDOWN: u32 = 1;
const EV_LUP: u32 = 2;
const EV_RDOWN: u32 = 3;
const EV_RUP: u32 = 4;
const EV_MOVED: u32 = 5;
const EV_LDRAG: u32 = 6;
const EV_RDRAG: u32 = 7;
const EV_ODOWN: u32 = 25;
const EV_OUP: u32 = 26;
const EV_ODRAG: u32 = 27;
const FIELD_CLICK_STATE: u32 = 1; // kCGMouseEventClickState
const FLAG_SHIFT: u64 = 0x0002_0000;
const FLAG_CTRL: u64 = 0x0004_0000;
const FLAG_ALT: u64 = 0x0008_0000;
const FLAG_CMD: u64 = 0x0010_0000;

pub(super) static RD_CODEC: AtomicU8 = AtomicU8::new(0); // 0=tiles/jpeg, 1=h264, 2=vp9, 3=vp8
pub(super) static RD_TARGET_FPS: AtomicU8 = AtomicU8::new(30);
/// Mouse buttons held down (bit 0 left, 1 right, 2 middle): a move while one is held is a drag.
static HELD: AtomicU8 = AtomicU8::new(0);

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
}

#[derive(Debug, Deserialize)]
pub(super) struct RdSyncResp {
    #[serde(default)]
    pub stop: bool,
    #[serde(default)]
    pub inputs: Vec<RdInput>,
}

fn post(ev: CGEventRef) {
    if !ev.is_null() {
        // SAFETY: `ev` is a non-null CGEvent created by CoreGraphics and released immediately after posting.
        unsafe {
            CGEventPost(HID_TAP, ev);
            CFRelease(ev);
        }
    }
}

fn mouse(kind: u32, x: i32, y: i32, button: u32, clicks: i64) {
    // SAFETY: CoreGraphics mouse event creation and field setters; released via `post`.
    unsafe {
        let ev = CGEventCreateMouseEvent(std::ptr::null(), kind, CGPoint { x: x as f64, y: y as f64 }, button);
        if !ev.is_null() && clicks > 0 {
            CGEventSetIntegerValueField(ev, FIELD_CLICK_STATE, clicks);
        }
        post(ev);
    }
}

fn click(x: i32, y: i32, down: u32, up: u32, button: u32, clicks: i64) {
    mouse(down, x, y, button, clicks);
    mouse(up, x, y, button, clicks);
}

fn key(code: u16, flags: u64) {
    // SAFETY: CoreGraphics keyboard event creation; released via `post`.
    unsafe {
        for down in [true, false] {
            let ev = CGEventCreateKeyboardEvent(std::ptr::null(), code, down);
            if !ev.is_null() {
                CGEventSetFlags(ev, flags);
            }
            post(ev);
        }
    }
}

/// Types any text, whatever the Mac's keyboard layout, by attaching the characters to key events.
fn type_text(text: &str) {
    let units: Vec<u16> = text.encode_utf16().collect();
    for chunk in units.chunks(16) {
        // SAFETY: `chunk` is a valid UTF-16 slice of length `chunk.len()`.
        unsafe {
            for down in [true, false] {
                let ev = CGEventCreateKeyboardEvent(std::ptr::null(), 0, down);
                if !ev.is_null() {
                    CGEventSetFlags(ev, 0);
                    CGEventKeyboardSetUnicodeString(ev, chunk.len(), chunk.as_ptr());
                }
                post(ev);
            }
        }
        thread::sleep(Duration::from_millis(4));
    }
}

/// macOS virtual key code (US layout position) of a key name the browser sends.
fn keycode(name: &str) -> Option<u16> {
    let code = match name {
        "Enter" => 0x24,
        "Tab" => 0x30,
        " " => 0x31,
        "Backspace" => 0x33,
        "Escape" => 0x35,
        "Delete" => 0x75,
        "Insert" | "Help" => 0x72,
        "Home" => 0x73,
        "End" => 0x77,
        "PageUp" => 0x74,
        "PageDown" => 0x79,
        "ArrowLeft" => 0x7B,
        "ArrowRight" => 0x7C,
        "ArrowDown" => 0x7D,
        "ArrowUp" => 0x7E,
        "F1" => 0x7A,
        "F2" => 0x78,
        "F3" => 0x63,
        "F4" => 0x76,
        "F5" => 0x60,
        "F6" => 0x61,
        "F7" => 0x62,
        "F8" => 0x64,
        "F9" => 0x65,
        "F10" => 0x6D,
        "F11" => 0x67,
        "F12" => 0x6F,
        s if s.chars().count() == 1 => {
            let c = s.chars().next()?.to_ascii_lowercase();
            let table = "asdfhgzxcv\u{0}bqweryt123465=97-80]ou[ip\u{0}lj'k;\\,/nm.";
            if let Some(i) = table.chars().position(|t| t == c && t != '\u{0}') {
                return Some(i as u16);
            }
            return match c {
                '`' => Some(0x32),
                _ => None,
            };
        }
        _ => return None,
    };
    Some(code)
}

pub(super) fn set_clipboard(text: &str) -> bool {
    use std::io::Write as _;
    let Ok(mut child) = Command::new("/usr/bin/pbcopy")
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
    else {
        return false;
    };
    let ok = child.stdin.take().map(|mut s| s.write_all(text.as_bytes()).is_ok()).unwrap_or(false);
    ok && child.wait().map(|s| s.success()).unwrap_or(false)
}

pub(super) fn get_clipboard() -> Option<String> {
    let out = Command::new("/usr/bin/pbpaste")
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()?;
    out.status.success().then(|| String::from_utf8_lossy(&out.stdout).to_string())
}

pub(super) fn apply_input(ev: &RdInput, last_clip: &Mutex<String>) {
    let (ox, oy) = RD_MON_ORIGIN.lock().map(|g| *g).unwrap_or((0, 0));
    let (x, y) = (ox + ev.x, oy + ev.y);
    match ev.kind.as_str() {
        "click" => click(x, y, EV_LDOWN, EV_LUP, 0, 1),
        "dblclick" => {
            click(x, y, EV_LDOWN, EV_LUP, 0, 1);
            thread::sleep(Duration::from_millis(40));
            click(x, y, EV_LDOWN, EV_LUP, 0, 2);
        }
        "rclick" => click(x, y, EV_RDOWN, EV_RUP, 1, 1),
        "mousedown" => {
            let (kind, bit, button) = match ev.btn {
                2 => (EV_RDOWN, 2, 1),
                1 => (EV_ODOWN, 4, 2),
                _ => (EV_LDOWN, 1, 0),
            };
            HELD.fetch_or(bit, Ordering::SeqCst);
            mouse(kind, x, y, button, 1);
        }
        "mouseup" => {
            let (kind, bit, button) = match ev.btn {
                2 => (EV_RUP, 2, 1),
                1 => (EV_OUP, 4, 2),
                _ => (EV_LUP, 1, 0),
            };
            HELD.fetch_and(!bit, Ordering::SeqCst);
            mouse(kind, x, y, button, 1);
        }
        "move" => {
            let held = HELD.load(Ordering::SeqCst);
            let (kind, button) = if held & 1 != 0 {
                (EV_LDRAG, 0)
            } else if held & 2 != 0 {
                (EV_RDRAG, 1)
            } else if held & 4 != 0 {
                (EV_ODRAG, 2)
            } else {
                (EV_MOVED, 0)
            };
            mouse(kind, x, y, button, 0);
        }
        "wheel" => {
            mouse(EV_MOVED, x, y, 0, 0);
            // The viewer sends Windows wheel units (120 per notch, positive = away from the user).
            let lines = (ev.delta / 40).clamp(-30, 30);
            // SAFETY: Scalar scroll-wheel event; released via `post`.
            unsafe {
                post(CGEventCreateScrollWheelEvent(
                    std::ptr::null(),
                    1,
                    1,
                    if lines == 0 { ev.delta.signum() } else { lines },
                ));
            }
        }
        "text" => type_text(&ev.text),
        "paste" => {
            // Put the operator's text on the Mac's clipboard and press Cmd+V; fall back to typing it.
            if set_clipboard(&ev.text) {
                if let Ok(mut c) = last_clip.lock() {
                    *c = ev.text.clone();
                }
                key(0x09, FLAG_CMD);
            } else {
                type_text(&ev.text);
            }
        }
        "key" => {
            let mut flags = 0u64;
            if ev.ctrl { flags |= FLAG_CTRL; }
            if ev.alt { flags |= FLAG_ALT; }
            if ev.shift { flags |= FLAG_SHIFT; }
            if ev.meta { flags |= FLAG_CMD; }
            match keycode(&ev.key) {
                Some(code) => key(code, flags),
                None if flags == 0 && ev.key.chars().count() == 1 => type_text(&ev.key),
                None => {}
            }
        }
        "quality" => {
            let q = match ev.level.as_str() { "low" => 0, "high" => 2, "full" => 3, _ => 1 };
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
        // Ctrl+Alt+Del does not exist on a Mac.
        _ => {}
    }
}
