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
    probe_file: Option<&str>,
) {
    use base64::Engine as _;
    use jpeg_encoder::{ColorType, Encoder};
    use serde::Deserialize;
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
    use std::sync::Arc;
    use std::thread;
    use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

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

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct KeybdInput {
        w_vk: u16,
        w_scan: u16,
        dw_flags: u32,
        time: u32,
        extra: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct MouseInput {
        dx: i32,
        dy: i32,
        mouse_data: u32,
        dw_flags: u32,
        time: u32,
        extra: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    union InputUnion {
        mi: MouseInput,
        ki: KeybdInput,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Rect {
        left: i32,
        top: i32,
        right: i32,
        bottom: i32,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Input {
        kind: u32,
        u: InputUnion,
    }

    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(hwnd: isize, text: *const u16, caption: *const u16, utype: u32) -> i32;
        fn ShowWindow(hwnd: isize, cmd: i32) -> i32;
        fn SetProcessDPIAware() -> i32;
        fn GetSystemMetrics(index: i32) -> i32;
        fn EnumDisplayMonitors(
            hdc: isize,
            lprc_clip: *const Rect,
            lpfn_enum: extern "system" fn(isize, isize, *const Rect, isize) -> i32,
            dw_data: isize,
        ) -> i32;
        fn GetDC(hwnd: isize) -> isize;
        fn ReleaseDC(hwnd: isize, hdc: isize) -> i32;
        fn SetCursorPos(x: i32, y: i32) -> i32;
        fn mouse_event(flags: u32, dx: u32, dy: u32, data: u32, extra: usize);
        fn VkKeyScanW(ch: u16) -> i16;
        fn keybd_event(vk: u8, scan: u8, flags: u32, extra: usize);
        fn SendInput(count: u32, inputs: *const Input, size: i32) -> u32;
        fn OpenInputDesktop(flags: u32, inherit: i32, desired_access: u32) -> isize;
        fn SetThreadDesktop(hdesk: isize) -> i32;
        fn CloseDesktop(hdesk: isize) -> i32;
        fn GetUserObjectInformationW(hobj: isize, index: i32, info: *mut u16, len: u32, needed: *mut u32) -> i32;
        fn OpenClipboard(hwnd: isize) -> i32;
        fn CloseClipboard() -> i32;
        fn EmptyClipboard() -> i32;
        fn SetClipboardData(format: u32, hmem: isize) -> isize;
        fn GetClipboardData(format: u32) -> isize;
        fn IsClipboardFormatAvailable(format: u32) -> i32;
        fn GetClipboardSequenceNumber() -> u32;
        fn BlockInput(f_block_it: i32) -> i32;
        fn PostMessageW(hwnd: isize, msg: u32, wparam: usize, lparam: isize) -> i32;
    }

    #[link(name = "advapi32")]
    extern "system" {
        fn GetUserNameW(buf: *mut u16, len: *mut u32) -> i32;
        fn RegGetValueW(
            hkey: isize,
            subkey: *const u16,
            value: *const u16,
            flags: u32,
            kind: *mut u32,
            data: *mut std::ffi::c_void,
            size: *mut u32,
        ) -> i32;
        fn RegSetKeyValueW(
            hkey: isize,
            subkey: *const u16,
            value: *const u16,
            kind: u32,
            data: *const std::ffi::c_void,
            size: u32,
        ) -> i32;
    }

    /// Lets services send Ctrl+Alt+Del: SoftwareSASGeneration 1 = services, 2 = Ease of Access apps,
    /// 3 = both. A value that already allows services is left alone. Only works as SYSTEM.
    fn allow_software_sas() {
        const HKLM: isize = 0x8000_0002u32 as i32 as isize;
        let key = to_wide("SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System");
        let name = to_wide("SoftwareSASGeneration");
        unsafe {
            let mut cur: u32 = 0;
            let mut size = 4u32;
            // RRF_RT_REG_DWORD = 0x10
            let found = RegGetValueW(HKLM, key.as_ptr(), name.as_ptr(), 0x10, std::ptr::null_mut(), (&mut cur as *mut u32).cast(), &mut size) == 0;
            if found && (cur & 1) == 1 {
                return;
            }
            let want: u32 = if found { cur | 1 } else { 1 };
            RegSetKeyValueW(HKLM, key.as_ptr(), name.as_ptr(), 4, (&want as *const u32).cast(), 4); // REG_DWORD
        }
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn GetConsoleWindow() -> isize;
        fn FreeConsole() -> i32;
        fn LoadLibraryA(name: *const u8) -> isize;
        fn FreeLibrary(hmod: isize) -> i32;
        fn GetProcAddress(hmod: isize, proc: *const u8) -> isize;
        fn GlobalAlloc(flags: u32, bytes: usize) -> isize;
        fn GlobalFree(hmem: isize) -> isize;
        fn GlobalLock(hmem: isize) -> *mut u16;
        fn GlobalUnlock(hmem: isize) -> i32;
        fn GlobalSize(hmem: isize) -> usize;
        fn GetLastError() -> u32;
        fn ProcessIdToSessionId(pid: u32, sess: *mut u32) -> i32;
        fn GetCurrentProcessId() -> u32;
        fn OpenEventW(access: u32, inherit: i32, name: *const u16) -> isize;
        fn SetEvent(h: isize) -> i32;
        fn CloseHandle(h: isize) -> i32;
        fn SetThreadExecutionState(flags: u32) -> u32;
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

    const CF_UNICODETEXT: u32 = 13;
    /// Whether the last screen capture worked; reported so the operator sees why the picture is blank.
    static CAPTURE_OK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);
    /// Which step of the last capture failed, with its Windows error code ("" when it worked).
    static CAPTURE_ERR: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());
    fn note_capture_err(step: &str) {
        let code = unsafe { GetLastError() };
        if let Ok(mut e) = CAPTURE_ERR.lock() {
            *e = if step.is_empty() { String::new() } else { format!("{step} (error {code})") };
        }
    }
    fn capture_err() -> String {
        CAPTURE_ERR.lock().map(|e| e.clone()).unwrap_or_default()
    }

    /// True when the helper runs as SYSTEM, the only account that can show the lock / sign-in screen.
    fn running_as_system() -> bool {
        let mut buf = [0u16; 64];
        let mut n = buf.len() as u32;
        // SAFETY: `buf` is valid for `buf.len()` u16 elements and `n` holds its capacity.
        if unsafe { GetUserNameW(buf.as_mut_ptr(), &mut n) } == 0 {
            return false;
        }
        let used = (n.saturating_sub(1) as usize).min(buf.len());
        let name = String::from_utf16_lossy(&buf[..used]);
        name.eq_ignore_ascii_case("SYSTEM")
    }

    /// Resolve a Windows system binary under `%SystemRoot%\System32` so SYSTEM processes never depend on PATH.
    fn system32_exe(rel: &str) -> String {
        let root = std::env::var("SystemRoot").unwrap_or_else(|_| r"C:\Windows".to_string());
        format!(r"{}\System32\{}", root.trim_end_matches('\\'), rel)
    }

    /// Picture quality the operator picked: 0 low, 1 balanced (default), 2 high, 3 full.
    static RD_QUALITY: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(1);
    static RD_CODEC: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(0); // 0=tiles/jpeg, 1=h264, 2=vp9, 3=vp8
    static RD_TARGET_FPS: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(30);
    static RD_PRIVACY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    static RD_CHAT_SPAWNED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

    fn ensure_win_chat_popup(chat_url: &str, auth_hdr: &str, sid: &str) {
        if RD_CHAT_SPAWNED.swap(true, Ordering::SeqCst) {
            return;
        }
        let u_esc = chat_url.replace('\'', "''");
        let a_esc = auth_hdr.replace('\'', "''");
        let s_esc = sid.replace('\'', "''");
        let ps = format!(
            r#"try {{ [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 }} catch {{}}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
# Own taskbar identity: without it Windows groups the window under powershell.exe and shows the PowerShell icon.
try {{
    Add-Type -Namespace Z9Chat -Name Shell -MemberDefinition '[System.Runtime.InteropServices.DllImport("shell32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] public static extern int SetCurrentProcessExplicitAppUserModelID(string appId);'
    [void][Z9Chat.Shell]::SetCurrentProcessExplicitAppUserModelID('Z9ControlCenter.LiveSupportChat')
}} catch {{}}
$chatUrl = '{u_esc}'
$authHdr = '{a_esc}'
$sid = '{s_esc}'
$script:lastSeq = 0
$script:userLabel = $env:USERNAME
try {{
    $cu = (Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue).UserName
    if ($cu) {{ $script:userLabel = ($cu -split '\\')[-1] }}
}} catch {{}}
$f = New-Object System.Windows.Forms.Form
$f.Text = 'Z9 Control Center - Live Support Chat'
try {{
    if ($env:Z9_RD_UI_B64) {{
        $uiObj = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:Z9_RD_UI_B64)) | ConvertFrom-Json
        if ($uiObj.chat_title) {{ $f.Text = [string]$uiObj.chat_title }}
    }}
}} catch {{}}
$icoPath = 'C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico'
try {{ $reg = Get-ItemProperty 'HKLM:\SOFTWARE\LAN-NOC\Agent' -ErrorAction Stop; if ($reg.IconPath) {{ $icoPath = $reg.IconPath }} }} catch {{}}
try {{ if (Test-Path $icoPath) {{ $f.Icon = New-Object System.Drawing.Icon($icoPath) }} }} catch {{}}
$f.Size = New-Object System.Drawing.Size(348, 390)
$f.FormBorderStyle = 'FixedToolWindow'
$f.StartPosition = 'Manual'
$f.TopMost = $true
$f.BackColor = [System.Drawing.Color]::FromArgb(15, 23, 42)
$f.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$f.Location = New-Object System.Drawing.Point(($wa.Right - 362), ($wa.Bottom - 404))
$log = New-Object System.Windows.Forms.TextBox
$log.Multiline = $true; $log.ReadOnly = $true; $log.ScrollBars = 'Vertical'
$log.BackColor = [System.Drawing.Color]::FromArgb(30, 41, 59)
$log.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$log.Font = New-Object System.Drawing.Font('Segoe UI', 9.5)
$log.Location = New-Object System.Drawing.Point(10, 10); $log.Size = New-Object System.Drawing.Size(312, 286)
$inp = New-Object System.Windows.Forms.TextBox
$inp.BackColor = [System.Drawing.Color]::FromArgb(30, 41, 59)
$inp.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$inp.Location = New-Object System.Drawing.Point(10, 306); $inp.Size = New-Object System.Drawing.Size(236, 26)
$btn = New-Object System.Windows.Forms.Button
$btn.Text = 'Send'; $btn.FlatStyle = 'Flat'
$btn.BackColor = [System.Drawing.Color]::FromArgb(56, 189, 248)
$btn.ForeColor = [System.Drawing.Color]::FromArgb(15, 23, 42)
$btn.Location = New-Object System.Drawing.Point(252, 305); $btn.Size = New-Object System.Drawing.Size(70, 26)
$f.Controls.AddRange(@($log, $inp, $btn))
$pollMsgs = {{
    try {{
        $res = Invoke-RestMethod -Uri "$($chatUrl)?session_id=$($sid)&since=$($script:lastSeq)" -Headers @{{ Authorization=$authHdr }} -TimeoutSec 5
        if ($res.stop) {{ $tm.Stop(); $f.Close(); return }}
        foreach ($m in @($res.messages)) {{
            $who = if ($m.sender -eq 'tech') {{ "[IT] $($m.author)" }} else {{ "[You] $($m.author)" }}
            $log.AppendText("$who`: $($m.text)`r`n")
            if ([int]$m.seq -gt $script:lastSeq) {{ $script:lastSeq = [int]$m.seq }}
        }}
    }} catch {{}}
}}
$sendMsg = {{
    $txt = $inp.Text.Trim()
    if (-not $txt) {{ return }}
    $inp.Text = ''
    try {{
        $b = [System.Text.Encoding]::UTF8.GetBytes((@{{ session_id=$sid; author=$script:userLabel; text=$txt }} | ConvertTo-Json -Compress))
        Invoke-RestMethod -Uri $chatUrl -Method Post -Headers @{{ Authorization=$authHdr }} -ContentType 'application/json; charset=utf-8' -Body $b -TimeoutSec 8 | Out-Null
        & $pollMsgs
    }} catch {{
        $log.AppendText("[Error] Failed to send message.`r`n")
    }}
}}
$btn.Add_Click($sendMsg)
$inp.Add_KeyDown({{ if ($_.KeyCode -eq 'Enter') {{ $_.SuppressKeyPress = $true; & $sendMsg }} }})
$tm = New-Object System.Windows.Forms.Timer; $tm.Interval = 1500
$tm.Add_Tick($pollMsgs)
$f.Add_Shown({{ & $pollMsgs; $f.Activate(); $inp.Focus() }})
$tm.Start()
[void]$f.ShowDialog()
$tm.Stop()
"#
        );
        // UTF-16LE Base64 for -EncodedCommand (immune to Windows CreateProcess quoting quirks).
        // Must use CREATE_NO_WINDOW (0x0800_0000), NOT DETACHED_PROCESS (0x0000_0008): combining
        // DETACHED_PROCESS with powershell.exe -WindowStyle Hidden causes ShowDialog() to exit silently.
        let utf16_bytes: Vec<u8> = ps.encode_utf16().flat_map(|u| u.to_le_bytes()).collect();
        let encoded = base64::engine::general_purpose::STANDARD.encode(&utf16_bytes);
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        let ps_exe = system32_exe(r"WindowsPowerShell\v1.0\powershell.exe");
        match std::process::Command::new(&ps_exe)
            .args(["-NoProfile", "-STA", "-WindowStyle", "Hidden", "-EncodedCommand", &encoded])
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
        {
            Ok(mut child) => {
                // Reset RD_CHAT_SPAWNED when the user closes the chat window so a subsequent
                // technician message can reopen it cleanly.
                let _ = thread::spawn(move || {
                    let _ = child.wait();
                    RD_CHAT_SPAWNED.store(false, Ordering::SeqCst);
                });
            }
            Err(_) => {
                RD_CHAT_SPAWNED.store(false, Ordering::SeqCst);
            }
        }
    }

    fn set_privacy_curtain(enable: bool) {
        RD_PRIVACY.store(enable, Ordering::Relaxed);
        unsafe {
            let _ = BlockInput(if enable { 1 } else { 0 });
            // HWND_BROADCAST = 0xFFFF, WM_SYSCOMMAND = 0x0112, SC_MONITORPOWER = 0xF170 (2=off, -1=on)
            let _ = PostMessageW(0xFFFF, 0x0112, 0xF170, if enable { 2 } else { -1 });
        }
    }

    /// (largest width sent, JPEG quality) for the current quality level. 0 = native resolution.
    fn quality_profile() -> (i32, u8) {
        match RD_QUALITY.load(Ordering::Relaxed) {
            0 => (1366, 55),
            2 => (2560, 85),
            3 => (0, 92),
            _ => (1920, 75),
        }
    }

    fn to_wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
    }

    fn now_ms() -> u64 {
        SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
    }

    /// True when this helper's Windows session is no longer active while another one is. Signing in on the
    /// console's sign-in screen does that: Windows starts a new session for the user and moves the screen to it,
    /// and a helper left in the old session only ever sees its Winlogon desktop.
    fn session_moved() -> bool {
        #[repr(C)]
        struct WtsInfo {
            session_id: u32,
            win_station_name: *const u16,
            state: u32,
        }
        #[link(name = "wtsapi32")]
        extern "system" {
            fn WTSEnumerateSessionsW(h: isize, r: u32, v: u32, pp: *mut *mut WtsInfo, count: *mut u32) -> i32;
            fn WTSFreeMemory(ptr: *mut std::ffi::c_void);
        }
        unsafe {
            let mut own = 0u32;
            if ProcessIdToSessionId(GetCurrentProcessId(), &mut own) == 0 {
                return false;
            }
            let mut p: *mut WtsInfo = std::ptr::null_mut();
            let mut n = 0u32;
            if WTSEnumerateSessionsW(0, 0, 1, &mut p, &mut n) == 0 || p.is_null() {
                return false;
            }
            let list = std::slice::from_raw_parts(p, n as usize);
            let own_active = list.iter().any(|x| x.session_id == own && x.state == 0);
            let other_active = list.iter().any(|x| x.session_id != own && x.session_id != 0 && x.state == 0);
            WTSFreeMemory(p as *mut std::ffi::c_void);
            !own_active && other_active
        }
    }

    /// Attach the calling thread to whichever desktop has input (Default, Winlogon lock screen, UAC).
    /// Returns "" or the step that failed.
    fn attach_input_desktop() -> &'static str {
        unsafe {
            let hdesk = OpenInputDesktop(0, 0, 0x02000000); // MAXIMUM_ALLOWED
            if hdesk == 0 {
                return "OpenInputDesktop";
            }
            let ok = SetThreadDesktop(hdesk);
            CloseDesktop(hdesk);
            if ok == 0 {
                return "SetThreadDesktop";
            }
            ""
        }
    }

    /// Name of the desktop that has input: "Default" when a user is signed in and unlocked,
    /// "Winlogon" on the lock / sign-in screen, "" if it cannot be read.
    fn input_desktop_name() -> String {
        unsafe {
            let hdesk = OpenInputDesktop(0, 0, 0x0001); // DESKTOP_READOBJECTS
            if hdesk == 0 {
                return String::new();
            }
            let mut buf = [0u16; 64];
            let mut needed = 0u32;
            let ok = GetUserObjectInformationW(hdesk, 2, buf.as_mut_ptr(), (buf.len() * 2) as u32, &mut needed); // UOI_NAME
            CloseDesktop(hdesk);
            if ok == 0 {
                return String::new();
            }
            let n = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
            String::from_utf16_lossy(&buf[..n])
        }
    }

    static RD_MONITOR: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    static RD_MON_ORIGIN: std::sync::Mutex<(i32, i32)> = std::sync::Mutex::new((0, 0));

    extern "system" fn enum_mon_cb(_hmon: isize, _hdc: isize, rect: *const Rect, data: isize) -> i32 {
        if !rect.is_null() && data != 0 {
            unsafe {
                let r = *rect;
                let w = r.right - r.left;
                let h = r.bottom - r.top;
                if w > 0 && h > 0 {
                    let list = &mut *(data as *mut Vec<(i32, i32, i32, i32)>);
                    list.push((r.left, r.top, w, h));
                }
            }
        }
        1
    }

    fn list_monitors() -> Vec<(i32, i32, i32, i32)> {
        let mut mons: Vec<(i32, i32, i32, i32)> = Vec::new();
        unsafe {
            EnumDisplayMonitors(0, std::ptr::null(), enum_mon_cb, &mut mons as *mut _ as isize);
        }
        if mons.is_empty() {
            let w = unsafe { GetSystemMetrics(0) };
            let h = unsafe { GetSystemMetrics(1) };
            if w > 0 && h > 0 {
                mons.push((0, 0, w, h));
            }
        } else {
            // Primary monitor (origin 0,0) first, then left-to-right, top-to-bottom.
            mons.sort_by_key(|&(x, y, _, _)| (if x == 0 && y == 0 { 0 } else { 1 }, x, y));
        }
        mons
    }

    /// Screen as RGB, shrunk by a whole-number factor when wider than the quality level allows. Returns (screen w, screen h, out w, out h, rgb, active_idx, monitors).
    fn capture_rgb() -> Option<(i32, i32, i32, i32, Vec<u8>, usize, Vec<(i32, i32, i32, i32)>)> {
        unsafe {
            let attach = attach_input_desktop();
            if !attach.is_empty() {
                note_capture_err(attach);
            }
            let mons = list_monitors();
            if mons.is_empty() {
                note_capture_err("no monitors");
                CAPTURE_OK.store(false, Ordering::Relaxed);
                return None;
            }
            let req_idx = RD_MONITOR.load(Ordering::Relaxed);
            let active_idx = if req_idx < mons.len() { req_idx } else { 0 };
            let (mx, my, w, h) = mons[active_idx];
            if let Ok(mut o) = RD_MON_ORIGIN.lock() {
                *o = (mx, my);
            }
            if w <= 0 || h <= 0 || w > 7680 || h > 4320 {
                note_capture_err(&format!("screen size {w}x{h}"));
                CAPTURE_OK.store(false, Ordering::Relaxed);
                return None;
            }
            let hdc_screen = GetDC(0);
            if hdc_screen == 0 {
                note_capture_err("GetDC");
                CAPTURE_OK.store(false, Ordering::Relaxed);
                return None;
            }
            let hdc_mem = CreateCompatibleDC(hdc_screen);
            if hdc_mem == 0 {
                ReleaseDC(0, hdc_screen);
                return None;
            }
            let hbmp = CreateCompatibleBitmap(hdc_screen, w, h);
            if hbmp == 0 {
                DeleteDC(hdc_mem);
                ReleaseDC(0, hdc_screen);
                return None;
            }
            let old = SelectObject(hdc_mem, hbmp);
            // SRCCOPY | CAPTUREBLT to capture layered/DWM windows at monitor origin (mx, my)
            let blt_ok = BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, mx, my, 0x00CC0020 | 0x40000000);
            let mut step = if blt_ok == 0 { "BitBlt" } else { "" };
            if blt_ok == 0 {
                note_capture_err(&format!("{}BitBlt", if attach.is_empty() { String::new() } else { format!("{attach} failed, then ") }));
            }
            // hbmp must be deselected from hdc_mem before GetDIBits
            SelectObject(hdc_mem, old);
            let (max_w, _) = quality_profile();
            // Whole-number shrink factor keeps text sharper than an arbitrary resize.
            let scale = if max_w > 0 && w > max_w { (w + max_w - 1) / max_w } else { 1 };
            let (ow, oh) = (w / scale, h / scale);
            if ow <= 0 || oh <= 0 {
                DeleteObject(hbmp);
                DeleteDC(hdc_mem);
                ReleaseDC(0, hdc_screen);
                note_capture_err("scaled size 0");
                CAPTURE_OK.store(false, Ordering::Relaxed);
                return None;
            }
            let mut rgb = vec![0u8; (ow as usize) * (oh as usize) * 3];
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
                        bi_compression: 0,
                        bi_size_image: 0,
                        bi_x_pels_per_meter: 0,
                        bi_y_pels_per_meter: 0,
                        bi_clr_used: 0,
                        bi_clr_important: 0,
                    },
                    bmi_colors: [0; 3],
                };
                let rows = GetDIBits(hdc_screen, hbmp, 0, h as u32, bgra.as_mut_ptr(), &mut bmi, 0);
                if rows <= 0 {
                    step = "GetDIBits";
                    note_capture_err("GetDIBits");
                }
                if rows > 0 {
                    if scale == 1 {
                        for (dst, src) in rgb.chunks_exact_mut(3).zip(bgra.chunks_exact(4)) {
                            dst[0] = src[2];
                            dst[1] = src[1];
                            dst[2] = src[0];
                        }
                    } else {
                        let stride = (w as usize) * 4;
                        let f = scale as usize;
                        let n = (f * f) as u32;
                        for oy in 0..(oh as usize) {
                            for ox in 0..(ow as usize) {
                                let mut acc = [0u32; 3];
                                for dy in 0..f {
                                    let row = (oy * f + dy) * stride + ox * f * 4;
                                    for dx in 0..f {
                                        let px = row + dx * 4;
                                        acc[0] += bgra[px] as u32;
                                        acc[1] += bgra[px + 1] as u32;
                                        acc[2] += bgra[px + 2] as u32;
                                    }
                                }
                                let o = (oy * (ow as usize) + ox) * 3;
                                rgb[o] = (acc[2] / n) as u8;
                                rgb[o + 1] = (acc[1] / n) as u8;
                                rgb[o + 2] = (acc[0] / n) as u8;
                            }
                        }
                    }
                    ok = true;
                }
            }
            DeleteObject(hbmp);
            DeleteDC(hdc_mem);
            ReleaseDC(0, hdc_screen);
            CAPTURE_OK.store(ok, Ordering::Relaxed);
            if ok && attach.is_empty() {
                note_capture_err("");
            }
            let _ = step;
            if !ok {
                // Locked / minimized RDP: dark slate frame so the browser stays connected
                for px in rgb.chunks_exact_mut(3) {
                    px[0] = 15;
                    px[1] = 23;
                    px[2] = 42;
                }
            }
            Some((w, h, ow, oh, rgb, active_idx, mons))
        }
    }

    fn frame_hash(buf: &[u8]) -> u64 {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        let mut chunks = buf.chunks_exact(8);
        for c in &mut chunks {
            h = (h ^ u64::from_le_bytes([c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]])).wrapping_mul(0x0100_0000_01b3);
        }
        for b in chunks.remainder() {
            h = (h ^ *b as u64).wrapping_mul(0x0100_0000_01b3);
        }
        h
    }

    fn send_inputs(list: &[Input]) {
        if !list.is_empty() {
            unsafe { SendInput(list.len() as u32, list.as_ptr(), std::mem::size_of::<Input>() as i32); }
        }
    }

    fn key_input(vk: u16, scan: u16, flags: u32) -> Input {
        Input { kind: 1, u: InputUnion { ki: KeybdInput { w_vk: vk, w_scan: scan, dw_flags: flags, time: 0, extra: 0 } } }
    }

    /// Type text as Unicode key events: independent of the remote keyboard layout.
    fn type_text(text: &str) {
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

    fn set_clipboard(text: &str) -> bool {
        let wide: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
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

    fn get_clipboard() -> Option<String> {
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
        #[serde(default)]
        enabled: bool,
        #[serde(default)]
        wts_session_id: u32,
    }

    #[derive(Debug, Deserialize)]
    struct RdSyncResp {
        #[serde(default)]
        stop: bool,
        #[serde(default)]
        inputs: Vec<RdInput>,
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
                let vk = unsafe { VkKeyScanW(ch) };
                if vk != -1 { Some(((vk & 0xFF) as u8, false)) } else { None }
            }
            _ => None,
        };
        let Some((code, ext)) = vk_opt else { return };
        let ef = if ext { 0x01 } else { 0 };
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

    fn apply_input(ev: &RdInput, clip_seen: &AtomicU32) {
        let (ox, oy) = RD_MON_ORIGIN.lock().map(|g| *g).unwrap_or((0, 0));
        let (ax, ay) = (ox + ev.x, oy + ev.y);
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
                            // SAFETY: sas.dll!SendSAS has signature `VOID WINAPI SendSAS(BOOL AsUser)`.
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

    unsafe {
        // The helper is a console program: when it is started in the user's session (scheduled-task
        // fallback) a terminal window appears, and closing it would end the session. Detach from it.
        let con = GetConsoleWindow();
        if con != 0 {
            ShowWindow(con, 0); // SW_HIDE
            FreeConsole();
        }
        // Without this, Windows gives a scaled-down picture of screens set to 125 % / 150 % scaling.
        let u32dll = LoadLibraryA(b"user32.dll\0".as_ptr());
        let set_ctx = if u32dll != 0 { GetProcAddress(u32dll, b"SetProcessDpiAwarenessContext\0".as_ptr()) } else { 0 };
        let mut aware = false;
        if set_ctx != 0 {
            let f: extern "system" fn(isize) -> i32 = std::mem::transmute(set_ctx);
            aware = f(-4) != 0; // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        }
        if !aware {
            SetProcessDPIAware();
        }
    }

    let client = match crate::tls_pin::server_client_builder()
        .timeout(Duration::from_secs(15))
        .build()
    {
        Ok(c) => c,
        Err(_) => return,
    };
    let sync_url = format!("{}/api/v56/rmm-agent/rd/agent-sync", server.trim_end_matches('/'));
    let auth_hdr = format!("Bearer {}", token);

    // Diagnostics: capture for 60 s without any server, and log each attempt to a file.
    if let Some(path) = probe_file {
        use std::io::Write as _;
        let mut f = match std::fs::OpenOptions::new().create(true).append(true).open(path) {
            Ok(f) => f,
            Err(_) => return,
        };
        let mut sess = 0u32;
        unsafe { ProcessIdToSessionId(GetCurrentProcessId(), &mut sess) };
        let _ = writeln!(f, "probe: session {sess}, as SYSTEM {}", running_as_system());
        for _ in 0..60 {
            let t = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() % 86400).unwrap_or(0);
            let line = match capture_rgb() {
                Some((w, h, _, _, rgb, _, _)) => {
                    let n = (rgb.len() / 3).max(1) as u64;
                    let sum: u64 = rgb.iter().map(|&b| b as u64).sum();
                    format!("{w}x{h} ok={} avg={} err='{}'", CAPTURE_OK.load(Ordering::Relaxed), sum / (n * 3), capture_err())
                }
                None => format!("no frame err='{}'", capture_err()),
            };
            let _ = writeln!(f, "{:02}:{:02}:{:02} desktop={} {line}", t / 3600, t / 60 % 60, t % 60, input_desktop_name());
            let _ = f.flush();
            thread::sleep(Duration::from_secs(1));
        }
        return;
    }

    if require_consent {
        // On the lock / sign-in screen the consent box would open on the hidden user desktop and wait
        // forever. Showing it on the lock screen would let anyone at the machine approve, so report it.
        let desk = input_desktop_name();
        if !desk.is_empty() && !desk.eq_ignore_ascii_case("default") {
            let _ = client
                .post(&sync_url)
                .header("Authorization", &auth_hdr)
                .json(&serde_json::json!({ "session_id": session_id, "status": "locked" }))
                .send();
            return;
        }
        let ui_val: Option<serde_json::Value> = std::env::var("Z9_RD_UI_B64").ok()
            .and_then(|b| base64::engine::general_purpose::STANDARD.decode(b.trim()).ok())
            .and_then(|bytes| serde_json::from_slice(&bytes).ok());
        let ui_get = |k: &str, fb: &str| -> String {
            ui_val.as_ref().and_then(|v| v.get(k)).and_then(|s| s.as_str()).filter(|s| !s.is_empty()).unwrap_or(fb).to_string()
        };
        let default_body = format!(
            "Z9 Control Center Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
            operator, reason
        );
        let msg = to_wide(&ui_get("consent_body", &default_body));
        let cap = to_wide(&ui_get("consent_title", "Z9 Control Center Remote Access Confirmation"));
        // MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND
        // On its own thread: a thread that has owned a window can never switch desktops again, and the
        // capture thread must be able to follow the screen to the lock screen after the user approves.
        let ans = thread::spawn(move || unsafe { MessageBoxW(0, msg.as_ptr(), cap.as_ptr(), 0x04 | 0x20 | 0x40000 | 0x10000) })
            .join()
            .unwrap_or(0);
        if ans != 6 {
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
        .json(&serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true }))
        .send();

    let stop = Arc::new(AtomicBool::new(false));
    let last_input_ms = Arc::new(AtomicU64::new(0));
    let input_wake = Arc::new((std::sync::Mutex::new(0u64), std::sync::Condvar::new()));
    // Clipboard changes made by the remote user are sent to the operator; the text on the clipboard
    // before the session started, and text the operator pasted, are not.
    let clip_seen = Arc::new(AtomicU32::new(unsafe { GetClipboardSequenceNumber() }));
    let rtc_peer: Arc<std::sync::Mutex<Option<crate::rd_webrtc::RdWebRtcPeer>>> = Arc::new(std::sync::Mutex::new(None));

    // Input thread: long-polls the server so clicks and keys are applied at once, not after the next frame.
    let input_thread = {
        let (client, url, auth, sid) = (client.clone(), sync_url.clone(), auth_hdr.clone(), session_id.to_string());
        let (stop, last_input_ms, clip_seen, rtc_peer_in, input_wake_in) = (
            stop.clone(), last_input_ms.clone(), clip_seen.clone(), rtc_peer.clone(), input_wake.clone(),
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
                        if !p.inputs.is_empty() {
                            let _ = attach_input_desktop();
                            let chat_url = url.replace("/rd/agent-sync", "/rd/agent-chat");
                            let rtc_url = url.replace("/rd/agent-sync", "/rd/rtc/agent-signal");
                            for ev in &p.inputs {
                                if ev.kind == "chat" {
                                    ensure_win_chat_popup(&chat_url, &auth, &sid);
                                } else if ev.kind == "rtc_offer" {
                                    let peer = crate::rd_webrtc::RdWebRtcPeer::start(rtc_url.clone(), auth.clone(), sid.clone(), ev.sdp.clone());
                                    if let Ok(mut g) = rtc_peer_in.lock() {
                                        *g = Some(peer);
                                    }
                                } else {
                                    apply_input(ev, &clip_seen);
                                }
                            }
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

    // A screen the power settings switched off gives black frames until someone moves the mouse:
    // switch it on now and keep it on while the session runs (cleared when this process exits).
    // ES_CONTINUOUS | ES_DISPLAY_REQUIRED | ES_SYSTEM_REQUIRED
    unsafe {
        SetThreadExecutionState(0x8000_0000 | 0x2 | 0x1);
        mouse_event(0x0001, 1, 0, 0, 0); // MOUSEEVENTF_MOVE, one pixel and back
        mouse_event(0x0001, (-1i32) as u32, 0, 0, 0);
    }

    // Frame loop: only changed frames are encoded and sent. About 8 fps while the operator is
    // working or the screen changes, about 3 fps when idle; the upload time paces it on slow links.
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

    let as_system = running_as_system();
    let deadline = Instant::now() + Duration::from_secs(4 * 3600);
    let mut last_hash: u64 = 0;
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
    let mut last_session_check = Instant::now();
    let mut wake_seen: u64 = 0;
    let mut handed_over = false;
    while !stop.load(Ordering::SeqCst) && Instant::now() < deadline {
        let t0 = Instant::now();
        if last_session_check.elapsed() > Duration::from_secs(3) {
            last_session_check = Instant::now();
            if session_moved() {
                // Start a helper in the session that has the screen now, for the same remote desktop session (the
                // operator was already let in), and leave without ending it: the viewer just gets the new frames.
                let tail = format!(
                    "rd-helper --server {} --token {} --session-id {} --operator {} --reason {}",
                    quote_win_arg(server),
                    quote_win_arg(token),
                    quote_win_arg(session_id),
                    quote_win_arg(operator),
                    quote_win_arg(reason),
                );
                if spawn_rd_helper_in_active_session(&tail, None).is_ok() {
                    handed_over = true;
                    break;
                }
            }
        }
        let mut body = serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true });
        let mut send = last_post.elapsed() > Duration::from_secs(2); // heartbeat: also how a stop is noticed
        if let Some((w, h, ow, oh, rgb, active_idx, mons)) = capture_rgb() {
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
                        // Ordered WebRTC RTP track: delta frames are fine here, as long as none is skipped.
                        let frames = enc.encode_all(&rgb, ow as usize, oh as usize, target_fps, br);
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
                            true
                        } else {
                            false
                        }
                    } else {
                        // Normal polling path: every chunk is a keyframe so dropped frames between polls never smear.
                        let encoded = crate::video_enc::encode_frame_chunk(vc, enc_name, &rgb, ow as usize, oh as usize, br).map(|c| (c, true));
                        if let Some((chunk, is_key)) = encoded {
                            if hash != last_hash {
                                last_change = Instant::now();
                            }
                            last_hash = hash;
                            prev_rgb.clear();
                            prev_rgb.extend_from_slice(&rgb);
                            prev_dims = (ow as usize, oh as usize);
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
                            body["monitors"] = serde_json::json!(mons.iter().enumerate().map(|(i, &(mx, my, mw, mh))| {
                                serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                            }).collect::<Vec<_>>());
                            send = true;
                            true
                        } else {
                            false
                        }
                    }
                } else {
                    false
                };
                let can_tile = !sent_video && hash != last_hash && prev_dims == (ow as usize, oh as usize) && tile_streak < 25;
                let sent_tiles = if can_tile {
                    if let Some(tiles) = encode_dirty_tiles(&prev_rgb, &rgb, ow as usize, oh as usize, q) {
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
                        body["monitors"] = serde_json::json!(mons.iter().enumerate().map(|(i, &(mx, my, mw, mh))| {
                            serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                        }).collect::<Vec<_>>());
                        send = true;
                        true
                    } else {
                        false
                    }
                } else {
                    false
                };
                if !sent_video && !sent_tiles {
                    let mut out = Vec::with_capacity(131072);
                    if Encoder::new(&mut out, q).encode(&rgb, ow as u16, oh as u16, ColorType::Rgb).is_ok() {
                        if hash != last_hash {
                            last_change = Instant::now();
                        }
                        last_hash = hash;
                        prev_rgb.clear();
                        prev_rgb.extend_from_slice(&rgb);
                        prev_dims = (ow as usize, oh as usize);
                        tile_streak = 0;
                        body["frame_b64"] = serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&out));
                        body["width"] = serde_json::json!(w);
                        body["height"] = serde_json::json!(h);
                        body["out_width"] = serde_json::json!(ow);
                        body["out_height"] = serde_json::json!(oh);
                        body["active_monitor"] = serde_json::json!(active_idx);
                        body["monitors"] = serde_json::json!(mons.iter().enumerate().map(|(i, &(mx, my, mw, mh))| {
                            serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                        }).collect::<Vec<_>>());
                        send = true;
                    }
                }
            }
        }
        let seq = unsafe { GetClipboardSequenceNumber() };
        if seq != clip_seen.load(Ordering::SeqCst) {
            clip_seen.store(seq, Ordering::SeqCst);
            if let Some(txt) = get_clipboard() {
                if !txt.is_empty() {
                    body["clipboard"] = serde_json::json!(txt);
                    send = true;
                }
            }
        }
        if send {
            body["capture_ok"] = serde_json::json!(CAPTURE_OK.load(Ordering::Relaxed));
            body["capture_error"] = serde_json::json!(capture_err());
            body["desktop"] = serde_json::json!(input_desktop_name());
            body["as_system"] = serde_json::json!(as_system);
            body["privacy_curtain"] = serde_json::json!(RD_PRIVACY.load(Ordering::Relaxed));
            fps_frames = fps_frames.saturating_add(1);
            let win_sec = fps_win_start.elapsed().as_secs_f32();
            if win_sec >= 1.5 {
                measured_fps = (fps_frames as f32 / win_sec).min(60.0);
                fps_frames = 0;
                fps_win_start = Instant::now();
            }
            body["actual_fps"] = serde_json::json!((measured_fps * 10.0).round() / 10.0);
            let resp = client.post(&sync_url).header("Authorization", &auth_hdr).json(&body).send();
            last_post = Instant::now();
            match resp.ok().and_then(|r| r.json::<RdSyncResp>().ok()) {
                Some(p) if p.stop => break,
                Some(_) => {}
                None => thread::sleep(Duration::from_millis(500)),
            }
        }
        let busy = now_ms().saturating_sub(last_input_ms.load(Ordering::SeqCst)) < 3000
            || last_change.elapsed() < Duration::from_secs(2);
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
    if RD_PRIVACY.load(Ordering::Relaxed) {
        set_privacy_curtain(false);
    }
    if handed_over {
        // The new helper owns the session now; don't wait for this one's input poll (it would swallow input).
        return;
    }

    let _ = client
        .post(&sync_url)
        .header("Authorization", &auth_hdr)
        .json(&serde_json::json!({ "session_id": session_id, "status": "ended", "no_inputs": true }))
        .send();
    let _ = input_thread.join();
}

