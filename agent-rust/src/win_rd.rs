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
                                "mousedown" => {
                                    SetCursorPos(ev.x, ev.y);
                                    let flag = match ev.btn {
                                        2 => 0x08, // MOUSEEVENTF_RIGHTDOWN
                                        1 => 0x20, // MOUSEEVENTF_MIDDLEDOWN
                                        _ => 0x02, // MOUSEEVENTF_LEFTDOWN
                                    };
                                    mouse_event(flag, 0, 0, 0, 0);
                                }
                                "mouseup" => {
                                    SetCursorPos(ev.x, ev.y);
                                    let flag = match ev.btn {
                                        2 => 0x10, // MOUSEEVENTF_RIGHTUP
                                        1 => 0x40, // MOUSEEVENTF_MIDDLEUP
                                        _ => 0x04, // MOUSEEVENTF_LEFTUP
                                    };
                                    mouse_event(flag, 0, 0, 0, 0);
                                }
                                "move" => {
                                    SetCursorPos(ev.x, ev.y);
                                }
                                "wheel" => {
                                    SetCursorPos(ev.x, ev.y);
                                    // MOUSEEVENTF_WHEEL = 0x0800
                                    mouse_event(0x0800, 0, 0, ev.delta as u32, 0);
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
                                "key" => {
                                    let vk_opt: Option<u8> = match ev.key.as_str() {
                                        "Enter" => Some(0x0D),
                                        "Backspace" => Some(0x08),
                                        "Tab" => Some(0x09),
                                        "Escape" => Some(0x1B),
                                        "Delete" => Some(0x2E),
                                        "ArrowLeft" => Some(0x25),
                                        "ArrowUp" => Some(0x26),
                                        "ArrowRight" => Some(0x27),
                                        "ArrowDown" => Some(0x28),
                                        "Home" => Some(0x24),
                                        "End" => Some(0x23),
                                        "PageUp" => Some(0x21),
                                        "PageDown" => Some(0x22),
                                        " " => Some(0x20),
                                        s if s.starts_with('F') && s.len() <= 3 => {
                                            s[1..].parse::<u8>().ok().filter(|n| (1..=12).contains(n)).map(|n| 0x6F + n)
                                        }
                                        s if s.len() == 1 => {
                                            let ch = s.encode_utf16().next().unwrap_or(0);
                                            let vk = VkKeyScanW(ch);
                                            if vk != -1 { Some((vk & 0xFF) as u8) } else { None }
                                        }
                                        _ => None,
                                    };
                                    if let Some(code) = vk_opt {
                                        if ev.ctrl { keybd_event(0x11, 0, 0, 0); }
                                        if ev.alt { keybd_event(0x12, 0, 0, 0); }
                                        if ev.shift { keybd_event(0x10, 0, 0, 0); }
                                        keybd_event(code, 0, 0, 0);
                                        keybd_event(code, 0, 0x02, 0);
                                        if ev.shift { keybd_event(0x10, 0, 0x02, 0); }
                                        if ev.alt { keybd_event(0x12, 0, 0x02, 0); }
                                        if ev.ctrl { keybd_event(0x11, 0, 0x02, 0); }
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

/// Launch `lannoc-agent.exe rd-helper ...` as NT AUTHORITY\SYSTEM inside the active interactive
/// Windows session (Console or RDP) so `OpenInputDesktop` can capture BOTH the unlocked desktop
/// AND the Windows Lock Screen / Login Screen (`Winlogon`) + UAC prompts + `SendSAS` (Ctrl+Alt+Del).
#[cfg(windows)]
pub fn spawn_rd_helper_in_active_session(args_tail: &str) -> Result<u32, String> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;

    #[repr(C)]
    struct WtsSessionInfoW {
        session_id: u32,
        win_station_name: *const u16,
        state: u32, // 0 = WTSActive
    }

    #[repr(C)]
    struct StartupInfoW {
        cb: u32,
        lp_reserved: *mut u16,
        lp_desktop: *mut u16,
        lp_title: *mut u16,
        dw_x: u32,
        dw_y: u32,
        dw_x_size: u32,
        dw_y_size: u32,
        dw_x_count_chars: u32,
        dw_y_count_chars: u32,
        dw_fill_attribute: u32,
        dw_flags: u32,
        w_show_window: u16,
        cb_reserved2: u16,
        lp_reserved2: *mut u8,
        h_std_input: isize,
        h_std_output: isize,
        h_std_error: isize,
    }

    #[repr(C)]
    struct ProcessInformation {
        h_process: isize,
        h_thread: isize,
        dw_process_id: u32,
        dw_thread_id: u32,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentProcess() -> isize;
        fn WTSGetActiveConsoleSessionId() -> u32;
        fn CloseHandle(h: isize) -> i32;
        fn GetLastError() -> u32;
    }

    #[link(name = "wtsapi32")]
    extern "system" {
        fn WTSEnumerateSessionsW(
            hserver: isize,
            reserved: u32,
            version: u32,
            pp_session_info: *mut *mut WtsSessionInfoW,
            p_count: *mut u32,
        ) -> i32;
        fn WTSFreeMemory(ptr: *mut std::ffi::c_void);
    }

    #[link(name = "advapi32")]
    extern "system" {
        fn OpenProcessToken(proc: isize, access: u32, out_tok: *mut isize) -> i32;
        fn DuplicateTokenEx(
            existing: isize,
            access: u32,
            attrs: *const std::ffi::c_void,
            imp_level: u32,
            tok_type: u32,
            new_tok: *mut isize,
        ) -> i32;
        fn SetTokenInformation(
            tok: isize,
            info_class: u32,
            info: *const std::ffi::c_void,
            len: u32,
        ) -> i32;
        fn CreateProcessAsUserW(
            token: isize,
            app_name: *const u16,
            cmd_line: *mut u16,
            proc_attrs: *const std::ffi::c_void,
            thread_attrs: *const std::ffi::c_void,
            inherit: i32,
            flags: u32,
            env: *const std::ffi::c_void,
            cur_dir: *const u16,
            si: *const StartupInfoW,
            pi: *mut ProcessInformation,
        ) -> i32;
    }

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
    }

    unsafe {
        // Find active RDP or Console session ID (prefer non-zero WTSActive session)
        let mut target_sess: u32 = 0xFFFF_FFFF;
        let mut p_info: *mut WtsSessionInfoW = std::ptr::null_mut();
        let mut count: u32 = 0;
        if WTSEnumerateSessionsW(0, 0, 1, &mut p_info, &mut count) != 0 && !p_info.is_null() {
            let slice = std::slice::from_raw_parts(p_info, count as usize);
            for s in slice {
                if s.state == 0 && s.session_id != 0 {
                    target_sess = s.session_id;
                    break;
                }
            }
            WTSFreeMemory(p_info as *mut std::ffi::c_void);
        }
        if target_sess == 0xFFFF_FFFF {
            target_sess = WTSGetActiveConsoleSessionId();
        }
        if target_sess == 0xFFFF_FFFF {
            return Err("No active Windows console or RDP session found".to_string());
        }

        let mut cur_tok: isize = 0;
        // TOKEN_ALL_ACCESS = 0xF01FF
        if OpenProcessToken(GetCurrentProcess(), 0x000F_01FF, &mut cur_tok) == 0 {
            return Err(format!("OpenProcessToken failed: {}", GetLastError()));
        }
        let mut dup_tok: isize = 0;
        // SecurityIdentification = 2, TokenPrimary = 1
        let dup_ok = DuplicateTokenEx(cur_tok, 0x000F_01FF, std::ptr::null(), 2, 1, &mut dup_tok);
        CloseHandle(cur_tok);
        if dup_ok == 0 {
            return Err(format!("DuplicateTokenEx failed: {}", GetLastError()));
        }
        // TokenSessionId = 12
        if SetTokenInformation(
            dup_tok,
            12,
            (&target_sess as *const u32) as *const std::ffi::c_void,
            std::mem::size_of::<u32>() as u32,
        ) == 0
        {
            let e = GetLastError();
            CloseHandle(dup_tok);
            return Err(format!("SetTokenInformation(TokenSessionId={target_sess}) failed: {e}"));
        }

        let exe = std::env::current_exe().map_err(|e| format!("current_exe: {e}"))?;
        let full_cmd = format!("\"{}\" {}", exe.display(), args_tail);
        let mut cmd_w = to_wide(&full_cmd);
        let mut desk_w = to_wide("winsta0\\default");
        let mut si: StartupInfoW = std::mem::zeroed();
        si.cb = std::mem::size_of::<StartupInfoW>() as u32;
        si.lp_desktop = desk_w.as_mut_ptr();
        let mut pi: ProcessInformation = std::mem::zeroed();
        // CREATE_NO_WINDOW = 0x08000000
        let ok = CreateProcessAsUserW(
            dup_tok,
            std::ptr::null(),
            cmd_w.as_mut_ptr(),
            std::ptr::null(),
            std::ptr::null(),
            0,
            0x0800_0000,
            std::ptr::null(),
            std::ptr::null(),
            &si,
            &mut pi,
        );
        CloseHandle(dup_tok);
        if ok == 0 {
            return Err(format!("CreateProcessAsUserW failed: {}", GetLastError()));
        }
        CloseHandle(pi.h_thread);
        CloseHandle(pi.h_process);
        Ok(target_sess)
    }
}

#[cfg(not(windows))]
pub fn spawn_rd_helper_in_active_session(_args_tail: &str) -> Result<u32, String> {
    Err("rd-spawn is only supported on Windows".to_string())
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
