//! macOS Remote Desktop helper. Same protocol as the Windows helper (win_rd.rs): JPEG frames and input
//! events over outbound HTTPS to LAN NOC `/api/v56/rmm-agent/rd/agent-sync`.
//!
//! The agent is a root LaunchDaemon, which cannot see the user's screen. The server's launch script starts
//! this helper inside the signed-in user's GUI session (`launchctl asuser <uid> sudo -u <user> ...`).
//!
//! macOS only lets it capture the screen and send mouse/keyboard input after a person at the Mac allows
//! **Screen Recording** and **Accessibility** for *LAN NOC Agent* in System Settings. That
//! cannot be done remotely (by Apple's design). The helper reports which permission is missing
//! (`capture_error` = `macos_permission:...`); the viewer shows the technician a step-by-step guide. The
//! agent is not signed with an Apple Developer ID, so macOS may ask again after an agent update. Admins
//! can pre-approve Accessibility with their own MDM privacy profile, or sign their own build.

#[cfg(target_os = "macos")]
mod imp {
    use base64::Engine as _;
    use jpeg_encoder::{ColorType, Encoder};
    use serde::Deserialize;
    use std::ffi::c_void;
    use std::process::{Command, Stdio};
    use std::sync::atomic::{AtomicBool, AtomicU64, AtomicU8, Ordering};
    use std::sync::{Arc, Mutex};
    use std::thread;
    use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

    type CFTypeRef = *const c_void;
    type CGImageRef = *const c_void;
    type CGEventRef = *const c_void;

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct CGPoint {
        x: f64,
        y: f64,
    }
    #[repr(C)]
    #[derive(Clone, Copy)]
    struct CGSize {
        width: f64,
        height: f64,
    }
    #[repr(C)]
    #[derive(Clone, Copy)]
    struct CGRect {
        origin: CGPoint,
        size: CGSize,
    }