/// Launch `lannoc-agent.exe rd-helper ...` as NT AUTHORITY\SYSTEM inside the active interactive
/// Windows session (Console or RDP) so `OpenInputDesktop` can capture BOTH the unlocked desktop
/// AND the Windows Lock Screen / Login Screen (`Winlogon`) + UAC prompts + `SendSAS` (Ctrl+Alt+Del).
#[cfg(windows)]
#[repr(C)]
struct SpawnProcessInformation {
    h_process: isize,
    h_thread: isize,
    dw_process_id: u32,
    dw_thread_id: u32,
}

/// Start `cmd` with winlogon.exe of `session` as parent process (PROC_THREAD_ATTRIBUTE_PARENT_PROCESS),
/// wait up to `wait_ms` and return its exit code. The child runs as SYSTEM outside any job of ours,
/// but Windows keeps it in session 0 (tested on Server 2025), so it is only a stepping stone: it runs
/// `rd-spawn --no-hop`, which can then move the helper into the user's session. Needs SeDebugPrivilege.
#[cfg(windows)]
unsafe fn spawn_under_winlogon(session: u32, app_exe: &std::path::Path, cmd: &str, desk_w: &mut [u16], wait_ms: u32) -> Result<u32, String> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;

    #[repr(C)]
    struct ProcessEntry32W {
        dw_size: u32,
        cnt_usage: u32,
        pid: u32,
        default_heap_id: usize,
        module_id: u32,
        cnt_threads: u32,
        parent_pid: u32,
        pri_class_base: i32,
        flags: u32,
        exe_file: [u16; 260],
    }
    #[repr(C)]
    struct StartupInfoExW {
        cb: u32,
        lp_reserved: *mut u16,
        lp_desktop: *mut u16,
        lp_title: *mut u16,
        dw: [u32; 8],
        dw_flags: u32,
        w_show_window: u16,
        cb_reserved2: u16,
        lp_reserved2: *mut u8,
        h_std: [isize; 3],
        attr_list: *mut std::ffi::c_void,
    }
    #[repr(C)]
    struct TokenPriv {
        count: u32,
        luid: [u32; 2],
        attrs: u32,
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> isize;
        fn Process32FirstW(snap: isize, pe: *mut ProcessEntry32W) -> i32;
        fn Process32NextW(snap: isize, pe: *mut ProcessEntry32W) -> i32;
        fn ProcessIdToSessionId(pid: u32, sess: *mut u32) -> i32;
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> isize;
        fn InitializeProcThreadAttributeList(list: *mut std::ffi::c_void, count: u32, flags: u32, size: *mut usize) -> i32;
        fn UpdateProcThreadAttribute(
            list: *mut std::ffi::c_void,
            flags: u32,
            attr: usize,
            value: *const std::ffi::c_void,
            size: usize,
            prev: *mut std::ffi::c_void,
            ret: *mut usize,
        ) -> i32;
        fn DeleteProcThreadAttributeList(list: *mut std::ffi::c_void);
        fn CreateProcessW(
            app: *const u16,
            cmd: *mut u16,
            pa: *const std::ffi::c_void,
            ta: *const std::ffi::c_void,
            inherit: i32,
            flags: u32,
            env: *const std::ffi::c_void,
            dir: *const u16,
            si: *const StartupInfoExW,
            pi: *mut SpawnProcessInformation,
        ) -> i32;
        fn GetCurrentProcess() -> isize;
        fn CloseHandle(h: isize) -> i32;
        fn GetLastError() -> u32;
        fn WaitForSingleObject(h: isize, ms: u32) -> u32;
        fn GetExitCodeProcess(h: isize, code: *mut u32) -> i32;
    }
    #[link(name = "advapi32")]
    extern "system" {
        fn OpenProcessToken(proc: isize, access: u32, out_tok: *mut isize) -> i32;
        fn LookupPrivilegeValueW(system: *const u16, name: *const u16, luid: *mut [u32; 2]) -> i32;
        fn AdjustTokenPrivileges(tok: isize, dis: i32, ns: *const TokenPriv, len: u32, prev: *mut std::ffi::c_void, ret: *mut u32) -> i32;
    }
    let wide = |s: &str| -> Vec<u16> { OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect() };

    // SeDebugPrivilege on, to open winlogon.exe
    let mut tok: isize = 0;
    if OpenProcessToken(GetCurrentProcess(), 0x0020 | 0x0008, &mut tok) != 0 {
        let name = wide("SeDebugPrivilege");
        let mut luid = [0u32; 2];
        if LookupPrivilegeValueW(std::ptr::null(), name.as_ptr(), &mut luid) != 0 {
            let tp = TokenPriv { count: 1, luid, attrs: 0x2 };
            AdjustTokenPrivileges(tok, 0, &tp, 0, std::ptr::null_mut(), std::ptr::null_mut());
        }
        CloseHandle(tok);
    }

    let snap = CreateToolhelp32Snapshot(0x2, 0); // TH32CS_SNAPPROCESS
    if snap == -1 || snap == 0 {
        return Err(format!("winlogon: process snapshot failed: {}", GetLastError()));
    }
    let mut pe: ProcessEntry32W = std::mem::zeroed();
    pe.dw_size = std::mem::size_of::<ProcessEntry32W>() as u32;
    let mut wl_pid = 0u32;
    let mut more = Process32FirstW(snap, &mut pe) != 0;
    while more {
        let n = pe.exe_file.iter().position(|&c| c == 0).unwrap_or(260);
        if String::from_utf16_lossy(&pe.exe_file[..n]).eq_ignore_ascii_case("winlogon.exe") {
            let mut sid = u32::MAX;
            if ProcessIdToSessionId(pe.pid, &mut sid) != 0 && sid == session {
                wl_pid = pe.pid;
                break;
            }
        }
        more = Process32NextW(snap, &mut pe) != 0;
    }
    CloseHandle(snap);
    if wl_pid == 0 {
        return Err(format!("winlogon: no winlogon.exe in session {session}"));
    }
    // PROCESS_CREATE_PROCESS | PROCESS_QUERY_LIMITED_INFORMATION
    let parent = OpenProcess(0x0080 | 0x1000, 0, wl_pid);
    if parent == 0 {
        return Err(format!("winlogon: OpenProcess failed: {}", GetLastError()));
    }
    let mut size: usize = 0;
    InitializeProcThreadAttributeList(std::ptr::null_mut(), 1, 0, &mut size);
    let words = (size.max(64) + std::mem::size_of::<usize>() - 1) / std::mem::size_of::<usize>();
    let mut buf = vec![0usize; words];
    let list = buf.as_mut_ptr() as *mut std::ffi::c_void;
    if InitializeProcThreadAttributeList(list, 1, 0, &mut size) == 0 {
        let e = GetLastError();
        CloseHandle(parent);
        return Err(format!("winlogon: attribute list failed: {e}"));
    }
    let parent_val = parent;
    // PROC_THREAD_ATTRIBUTE_PARENT_PROCESS = 0x00020000
    let upd = UpdateProcThreadAttribute(
        list,
        0,
        0x0002_0000,
        (&parent_val as *const isize) as *const std::ffi::c_void,
        std::mem::size_of::<isize>(),
        std::ptr::null_mut(),
        std::ptr::null_mut(),
    );
    let result = if upd == 0 {
        Err(format!("winlogon: set parent failed: {}", GetLastError()))
    } else {
        let mut si: StartupInfoExW = std::mem::zeroed();
        si.cb = std::mem::size_of::<StartupInfoExW>() as u32;
        si.lp_desktop = desk_w.as_mut_ptr();
        si.dw_flags = 0x0000_0001; // STARTF_USESHOWWINDOW
        si.w_show_window = 0;      // SW_HIDE
        si.attr_list = list;
        let app_w = wide(&app_exe.to_string_lossy());
        let mut cmd_w = wide(cmd);
        let mut pi: SpawnProcessInformation = std::mem::zeroed();
        // EXTENDED_STARTUPINFO_PRESENT | DETACHED_PROCESS (avoids Windows Terminal wt.exe popup on Win11/Server 2025)
        if CreateProcessW(app_w.as_ptr(), cmd_w.as_mut_ptr(), std::ptr::null(), std::ptr::null(), 0, 0x0008_0000 | 0x0000_0008, std::ptr::null(), std::ptr::null(), &si, &mut pi) == 0 {
            Err(format!("winlogon: CreateProcessW failed: {}", GetLastError()))
        } else {
            CloseHandle(pi.h_thread);
            let _ = (pi.dw_process_id, pi.dw_thread_id);
            let waited = WaitForSingleObject(pi.h_process, wait_ms);
            let mut code = 259u32; // STILL_ACTIVE
            GetExitCodeProcess(pi.h_process, &mut code);
            CloseHandle(pi.h_process);
            if waited != 0 {
                Err(format!("winlogon: rd-spawn hop did not finish within {} s", wait_ms / 1000))
            } else {
                Ok(code)
            }
        }
    };
    DeleteProcThreadAttributeList(list);
    CloseHandle(parent);
    result
}

