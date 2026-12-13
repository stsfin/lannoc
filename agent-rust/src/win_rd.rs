//! Native Windows Remote Desktop helper (zero PowerShell, zero AMSI triggers).
//! Captures primary desktop via Win32 GDI BitBlt/GetDIBits, encodes JPEG with jpeg-encoder,
//! displays native Win32 MessageBoxW consent dialog when required, and relays frames/inputs
//! over outbound HTTPS to LAN NOC `/api/v56/rmm-agent/rd/agent-sync`.

#[cfg(windows)]
pub fn run_rd_helper(
    server: &str,
    token: &str,
    session_id: &str,
    operator: &str,
    reason: &str,
    require_consent: bool,
) {
    use base64::Engine as _;
    use jpeg_encoder::{ColorType, Encoder};
    use serde::Deserialize;
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use std::thread;
    use std::time::{Duration, Instant};

    #[repr(C)]
    struct BitmapInfoHeader {
        bi_size: u32,
        bi_width: i32,
        bi_height: i32,
        bi_planes: u16,
        bi_bit_count: u16,
        bi_compression: u32,
        bi_size_image: u32,
        bi_x_pels_per_meter: i32,
        bi_y_pels_per_meter: i32,
        bi_clr_used: u32,
        bi_clr_important: u32,
    }

    #[repr(C)]
    struct BitmapInfo {
        bmi_header: BitmapInfoHeader,
        bmi_colors: [u32; 3],
    }

    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(hwnd: isize, text: *const u16, caption: *const u16, utype: u32) -> i32;
        fn GetSystemMetrics(index: i32) -> i32;
        fn GetDC(hwnd: isize) -> isize;
        fn ReleaseDC(hwnd: isize, hdc: isize) -> i32;
        fn SetCursorPos(x: i32, y: i32) -> i32;
        fn mouse_event(flags: u32, dx: u32, dy: u32, data: u32, extra: usize);
        fn VkKeyScanW(ch: u16) -> i16;
        fn keybd_event(vk: u8, scan: u8, flags: u32, extra: usize);
        fn OpenInputDesktop(flags: u32, inherit: i32, desired_access: u32) -> isize;
        fn SetThreadDesktop(hdesk: isize) -> i32;
        fn CloseDesktop(hdesk: isize) -> i32;
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn LoadLibraryA(name: *const u8) -> isize;
        fn GetProcAddress(hmod: isize, proc: *const u8) -> isize;
    }

    #[link(name = "gdi32")]
    extern "system" {
        fn CreateCompatibleDC(hdc: isize) -> isize;
        fn CreateCompatibleBitmap(hdc: isize, w: i32, h: i32) -> isize;
        fn SelectObject(hdc: isize, obj: isize) -> isize;
        fn BitBlt(
            dst: isize, x: i32, y: i32, w: i32, h: i32,
            src: isize, sx: i32, sy: i32, rop: u32,
        ) -> i32;
        fn GetDIBits(
            hdc: isize, hbmp: isize, start: u32, lines: u32,
            bits: *mut u8, bmi: *mut BitmapInfo, usage: u32,
        ) -> i32;
        fn DeleteObject(obj: isize) -> i32;
        fn DeleteDC(hdc: isize) -> i32;
    }

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
    }

    fn capture_jpeg_frame() -> Option<(i32, i32, Vec<u8>)> {
        unsafe {
            // Attach to whichever desktop is currently active (Default, Winlogon lock screen, or UAC)
            let hdesk = OpenInputDesktop(0, 0, 0x02000000); // MAXIMUM_ALLOWED
            if hdesk != 0 {
                SetThreadDesktop(hdesk);
            }
            let w = GetSystemMetrics(0); // SM_CXSCREEN
            let h = GetSystemMetrics(1); // SM_CYSCREEN
            if w <= 0 || h <= 0 || w > 7680 || h > 4320 {
                if hdesk != 0 { CloseDesktop(hdesk); }
                return None;
            }
            let hdc_screen = GetDC(0);
            if hdc_screen == 0 {
                if hdesk != 0 { CloseDesktop(hdesk); }
                return None;
            }
            let hdc_mem = CreateCompatibleDC(hdc_screen);
            if hdc_mem == 0 {
                ReleaseDC(0, hdc_screen);
                if hdesk != 0 { CloseDesktop(hdesk); }
                return None;
            }
            let hbmp = CreateCompatibleBitmap(hdc_screen, w, h);
            if hbmp == 0 {
                DeleteDC(hdc_mem);
                ReleaseDC(0, hdc_screen);
                if hdesk != 0 { CloseDesktop(hdesk); }
                return None;
            }
            let old = SelectObject(hdc_mem, hbmp);
            // SRCCOPY (0x00CC0020) | CAPTUREBLT (0x40000000) to capture layered/DWM windows
            let blt_ok = BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, 0x00CC0020 | 0x40000000);
            // Win32 requirement: hbmp MUST be deselected from hdc_mem BEFORE calling GetDIBits
            SelectObject(hdc_mem, old);
            let mut rgb = vec![0u8; (w as usize) * (h as usize) * 3];
            let mut ok = false;
            if blt_ok != 0 {
                let mut bgra = vec![0u8; (w as usize) * (h as usize) * 4];
                let mut bmi = BitmapInfo {
                    bmi_header: BitmapInfoHeader {
                        bi_size: std::mem::size_of::<BitmapInfoHeader>() as u32,
                        bi_width: w,
                        bi_height: -h, // top-down DIB
                        bi_planes: 1,
                        bi_bit_count: 32,
                        bi_compression: 0, // BI_RGB
                        bi_size_image: 0,
                        bi_x_pels_per_meter: 0,
                        bi_y_pels_per_meter: 0,
                        bi_clr_used: 0,
                        bi_clr_important: 0,
                    },
                    bmi_colors: [0; 3],
                };
                let rows = GetDIBits(hdc_screen, hbmp, 0, h as u32, bgra.as_mut_ptr(), &mut bmi, 0);
                if rows > 0 {
                    for (dst, src) in rgb.chunks_exact_mut(3).zip(bgra.chunks_exact(4)) {
                        dst[0] = src[2]; // R
                        dst[1] = src[1]; // G
                        dst[2] = src[0]; // B
                    }
                    ok = true;
                }
            }
            DeleteObject(hbmp);
            DeleteDC(hdc_mem);
            ReleaseDC(0, hdc_screen);
            if hdesk != 0 { CloseDesktop(hdesk); }

            // If desktop is locked/minimized RDP, return a dark slate status frame so browser stays connected
            if !ok {
                for px in rgb.chunks_exact_mut(3) {
                    px[0] = 15;
                    px[1] = 23;
                    px[2] = 42;
                }
            }
            let mut out = Vec::with_capacity(65536);
            let encoder = Encoder::new(&mut out, 55);
            if encoder.encode(&rgb, w as u16, h as u16, ColorType::Rgb).is_ok() {
                Some((w, h, out))
            } else {
                None
            }
        }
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
        text: String,
    }

    #[derive(Debug, Deserialize)]
    struct RdSyncResp {
        #[serde(default)]
        stop: bool,
        #[serde(default)]
        inputs: Vec<RdInput>,
    }

    let client = match reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(12))
        .build()
    {
        Ok(c) => c,
        Err(_) => return,
    };
    let sync_url = format!("{}/api/v56/rmm-agent/rd/agent-sync", server.trim_end_matches('/'));
    let auth_hdr = format!("Bearer {}", token);

    if require_consent {
        let msg = to_wide(&format!(
            "LAN NOC Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
            operator, reason
        ));
        let cap = to_wide("LAN NOC Remote Access Confirmation");
        // MB_YESNO (0x04) | MB_ICONQUESTION (0x20) | MB_TOPMOST (0x40000) | MB_SETFOREGROUND (0x10000)
        let ans = unsafe { MessageBoxW(0, msg.as_ptr(), cap.as_ptr(), 0x04 | 0x20 | 0x40000 | 0x10000) };
        if ans != 6 {
            // IDYES = 6
            let _ = client
                .post(&sync_url)
                .header("Authorization", &auth_hdr)
                .json(&serde_json::json!({ "session_id": session_id, "status": "denied" }))
                .send();
            return;
        }
    }

    let _ = client
        .post(&sync_url)
        .header("Authorization", &auth_hdr)
        .json(&serde_json::json!({ "session_id": session_id, "status": "active" }))
        .send();

    let deadline = Instant::now() + Duration::from_secs(15 * 60);
    while Instant::now() < deadline {
        if let Some((w, h, jpg)) = capture_jpeg_frame() {
            let b64 = base64::engine::general_purpose::STANDARD.encode(&jpg);
            let resp = client
                .post(&sync_url)
                .header("Authorization", &auth_hdr)
                .json(&serde_json::json!({
                    "session_id": session_id,
                    "status": "active",
                    "width": w,
                    "height": h,
                    "frame_b64": b64,
                }))
                .send();
            let parsed: Option<RdSyncResp> = match resp {
                Ok(r) if r.status().is_success() => r.json().ok(),
                _ => None,
            };
            match parsed {
                Some(p) if !p.stop => {
                    for ev in p.inputs {
                        unsafe {
                            match ev.kind.as_str() {
                                "click" | "dblclick" => {
                                    SetCursorPos(ev.x, ev.y);
                                    mouse_event(0x02, 0, 0, 0, 0);
                                    mouse_event(0x04, 0, 0, 0, 0);
                                    if ev.kind == "dblclick" {
                                        thread::sleep(Duration::from_millis(60));
                                        mouse_event(0x02, 0, 0, 0, 0);
                                        mouse_event(0x04, 0, 0, 0, 0);
                                    }
                                }
                                "rclick" => {
                                    SetCursorPos(ev.x, ev.y);
                                    mouse_event(0x08, 0, 0, 0, 0);
                                    mouse_event(0x10, 0, 0, 0, 0);
                                }
                                "text" => {
                                    for ch in ev.text.encode_utf16() {
                                        let vk = VkKeyScanW(ch);
                                        if vk != -1 {
                                            let code = (vk & 0xFF) as u8;
                                            let shift = (vk & 0x0100) != 0;
                                            if shift { keybd_event(0x10, 0, 0, 0); }
                                            keybd_event(code, 0, 0, 0);
                                            keybd_event(code, 0, 0x02, 0);
                                            if shift { keybd_event(0x10, 0, 0x02, 0); }
                                        }
                                    }
                                }
                                "cad" => {
                                    // Trigger Windows Secure Attention Sequence via sas.dll!SendSAS(FALSE)
                                    let hmod = LoadLibraryA(b"sas.dll\0".as_ptr());
                                    if hmod != 0 {
                                        let proc = GetProcAddress(hmod, b"SendSAS\0".as_ptr());
                                        if proc != 0 {
                                            let send_sas: extern "system" fn(i32) = std::mem::transmute(proc);
                                            send_sas(0);
                                        }
                                    }
                                }
                                _ => {}
                            }
                        }
                    }
                }
                _ => break,
            }
        }
        thread::sleep(Duration::from_millis(350));
    }

    let _ = client
        .post(&sync_url)
        .header("Authorization", &auth_hdr)
        .json(&serde_json::json!({ "session_id": session_id, "status": "ended" }))
        .send();
}

#[cfg(not(windows))]
pub fn run_rd_helper(
    _server: &str,
    _token: &str,
    _session_id: &str,
    _operator: &str,
    _reason: &str,
    _require_consent: bool,
) {
    eprintln!("rd-helper is only supported on Windows");
}