    #[link(name = "CoreFoundation", kind = "framework")]
    extern "C" {
        fn CFRelease(cf: CFTypeRef);
        fn CFDataGetBytePtr(data: CFTypeRef) -> *const u8;
        fn CFDataGetLength(data: CFTypeRef) -> isize;
        fn CFDictionaryCreate(
            alloc: CFTypeRef,
            keys: *const CFTypeRef,
            values: *const CFTypeRef,
            n: isize,
            key_cb: *const c_void,
            val_cb: *const c_void,
        ) -> CFTypeRef;
        static kCFTypeDictionaryKeyCallBacks: c_void;
        static kCFTypeDictionaryValueCallBacks: c_void;
        static kCFBooleanTrue: CFTypeRef;
    }

    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGMainDisplayID() -> u32;
        fn CGGetActiveDisplayList(max_displays: u32, active_displays: *mut u32, display_count: *mut u32) -> i32;
        fn CGDisplayBounds(display: u32) -> CGRect;
        fn CGDisplayCreateImage(display: u32) -> CGImageRef;
        fn CGImageGetWidth(img: CGImageRef) -> usize;
        fn CGImageGetHeight(img: CGImageRef) -> usize;
        fn CGImageGetBytesPerRow(img: CGImageRef) -> usize;
        fn CGImageGetBitsPerPixel(img: CGImageRef) -> usize;
        fn CGImageGetDataProvider(img: CGImageRef) -> CFTypeRef;
        fn CGDataProviderCopyData(provider: CFTypeRef) -> CFTypeRef;
        fn CGImageRelease(img: CGImageRef);
        fn CGPreflightScreenCaptureAccess() -> bool;
        fn CGRequestScreenCaptureAccess() -> bool;
        fn CGEventCreateMouseEvent(source: CFTypeRef, kind: u32, pos: CGPoint, button: u32) -> CGEventRef;
        fn CGEventCreateKeyboardEvent(source: CFTypeRef, keycode: u16, down: bool) -> CGEventRef;
        fn CGEventCreateScrollWheelEvent(source: CFTypeRef, units: u32, count: u32, wheel1: i32, ...) -> CGEventRef;
        fn CGEventSetFlags(ev: CGEventRef, flags: u64);
        fn CGEventSetIntegerValueField(ev: CGEventRef, field: u32, value: i64);
        fn CGEventKeyboardSetUnicodeString(ev: CGEventRef, len: usize, chars: *const u16);
        fn CGEventPost(tap: u32, ev: CGEventRef);
    }

    #[link(name = "ApplicationServices", kind = "framework")]
    extern "C" {
        fn AXIsProcessTrusted() -> bool;
        fn AXIsProcessTrustedWithOptions(options: CFTypeRef) -> bool;
        static kAXTrustedCheckOptionPrompt: CFTypeRef;
    }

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

    /// Picture quality the operator picked: 0 low, 1 balanced (default), 2 high, 3 full.
    static RD_QUALITY: AtomicU8 = AtomicU8::new(1);
    static RD_CODEC: AtomicU8 = AtomicU8::new(0); // 0=tiles/jpeg, 1=h264, 2=vp9, 3=vp8
    static RD_TARGET_FPS: AtomicU8 = AtomicU8::new(30);
    /// Mouse buttons held down (bit 0 left, 1 right, 2 middle): a move while one is held is a drag.
    static HELD: AtomicU8 = AtomicU8::new(0);

    fn quality_profile() -> (usize, u8) {
        match RD_QUALITY.load(Ordering::Relaxed) {
            0 => (1366, 55),
            2 => (2560, 85),
            3 => (0, 92),
            _ => (1920, 75),
        }
    }

    fn now_ms() -> u64 {
        SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
    }

    /// Which permissions are missing, as the viewer's guide expects them ("screen", "accessibility").
    fn missing_permissions(prompt: bool) -> Vec<&'static str> {
        let mut out = Vec::new();
        unsafe {
            if !CGPreflightScreenCaptureAccess() {
                if prompt {
                    // Adds lannoc-agent to System Settings > Screen Recording, so the user only flips the switch.
                    CGRequestScreenCaptureAccess();
                }
                out.push("screen");
            }
            let trusted = if prompt {
                let keys = [kAXTrustedCheckOptionPrompt];
                let vals = [kCFBooleanTrue];
                let opts = CFDictionaryCreate(
                    std::ptr::null(),
                    keys.as_ptr(),
                    vals.as_ptr(),
                    1,
                    &kCFTypeDictionaryKeyCallBacks as *const c_void,
                    &kCFTypeDictionaryValueCallBacks as *const c_void,
                );
                let ok = AXIsProcessTrustedWithOptions(opts);
                if !opts.is_null() {
                    CFRelease(opts);
                }
                ok
            } else {
                AXIsProcessTrusted()
            };
            if !trusted {
                out.push("accessibility");
            }
        }
        out
    }

    /// macOS shows its own question for Screen Recording at most once, so open the list with the switch.
    fn open_screen_recording_settings() {
        let _ = Command::new("/usr/bin/open")
            .arg("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
            .spawn();
    }

    /// `lannoc-agent mac-perm-check`: prints the missing permissions (empty line when none). A process
    /// only sees a newly granted Screen Recording permission after it restarts, so the waiting helper asks
    /// a fresh process.
    pub fn print_permission_check() {
        println!("{}", missing_permissions(false).join(","));
    }

    fn fresh_permission_check() -> Option<Vec<String>> {
        let exe = std::env::current_exe().ok()?;
        let out = Command::new(exe).arg("mac-perm-check").stdin(Stdio::null()).stderr(Stdio::null()).output().ok()?;
        let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
        Some(s.split(',').filter(|x| !x.is_empty()).map(|x| x.to_string()).collect())
    }

    static RD_MONITOR: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    static RD_MON_ORIGIN: Mutex<(i32, i32)> = Mutex::new((0, 0));

    fn list_displays() -> Vec<(u32, CGRect)> {
        let main = unsafe { CGMainDisplayID() };
        let mut ids = [0u32; 16];
        let mut cnt: u32 = 0;
        let rc = unsafe { CGGetActiveDisplayList(16, ids.as_mut_ptr(), &mut cnt) };
        let mut out: Vec<(u32, CGRect)> = Vec::new();
        if rc == 0 && cnt > 0 {
            for &id in &ids[..(cnt as usize).min(16)] {
                let b = unsafe { CGDisplayBounds(id) };
                if b.size.width > 0.0 && b.size.height > 0.0 {
                    out.push((id, b));
                }
            }
        }
        if out.is_empty() {
            out.push((main, unsafe { CGDisplayBounds(main) }));
        } else {
            out.sort_by(|a, b| {
                let pa = if a.0 == main { 0 } else { 1 };
                let pb = if b.0 == main { 0 } else { 1 };
                pa.cmp(&pb).then_with(|| (a.1.origin.x as i32).cmp(&(b.1.origin.x as i32)))
            });
        }
        out
    }

    /// Active display as RGB, shrunk by a whole-number factor for the quality level. Returns
    /// (screen width, screen height in points, out w, out h, rgb, active_idx, displays).
    fn capture_rgb() -> Option<(i32, i32, usize, usize, Vec<u8>, usize, Vec<(u32, CGRect)>)> {
        unsafe {
            let disps = list_displays();
            let req_idx = RD_MONITOR.load(Ordering::Relaxed);
            let active_idx = if req_idx < disps.len() { req_idx } else { 0 };
            let (disp, b) = disps[active_idx];
            if let Ok(mut o) = RD_MON_ORIGIN.lock() {
                *o = (b.origin.x.round() as i32, b.origin.y.round() as i32);
            }
            let img = CGDisplayCreateImage(disp);
            if img.is_null() {
                return None;
            }
            let (w, h) = (CGImageGetWidth(img), CGImageGetHeight(img));
            let bpr = CGImageGetBytesPerRow(img);
            let bpp = CGImageGetBitsPerPixel(img);
            let data = CGDataProviderCopyData(CGImageGetDataProvider(img));
            if data.is_null() || bpp != 32 || w == 0 || h == 0 || w > 16384 || h > 16384 {
                if !data.is_null() {
                    CFRelease(data);
                }
                CGImageRelease(img);
                return None;
            }
            let len = CFDataGetLength(data).max(0) as usize;
            let src = std::slice::from_raw_parts(CFDataGetBytePtr(data), len);
            let (max_w, _) = quality_profile();
            // Retina screens are 2x the point size: shrink by whole numbers, which keeps text sharp.
            let scale = if max_w > 0 && w > max_w { (w + max_w - 1) / max_w } else { 1 };
            let (ow, oh) = (w / scale, h / scale);
            if ow == 0 || oh == 0 {
                CFRelease(data);
                CGImageRelease(img);
                return None;
            }
            let mut rgb = vec![0u8; ow * oh * 3];
            let n = (scale * scale) as u32;
            // CGDisplayCreateImage gives 32-bit BGRA (little-endian, alpha first in the 32-bit word).
            for oy in 0..oh {
                for ox in 0..ow {
                    let mut acc = [0u32; 3];
                    for dy in 0..scale {
                        let row = (oy * scale + dy) * bpr + ox * scale * 4;
                        for dx in 0..scale {
                            let px = row + dx * 4;
                            if px + 2 < len {
                                acc[0] += src[px] as u32;
                                acc[1] += src[px + 1] as u32;
                                acc[2] += src[px + 2] as u32;
                            }
                        }
                    }
                    let o = (oy * ow + ox) * 3;
                    rgb[o] = (acc[2] / n) as u8;
                    rgb[o + 1] = (acc[1] / n) as u8;
                    rgb[o + 2] = (acc[0] / n) as u8;
                }
            }
            CFRelease(data);
            CGImageRelease(img);
            let (pw, ph) = (b.size.width.round() as i32, b.size.height.round() as i32);
            Some((if pw > 0 { pw } else { w as i32 }, if ph > 0 { ph } else { h as i32 }, ow, oh, rgb, active_idx, disps))
        }
    }

    /// Fallback when CGDisplayCreateImage gives nothing (Apple is retiring it): macOS's own `screencapture`
    /// tool, shrunk with `sips`. Slower, but needs only the same Screen Recording permission.
    fn capture_jpeg_fallback() -> Option<(i32, i32, Vec<u8>)> {
        let path = std::env::temp_dir().join(format!("lannoc-rd-{}.jpg", std::process::id()));
        let p = path.to_string_lossy().to_string();
        let ok = Command::new("/usr/sbin/screencapture").args(["-x", "-m", "-t", "jpg", &p]).stdin(Stdio::null()).stderr(Stdio::null()).status().map(|s| s.success()).unwrap_or(false);
        if !ok {
            return None;
        }
        let (max_w, _) = quality_profile();
        if max_w > 0 {
            let _ = Command::new("/usr/bin/sips").args(["-Z", &max_w.to_string(), &p]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).status();
        }
        let bytes = std::fs::read(&path).ok()?;
        let _ = std::fs::remove_file(&path);
        let b = unsafe { CGDisplayBounds(CGMainDisplayID()) };
        Some((b.size.width.round() as i32, b.size.height.round() as i32, bytes))
    }

    fn frame_hash(buf: &[u8]) -> u64 {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        for c in buf.chunks(8) {
            let mut a = [0u8; 8];
            a[..c.len()].copy_from_slice(c);
            h = (h ^ u64::from_le_bytes(a)).wrapping_mul(0x0100_0000_01b3);
        }
        h
    }

    fn post(ev: CGEventRef) {
        if !ev.is_null() {
            unsafe {
                CGEventPost(HID_TAP, ev);
                CFRelease(ev);
            }
        }
    }

    fn mouse(kind: u32, x: i32, y: i32, button: u32, clicks: i64) {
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
            "F1" => 0x7A, "F2" => 0x78, "F3" => 0x63, "F4" => 0x76, "F5" => 0x60, "F6" => 0x61,
            "F7" => 0x62, "F8" => 0x64, "F9" => 0x65, "F10" => 0x6D, "F11" => 0x67, "F12" => 0x6F,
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

    #[derive(Debug, Deserialize)]
    struct RdInput {
        #[serde(rename = "type")]
        kind: String,
        #[serde(default)]
        x: i32,
        #[serde(default)]
        y: i32,
        #[serde(default)]
        delta: i32,
        #[serde(default)]
        btn: u8,
        #[serde(default)]
        key: String,
        #[serde(default)]
        ctrl: bool,
        #[serde(default)]
        alt: bool,
        #[serde(default)]
        shift: bool,
        #[serde(default)]
        meta: bool,
        #[serde(default)]
        text: String,
        #[serde(default)]
        level: String,
        #[serde(default)]
        index: usize,
        #[serde(default)]
        codec: String,
        #[serde(default)]
        fps: u8,
        #[serde(default)]
        sdp: String,
    }

    #[derive(Debug, Deserialize)]
    struct RdSyncResp {
        #[serde(default)]
        stop: bool,
        #[serde(default)]
        inputs: Vec<RdInput>,
    }

    fn set_clipboard(text: &str) -> bool {
        use std::io::Write as _;
        let Ok(mut child) = Command::new("/usr/bin/pbcopy").stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null()).spawn() else {
            return false;
        };
        let ok = child.stdin.take().map(|mut s| s.write_all(text.as_bytes()).is_ok()).unwrap_or(false);
        ok && child.wait().map(|s| s.success()).unwrap_or(false)
    }

    fn get_clipboard() -> Option<String> {
        let out = Command::new("/usr/bin/pbpaste").stdin(Stdio::null()).stderr(Stdio::null()).output().ok()?;
        out.status.success().then(|| String::from_utf8_lossy(&out.stdout).to_string())
    }

    fn apply_input(ev: &RdInput, last_clip: &Mutex<String>) {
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
                let (kind, bit, button) = match ev.btn { 2 => (EV_RDOWN, 2, 1), 1 => (EV_ODOWN, 4, 2), _ => (EV_LDOWN, 1, 0) };
                HELD.fetch_or(bit, Ordering::SeqCst);
                mouse(kind, x, y, button, 1);
            }
            "mouseup" => {
                let (kind, bit, button) = match ev.btn { 2 => (EV_RUP, 2, 1), 1 => (EV_OUP, 4, 2), _ => (EV_LUP, 1, 0) };
                HELD.fetch_and(!bit, Ordering::SeqCst);
                mouse(kind, x, y, button, 1);
            }
            "move" => {
                let held = HELD.load(Ordering::SeqCst);
                let (kind, button) = if held & 1 != 0 { (EV_LDRAG, 0) } else if held & 2 != 0 { (EV_RDRAG, 1) } else if held & 4 != 0 { (EV_ODRAG, 2) } else { (EV_MOVED, 0) };
                mouse(kind, x, y, button, 0);
            }
            "wheel" => {
                mouse(EV_MOVED, x, y, 0, 0);
                // The viewer sends Windows wheel units (120 per notch, positive = away from the user).
                let lines = (ev.delta / 40).clamp(-30, 30);
                unsafe { post(CGEventCreateScrollWheelEvent(std::ptr::null(), 1, 1, if lines == 0 { ev.delta.signum() } else { lines })) };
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

    /// Asks the signed-in user with a standard macOS dialog. Returns true when they allow it.
    fn ask_consent(operator: &str, reason: &str) -> bool {
        let ui_val: Option<serde_json::Value> = std::env::var("Z9_RD_UI_B64").ok()
            .and_then(|b| base64::engine::general_purpose::STANDARD.decode(b.trim()).ok())
            .and_then(|bytes| serde_json::from_slice(&bytes).ok());
        let ui_get = |k: &str, fb: &str| -> String {
            ui_val.as_ref().and_then(|v| v.get(k)).and_then(|s| s.as_str()).filter(|s| !s.is_empty()).unwrap_or(fb).to_string()
        };
        let clean = |s: &str| s.replace(['"', '\\'], "").replace('\n', "\\n").chars().take(600).collect::<String>();
        let default_body = format!(
            "Z9 Control Center Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
            clean(operator), clean(reason)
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

    pub fn run_rd_helper(server: &str, token: &str, session_id: &str, operator: &str, reason: &str, require_consent: bool) {
        let euid = unsafe { libc_geteuid() };
        eprintln!("[lannoc-rd] session {}: starting (euid={}, consent={})", session_id, euid, require_consent);
        let client = match crate::tls_pin::server_client_builder().timeout(Duration::from_secs(15)).build() {
            Ok(c) => c,
            Err(e) => {
                eprintln!("[lannoc-rd] session {}: HTTP client build failed: {e}", session_id);
                return;
            }
        };
        let sync_url = format!("{}/api/v56/rmm-agent/rd/agent-sync", server.trim_end_matches('/'));
        let auth = format!("Bearer {}", token);
        let send = |body: serde_json::Value| -> Option<RdSyncResp> {
            client.post(&sync_url).header("Authorization", &auth).json(&body).send().ok().and_then(|r| r.json::<RdSyncResp>().ok())
        };

        // Started as root: nobody is signed in (login window), so there is no screen to share and nobody to ask.
        if euid == 0 {
            eprintln!("[lannoc-rd] session {}: running as root (loginwindow), reporting locked", session_id);
            send(serde_json::json!({ "session_id": session_id, "status": "locked", "no_inputs": true, "desktop": "loginwindow" }));
            return;
        }

        if require_consent && !ask_consent(operator, reason) {
            eprintln!("[lannoc-rd] session {}: consent denied or dialog failed", session_id);
            send(serde_json::json!({ "session_id": session_id, "status": "denied", "no_inputs": true }));
            return;
        }

        // Missing permissions: tell the viewer (it shows the technician what the user has to switch on)
        // and wait. macOS applies a new Screen Recording permission only to a new process, so a fresh
        // `mac-perm-check` decides when to go on; then this helper starts a fresh copy of itself.
        let missing = missing_permissions(true);
        eprintln!("[lannoc-rd] session {}: missing permissions at start: {:?}", session_id, missing);
        if !missing.is_empty() {
            let started = Instant::now();
            let mut last: Vec<String> = missing.iter().map(|s| s.to_string()).collect();
            let mut settings_open = false;
            let mut unanswered = 0;
            loop {
                // One thing at a time: the settings window would cover macOS' question about Accessibility.
                if !settings_open && last.iter().any(|x| x == "screen") && !last.iter().any(|x| x == "accessibility") {
                    open_screen_recording_settings();
                    settings_open = true;
                }
                let resp = send(serde_json::json!({
                    "session_id": session_id, "status": "active", "no_inputs": true, "capture_ok": false,
                    "desktop": "console", "capture_error": format!("macos_permission:{}", last.join(",")),
                }));
                // A server that is gone cannot end the session: give up after about a minute without an answer.
                unanswered = if resp.is_some() { 0 } else { unanswered + 1 };
                if unanswered >= 20 || resp.as_ref().map(|r| r.stop).unwrap_or(false) || started.elapsed() > Duration::from_secs(15 * 60) {
                    return;
                }
                thread::sleep(Duration::from_secs(3));
                if let Some(mut now) = fresh_permission_check() {
                    // Accessibility also applies to a running process. A fresh process has been seen to keep
                    // reporting it as missing after the user switched it on (a new session then worked), so
                    // trust this process's own answer too.
                    if now.iter().any(|x| x == "accessibility") && unsafe { AXIsProcessTrusted() } {
                        now.retain(|x| x != "accessibility");
                    }
                    if now != last {
                        eprintln!("[lannoc-rd] session {}: still missing: {:?}", session_id, now);
                    }
                    if now.is_empty() {
                        eprintln!("[lannoc-rd] session {}: permissions granted, starting a fresh helper", session_id);
                        if let Ok(exe) = std::env::current_exe() {
                            // Consent was already given for this session: the new copy must not ask again.
                            let _ = Command::new(exe)
                                .args(["rd-helper", "--server", server, "--token", token, "--session-id", session_id, "--operator", operator, "--reason", reason,
                                       "--pin-sha256", crate::tls_pin::current_pin()])
                                .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
                                .spawn();
                        }
                        return;
                    }
                    last = now;
                }
            }
        }

        send(serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true, "desktop": "console", "capture_error": "" }));

        // Keep the display awake while the session runs (and wake it now); ends with this process.
        let _ = Command::new("/usr/bin/caffeinate")
            .args(["-d", "-u", "-w", &std::process::id().to_string()])
            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
            .spawn();

        let stop = Arc::new(AtomicBool::new(false));
        let last_input_ms = Arc::new(AtomicU64::new(0));
        let input_wake = Arc::new((Mutex::new(0u64), std::sync::Condvar::new()));
        // Clipboard text copied on the Mac goes to the operator; what was there before, and what the
        // operator pasted, does not.
        let last_clip = Arc::new(Mutex::new(get_clipboard().unwrap_or_default()));
        let rtc_peer: Arc<Mutex<Option<crate::rd_webrtc::RdWebRtcPeer>>> = Arc::new(Mutex::new(None));

        let input_thread = {
            let (client, url, auth, sid) = (client.clone(), sync_url.clone(), auth.clone(), session_id.to_string());
            let (stop, last_input_ms, last_clip, rtc_peer_in, input_wake_in) = (
                stop.clone(), last_input_ms.clone(), last_clip.clone(), rtc_peer.clone(), input_wake.clone(),
            );
            thread::spawn(move || {
                let mut fails = 0;
                while !stop.load(Ordering::SeqCst) {
                    let resp = client
                        .post(&url)
                        .header("Authorization", &auth)
                        .timeout(Duration::from_secs(40))
                        .json(&serde_json::json!({ "session_id": sid, "wait": 20 }))
                        .send();
                    match resp.ok().and_then(|r| r.json::<RdSyncResp>().ok()) {
                        Some(p) => {
                            fails = 0;
                            if p.stop {
                                stop.store(true, Ordering::SeqCst);
                                let (lk, cv) = &*input_wake_in;
                                if let Ok(mut g) = lk.lock() { *g = g.wrapping_add(1); cv.notify_all(); }
                                break;
                            }
                            let chat_url = url.replace("/rd/agent-sync", "/rd/agent-chat");
                            let rtc_url = url.replace("/rd/agent-sync", "/rd/rtc/agent-signal");
                            for ev in &p.inputs {
                                if ev.kind == "chat" {
                                    let cu = chat_url.clone();
                                    let au = auth.clone();
                                    let si = sid.clone();
                                    let msg = ev.text.clone();
                                    thread::spawn(move || {
                                        let ui_val: Option<serde_json::Value> = std::env::var("Z9_RD_UI_B64").ok()
                                            .and_then(|b| base64::engine::general_purpose::STANDARD.decode(b.trim()).ok())
                                            .and_then(|bytes| serde_json::from_slice(&bytes).ok());
                                        let ui_get = |k: &str, fb: &str| -> String {
                                            ui_val.as_ref().and_then(|v| v.get(k)).and_then(|s| s.as_str()).filter(|s| !s.is_empty()).unwrap_or(fb).replace(['\\', '"'], "")
                                        };
                                        let chat_t = ui_get("chat_title", "Z9 Control Center Live Support Chat");
                                        let close_b = ui_get("chat_close", "Close");
                                        let send_b = ui_get("chat_send", "Send Reply");
                                        let esc = super::escape_applescript_str(&msg);
                                        let script = format!(
                                            "text returned of (display dialog \"IT Support: {esc}\" default answer \"\" with title \"{chat_t}\" buttons {{\"{close_b}\", \"{send_b}\"}} default button \"{send_b}\")"
                                        );
                                        if let Ok(out) = std::process::Command::new("/usr/bin/osascript").args(["-e", &script]).output() {
                                            if out.status.success() {
                                                let reply = String::from_utf8_lossy(&out.stdout).trim().to_string();
                                                if !reply.is_empty() {
                                                    if let Ok(chat_client) = crate::tls_pin::server_client_builder()
                                                        .timeout(Duration::from_secs(10))
                                                        .build()
                                                    {
                                                        let _ = chat_client
                                                            .post(&cu)
                                                            .header("Authorization", &au)
                                                            .json(&serde_json::json!({ "session_id": si, "author": "Mac User", "text": reply }))
                                                            .send();
                                                    }
                                                }
                                            }
                                        }
                                    });
                                } else if ev.kind == "rtc_offer" {
                                    let peer = crate::rd_webrtc::RdWebRtcPeer::start(rtc_url.clone(), auth.clone(), sid.clone(), ev.sdp.clone());
                                    if let Ok(mut g) = rtc_peer_in.lock() {
                                        *g = Some(peer);
                                    }
                                } else {
                                    apply_input(ev, &last_clip);
                                }
                            }
                            if !p.inputs.is_empty() {
                                last_input_ms.store(now_ms(), Ordering::SeqCst);
                                let (lk, cv) = &*input_wake_in;
                                if let Ok(mut g) = lk.lock() { *g = g.wrapping_add(1); cv.notify_all(); }
                            }
                        }
                        None => {
                            fails += 1;
                            if fails > 10 {
                                stop.store(true, Ordering::SeqCst);
                                let (lk, cv) = &*input_wake_in;
                                if let Ok(mut g) = lk.lock() { *g = g.wrapping_add(1); cv.notify_all(); }
                                break;
                            }
                            thread::sleep(Duration::from_secs(1));
                        }
                    }
                }
            })
        };

        // Frame loop, paced like the Windows helper: about 8 fps while busy, 3 fps when idle.
        fn encode_dirty_tiles(prev: &[u8], curr: &[u8], ow: usize, oh: usize, quality: u8) -> Option<Vec<serde_json::Value>> {
            if prev.len() != curr.len() || ow == 0 || oh == 0 || prev.len() != ow * oh * 3 {
                return None;
            }
            const TS: usize = 64;
            let cols = (ow + TS - 1) / TS;
            let rows = (oh + TS - 1) / TS;
            let max_dirty = ((cols * rows) * 35 / 100).max(1).min(96);
            let mut dirty: Vec<(usize, usize, usize, usize)> = Vec::new();
            for ty in 0..rows {
                let y0 = ty * TS;
                let th = (oh - y0).min(TS);
                for tx in 0..cols {
                    let x0 = tx * TS;
                    let tw = (ow - x0).min(TS);
                    let mut diff = false;
                    'px: for y in (y0..y0 + th).step_by(2) {
                        let row_off = y * ow * 3;
                        for x in (x0..x0 + tw).step_by(2) {
                            let o = row_off + x * 3;
                            if (prev[o] as i16 - curr[o] as i16).abs() > 3
                                || (prev[o + 1] as i16 - curr[o + 1] as i16).abs() > 3
                                || (prev[o + 2] as i16 - curr[o + 2] as i16).abs() > 3
                            {
                                diff = true;
                                break 'px;
                            }
                        }
                    }
                    if diff {
                        dirty.push((x0, y0, tw, th));
                        if dirty.len() > max_dirty {
                            return None;
                        }
                    }
                }
            }
            if dirty.is_empty() {
                return None;
            }
            let mut out_tiles = Vec::with_capacity(dirty.len());
            let mut tile_rgb = Vec::with_capacity(TS * TS * 3);
            let mut jpg = Vec::with_capacity(8192);
            for (x0, y0, tw, th) in dirty {
                tile_rgb.clear();
                for y in y0..y0 + th {
                    let s = (y * ow + x0) * 3;
                    tile_rgb.extend_from_slice(&curr[s..s + tw * 3]);
                }
                jpg.clear();
                if Encoder::new(&mut jpg, quality).encode(&tile_rgb, tw as u16, th as u16, ColorType::Rgb).is_ok() {
                    out_tiles.push(serde_json::json!({
                        "x": x0, "y": y0, "w": tw, "h": th,
                        "b64": base64::engine::general_purpose::STANDARD.encode(&jpg),
                    }));
                }
            }
            if out_tiles.is_empty() { None } else { Some(out_tiles) }
        }

        let deadline = Instant::now() + Duration::from_secs(4 * 3600);
        let mut last_hash = 0u64;
        let mut prev_rgb: Vec<u8> = Vec::new();
        let mut prev_dims: (usize, usize) = (0, 0);
        let mut tile_streak: u32 = 0;
        let mut hw_enc: Option<crate::video_enc::PersistentVideoEncoder> = None;
        let mut hw_enc_mode: u8 = 0;
        let mut fps_win_start = Instant::now();
        let mut fps_frames: u32 = 0;
        let mut measured_fps: f32 = 0.0;
        let mut last_post = Instant::now() - Duration::from_secs(60);
        let mut last_change = Instant::now();
        let mut last_clip_check = Instant::now();
        let mut wake_seen: u64 = 0;
        while !stop.load(Ordering::SeqCst) && Instant::now() < deadline {
            let t0 = Instant::now();
            let mut body = serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true, "desktop": "console" });
            let mut send_now = last_post.elapsed() > Duration::from_secs(2);
            match capture_rgb() {
                Some((w, h, ow, oh, rgb, active_idx, disps)) => {
                    let hash = frame_hash(&rgb) ^ ((RD_QUALITY.load(Ordering::Relaxed) as u64 + 1) << 56) ^ ((active_idx as u64 + 1) << 48) ^ ((ow as u64) << 40);
                    if hash != last_hash || last_post.elapsed() > Duration::from_secs(5) {
                        let q = quality_profile().1;
                        let req_codec = RD_CODEC.load(Ordering::Relaxed);
                        if req_codec != hw_enc_mode {
                            hw_enc_mode = req_codec;
                            hw_enc = match req_codec {
                                1 => crate::video_enc::detect_hw_encoder("h264"),
                                2 => crate::video_enc::detect_hw_encoder("vp9"),
                                3 => crate::video_enc::detect_hw_encoder("vp8"),
                                4 => crate::video_enc::detect_hw_encoder("auto"),
                                _ => None,
                            }
                            .map(|(vc, name)| crate::video_enc::PersistentVideoEncoder::new(vc, name));
                        }
                        let rtc_live = rtc_peer.lock().ok().and_then(|g| g.as_ref().map(|p| p.is_connected())).unwrap_or(false);
                        let target_fps = RD_TARGET_FPS.load(Ordering::Relaxed).clamp(8, 60);
                        let sent_video = if let Some(ref mut enc) = hw_enc {
                            let br = match RD_QUALITY.load(Ordering::Relaxed) { 0 => 700, 2 => 2500, 3 => 4500, _ => 1500 };
                            let vc = enc.codec();
                            let enc_name = enc.encoder_name();
                            if rtc_live && vc == crate::video_enc::VideoCodec::H264 {
                                let frames = enc.encode_all(&rgb, ow, oh, target_fps, br);
                                if !frames.is_empty() {
                                    if hash != last_hash {
                                        last_change = Instant::now();
                                    }
                                    last_hash = hash;
                                    // Send every frame in order; if one cannot be queued, restart the encoder so the
                                    // stream picks up again from a keyframe instead of smearing.
                                    let mut gap = true;
                                    if let Ok(g) = rtc_peer.lock() {
                                        if let Some(ref p) = *g {
                                            let dur = (1000 / target_fps as u64).max(16);
                                            gap = !frames.into_iter().all(|(chunk, _)| p.send_h264(chunk, dur));
                                        }
                                    }
                                    if gap {
                                        enc.stop();
                                    }
                                    body["hw_encoder"] = serde_json::json!(enc_name);
                                    body["transport_mode"] = serde_json::json!("webrtc");
                                    body["width"] = serde_json::json!(w);
                                    body["height"] = serde_json::json!(h);
                                    body["out_width"] = serde_json::json!(ow);
                                    body["out_height"] = serde_json::json!(oh);
                                    body["active_monitor"] = serde_json::json!(active_idx);
                                    body["capture_ok"] = serde_json::json!(true);
                                    body["capture_error"] = serde_json::json!("");
                                    true
                                } else {
                                    false
                                }
                            } else {
                                // Normal polling path: every chunk is a keyframe so dropped frames between polls never smear.
                                let encoded = crate::video_enc::encode_frame_chunk(vc, enc_name, &rgb, ow, oh, br).map(|c| (c, true));
                                if let Some((chunk, is_key)) = encoded {
                                    if hash != last_hash {
                                        last_change = Instant::now();
                                    }
                                    last_hash = hash;
                                    prev_rgb.clear();
                                    prev_rgb.extend_from_slice(&rgb);
                                    prev_dims = (ow, oh);
                                    tile_streak = 0;
                                    body["video_chunk_b64"] = serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&chunk));
                                    body["video_codec"] = serde_json::json!(vc.as_str());
                                    body["video_keyframe"] = serde_json::json!(is_key);
                                    body["hw_encoder"] = serde_json::json!(enc_name);
                                    body["width"] = serde_json::json!(w);
                                    body["height"] = serde_json::json!(h);
                                    body["out_width"] = serde_json::json!(ow);
                                    body["out_height"] = serde_json::json!(oh);
                                    body["active_monitor"] = serde_json::json!(active_idx);
                                    body["monitors"] = serde_json::json!(disps.iter().enumerate().map(|(i, &(_, b))| {
                                        serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                    }).collect::<Vec<_>>());
                                    body["capture_ok"] = serde_json::json!(true);
                                    body["capture_error"] = serde_json::json!("");
                                    send_now = true;
                                    true
                                } else {
                                    false
                                }
                            }
                        } else {
                            false
                        };
                        let can_tile = !sent_video && hash != last_hash && prev_dims == (ow, oh) && tile_streak < 25;
                        let sent_tiles = if can_tile {
                            if let Some(tiles) = encode_dirty_tiles(&prev_rgb, &rgb, ow, oh, q) {
                                last_change = Instant::now();
                                last_hash = hash;
                                prev_rgb.clear();
                                prev_rgb.extend_from_slice(&rgb);
                                tile_streak += 1;
                                body["tiles"] = serde_json::json!(tiles);
                                body["width"] = serde_json::json!(w);
                                body["height"] = serde_json::json!(h);
                                body["out_width"] = serde_json::json!(ow);
                                body["out_height"] = serde_json::json!(oh);
                                body["active_monitor"] = serde_json::json!(active_idx);
                                body["monitors"] = serde_json::json!(disps.iter().enumerate().map(|(i, &(_, b))| {
                                    serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                }).collect::<Vec<_>>());
                                body["capture_ok"] = serde_json::json!(true);
                                body["capture_error"] = serde_json::json!("");
                                send_now = true;
                                true
                            } else {
                                false
                            }
                        } else {
                            false
                        };
                        if !sent_video && !sent_tiles {
                            let mut out = Vec::with_capacity(131072);
                            if ow <= u16::MAX as usize && oh <= u16::MAX as usize
                                && Encoder::new(&mut out, q).encode(&rgb, ow as u16, oh as u16, ColorType::Rgb).is_ok()
                            {
                                if hash != last_hash {
                                    last_change = Instant::now();
                                }
                                last_hash = hash;
                                prev_rgb.clear();
                                prev_rgb.extend_from_slice(&rgb);
                                prev_dims = (ow, oh);
                                tile_streak = 0;
                                body["frame_b64"] = serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&out));
                                body["width"] = serde_json::json!(w);
                                body["height"] = serde_json::json!(h);
                                body["out_width"] = serde_json::json!(ow);
                                body["out_height"] = serde_json::json!(oh);
                                body["active_monitor"] = serde_json::json!(active_idx);
                                body["monitors"] = serde_json::json!(disps.iter().enumerate().map(|(i, &(_, b))| {
                                    serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                }).collect::<Vec<_>>());
                                body["capture_ok"] = serde_json::json!(true);
                                body["capture_error"] = serde_json::json!("");
                                send_now = true;
                            }
                        }
                    }
                }
                None => match capture_jpeg_fallback() {
                    Some((w, h, jpg)) => {
                        let hash = frame_hash(&jpg);
                        if hash != last_hash || last_post.elapsed() > Duration::from_secs(5) {
                            if hash != last_hash {
                                last_change = Instant::now();
                            }
                            last_hash = hash;
                            body["frame_b64"] = serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&jpg));
                            body["width"] = serde_json::json!(w);
                            body["height"] = serde_json::json!(h);
                            body["capture_ok"] = serde_json::json!(true);
                            body["capture_error"] = serde_json::json!("");
                            send_now = true;
                        }
                    }
                    None => {
                        body["capture_ok"] = serde_json::json!(false);
                        body["capture_error"] = serde_json::json!("the screen could not be captured");
                    }
                },
            }
            if last_clip_check.elapsed() > Duration::from_millis(1500) {
                last_clip_check = Instant::now();
                if let Some(txt) = get_clipboard() {
                    if let Ok(mut c) = last_clip.lock() {
                        if !txt.is_empty() && *c != txt {
                            *c = txt.clone();
                            body["clipboard"] = serde_json::json!(txt);
                            send_now = true;
                        }
                    }
                }
            }
            if send_now {
                fps_frames = fps_frames.saturating_add(1);
                let win_sec = fps_win_start.elapsed().as_secs_f32();
                if win_sec >= 1.5 {
                    measured_fps = (fps_frames as f32 / win_sec).min(60.0);
                    fps_frames = 0;
                    fps_win_start = Instant::now();
                }
                body["actual_fps"] = serde_json::json!((measured_fps * 10.0).round() / 10.0);
                last_post = Instant::now();
                match send(body) {
                    Some(p) if p.stop => break,
                    Some(_) => {}
                    None => thread::sleep(Duration::from_millis(500)),
                }
            }
            let busy = now_ms().saturating_sub(last_input_ms.load(Ordering::SeqCst)) < 3000 || last_change.elapsed() < Duration::from_secs(2);
            let tfps = RD_TARGET_FPS.load(Ordering::Relaxed).clamp(8, 60) as u64;
            let busy_ms = if hw_enc.is_some() { (1000 / tfps).max(16) } else { (1000 / tfps.min(30)).max(33) };
            let interval = Duration::from_millis(if busy { busy_ms } else { 250 });
            if let Some(rest) = interval.checked_sub(t0.elapsed()) {
                let (lk, cv) = &*input_wake;
                if let Ok(g) = lk.lock() {
                    let g = if *g == wake_seen {
                        match cv.wait_timeout(g, rest) {
                            Ok((g2, _)) => g2,
                            Err(e) => e.into_inner().0,
                        }
                    } else {
                        g
                    };
                    wake_seen = *g;
                }
            }
            // Input ends the wait early, but never makes more pictures than the chosen FPS.
            if let Some(rest) = Duration::from_millis(busy_ms).checked_sub(t0.elapsed()) {
                thread::sleep(rest);
            }
        }
        stop.store(true, Ordering::SeqCst);
        send(serde_json::json!({ "session_id": session_id, "status": "ended", "no_inputs": true }));
        let _ = input_thread.join();
    }

    extern "C" {
        #[link_name = "geteuid"]
        fn libc_geteuid() -> u32;
    }
}

#[cfg(target_os = "macos")]
pub use imp::{print_permission_check, run_rd_helper};

#[cfg(not(target_os = "macos"))]
pub fn print_permission_check() {
    println!();
}

/// Escape text for inclusion inside an AppleScript double-quoted string literal.
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub(crate) fn escape_applescript_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\r' => {}
            '\n' => out.push_str("\\n"),
            '\0' => {}
            c => out.push(c),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::escape_applescript_str;

    #[test]
    fn escape_applescript_str_handles_quotes_backslashes_and_newlines() {
        assert_eq!(escape_applescript_str("hello"), "hello");
        assert_eq!(escape_applescript_str(r#"say "hi""#), r#"say \"hi\""#);
        assert_eq!(escape_applescript_str("a\\b\r\nc\0"), r#"a\\b\nc"#);
    }
}