#[cfg(windows)]
/// `hop_cmd`: the arguments of `rd-spawn ... --no-hop`, used when this process sits in a job object that
/// forbids starting processes in another session (PowerShell `Start-Process -Wait` puts its child in one).
pub fn spawn_rd_helper_in_active_session(args_tail: &str, hop_cmd: Option<&str>) -> Result<u32, String> {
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
    struct TokenPrivileges1 {
        count: u32,
        luid: [u32; 2],
        attrs: u32,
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
        fn ProcessIdToSessionId(pid: u32, sess: *mut u32) -> i32;
        fn TerminateProcess(h: isize, code: u32) -> i32;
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
        fn LookupPrivilegeValueW(system: *const u16, name: *const u16, luid: *mut [u32; 2]) -> i32;
        fn AdjustTokenPrivileges(
            tok: isize,
            disable_all: i32,
            new_state: *const TokenPrivileges1,
            len: u32,
            prev: *mut std::ffi::c_void,
            ret_len: *mut u32,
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
        // Moving a token to another session needs SeTcbPrivilege switched on, not only present.
        let tcb_name = to_wide("SeTcbPrivilege");
        let mut luid = [0u32; 2];
        if LookupPrivilegeValueW(std::ptr::null(), tcb_name.as_ptr(), &mut luid) != 0 {
            let tp = TokenPrivileges1 { count: 1, luid, attrs: 0x2 }; // SE_PRIVILEGE_ENABLED
            AdjustTokenPrivileges(cur_tok, 0, &tp, 0, std::ptr::null_mut(), std::ptr::null_mut());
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
        let exe_w = to_wide(&exe.to_string_lossy());
        let full_cmd = format!("\"{}\" {}", exe.display(), args_tail);
        let mut desk_w = to_wide("winsta0\\default");
        let mut errors: Vec<String> = Vec::new();
        let mut pi: ProcessInformation = std::mem::zeroed();
        let mut started = false;

        // 1 and 2: this SYSTEM token moved to the user's session. If our parent put us in a job object that
        // may not start processes in another session (ERROR_ACCESS_DENIED), first ask to leave the job.
        // CREATE_BREAKAWAY_FROM_JOB = 0x01000000, DETACHED_PROCESS = 0x00000008
        // Use DETACHED_PROCESS + STARTF_USESHOWWINDOW/SW_HIDE (instead of CREATE_NO_WINDOW) so
        // Windows 11 / Server 2025 does not delegate a console to Windows Terminal (wt.exe).
        for (label, flags) in [("breakaway", 0x0100_0008u32), ("token", 0x0000_0008u32)] {
            let mut cmd_w = to_wide(&full_cmd);
            let mut si: StartupInfoW = std::mem::zeroed();
            si.cb = std::mem::size_of::<StartupInfoW>() as u32;
            si.lp_desktop = desk_w.as_mut_ptr();
            si.dw_flags = 0x0000_0001; // STARTF_USESHOWWINDOW
            si.w_show_window = 0;      // SW_HIDE
            let ok = CreateProcessAsUserW(
                dup_tok,
                exe_w.as_ptr(),
                cmd_w.as_mut_ptr(),
                std::ptr::null(),
                std::ptr::null(),
                0,
                flags,
                std::ptr::null(),
                std::ptr::null(),
                &si,
                &mut pi,
            );
            if ok != 0 {
                // A helper outside the user's session captures an empty (black) screen: never accept one.
                let mut got = 0xFFFF_FFFFu32;
                ProcessIdToSessionId(pi.dw_process_id, &mut got);
                if got == target_sess {
                    started = true;
                    break;
                }
                TerminateProcess(pi.h_process, 1);
                CloseHandle(pi.h_thread);
                CloseHandle(pi.h_process);
                errors.push(format!("CreateProcessAsUserW[{label}]: helper landed in session {got}, not {target_sess}"));
                continue;
            }
            errors.push(format!("CreateProcessAsUserW[{label}]: {}", GetLastError()));
        }
        CloseHandle(dup_tok);

        // 3: blocked by a job object (error 5). Run `rd-spawn --no-hop` as a child of winlogon.exe, which
        // is outside that job, and let it do step 1/2 from there.
        if !started {
            if let Some(hop) = hop_cmd {
                let hop_full = format!("\"{}\" {}", exe.display(), hop);
                match spawn_under_winlogon(target_sess, &exe, &hop_full, &mut desk_w, 30_000) {
                    Ok(0) => return Ok(target_sess),
                    Ok(code) => errors.push(format!("winlogon hop: rd-spawn exited with {code}")),
                    Err(e) => errors.push(e),
                }
            }
        }
        if !started {
            return Err(errors.join("; "));
        }
        CloseHandle(pi.h_thread);
        CloseHandle(pi.h_process);
        Ok(target_sess)
    }
}

#[cfg(not(windows))]
pub fn spawn_rd_helper_in_active_session(_args_tail: &str, _hop_cmd: Option<&str>) -> Result<u32, String> {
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
    _probe_file: Option<&str>,
) {
    eprintln!("rd-helper is only supported on Windows");
}

/// Quote a single argument for a Windows `CreateProcessW` / `CommandLineToArgvW` command line.
/// Strips CR/LF/NUL control characters and escapes embedded quotes and trailing backslashes so
/// an argument cannot break out of quotes and inject extra CLI flags.
pub(crate) fn quote_win_arg(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    let mut backslashes = 0usize;
    for ch in s.chars() {
        if matches!(ch, '\0' | '\r' | '\n') {
            continue;
        }
        if ch == '\\' {
            backslashes += 1;
        } else if ch == '"' {
            for _ in 0..(backslashes * 2 + 1) {
                out.push('\\');
            }
            out.push('"');
            backslashes = 0;
        } else {
            for _ in 0..backslashes {
                out.push('\\');
            }
            out.push(ch);
            backslashes = 0;
        }
    }
    for _ in 0..(backslashes * 2) {
        out.push('\\');
    }
    out.push('"');
    out
}

#[cfg(test)]
mod tests {
    use super::quote_win_arg;

    #[test]
    fn quote_win_arg_escapes_quotes_and_trailing_backslashes() {
        assert_eq!(quote_win_arg("abc-123"), "\"abc-123\"");
        assert_eq!(quote_win_arg("hello world"), "\"hello world\"");
        assert_eq!(quote_win_arg(r#"DOMAIN\"#), r#""DOMAIN\\""#);
        assert_eq!(quote_win_arg(r#"a"b"#), r#""a\"b""#);
        assert_eq!(quote_win_arg("line1\r\nline2\0"), "\"line1line2\"");
    }
}
