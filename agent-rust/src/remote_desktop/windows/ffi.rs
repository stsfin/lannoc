//! Win32 FFI types, extern declarations, desktop/session helpers, and SYSTEM utilities.
#![cfg(windows)]

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::time::{SystemTime, UNIX_EPOCH};

pub(super) const CF_UNICODETEXT: u32 = 13;

#[repr(C)]
pub(super) struct BitmapInfoHeader {
    pub bi_size: u32,
    pub bi_width: i32,
    pub bi_height: i32,
    pub bi_planes: u16,
    pub bi_bit_count: u16,
    pub bi_compression: u32,
    pub bi_size_image: u32,
    pub bi_x_pels_per_meter: i32,
    pub bi_y_pels_per_meter: i32,
    pub bi_clr_used: u32,
    pub bi_clr_important: u32,
}

#[repr(C)]
pub(super) struct BitmapInfo {
    pub bmi_header: BitmapInfoHeader,
    pub bmi_colors: [u32; 3],
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct KeybdInput {
    pub w_vk: u16,
    pub w_scan: u16,
    pub dw_flags: u32,
    pub time: u32,
    pub extra: usize,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct MouseInput {
    pub dx: i32,
    pub dy: i32,
    pub mouse_data: u32,
    pub dw_flags: u32,
    pub time: u32,
    pub extra: usize,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) union InputUnion {
    pub _mi: MouseInput,
    pub ki: KeybdInput,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct Rect {
    pub left: i32,
    pub top: i32,
    pub right: i32,
    pub bottom: i32,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct Input {
    pub kind: u32,
    pub u: InputUnion,
}

#[link(name = "user32")]
extern "system" {
    pub(super) fn MessageBoxW(hwnd: isize, text: *const u16, caption: *const u16, utype: u32) -> i32;
    pub(super) fn ShowWindow(hwnd: isize, cmd: i32) -> i32;
    pub(super) fn SetProcessDPIAware() -> i32;
    pub(super) fn GetSystemMetrics(index: i32) -> i32;
    pub(super) fn EnumDisplayMonitors(
        hdc: isize,
        lprc_clip: *const Rect,
        lpfn_enum: extern "system" fn(isize, isize, *const Rect, isize) -> i32,
        dw_data: isize,
    ) -> i32;
    pub(super) fn GetDC(hwnd: isize) -> isize;
    pub(super) fn ReleaseDC(hwnd: isize, hdc: isize) -> i32;
    pub(super) fn SetCursorPos(x: i32, y: i32) -> i32;
    pub(super) fn mouse_event(flags: u32, dx: u32, dy: u32, data: u32, extra: usize);
    pub(super) fn VkKeyScanW(ch: u16) -> i16;
    pub(super) fn keybd_event(vk: u8, scan: u8, flags: u32, extra: usize);
    pub(super) fn SendInput(count: u32, inputs: *const Input, size: i32) -> u32;
    pub(super) fn OpenInputDesktop(flags: u32, inherit: i32, desired_access: u32) -> isize;
    pub(super) fn SetThreadDesktop(hdesk: isize) -> i32;
    pub(super) fn CloseDesktop(hdesk: isize) -> i32;
    pub(super) fn GetUserObjectInformationW(hobj: isize, index: i32, info: *mut u16, len: u32, needed: *mut u32) -> i32;
    pub(super) fn OpenClipboard(hwnd: isize) -> i32;
    pub(super) fn CloseClipboard() -> i32;
    pub(super) fn EmptyClipboard() -> i32;
    pub(super) fn SetClipboardData(format: u32, hmem: isize) -> isize;
    pub(super) fn GetClipboardData(format: u32) -> isize;
    pub(super) fn IsClipboardFormatAvailable(format: u32) -> i32;
    pub(super) fn GetClipboardSequenceNumber() -> u32;
    pub(super) fn BlockInput(f_block_it: i32) -> i32;
    pub(super) fn PostMessageW(hwnd: isize, msg: u32, wparam: usize, lparam: isize) -> i32;
}

#[link(name = "advapi32")]
extern "system" {
    pub(super) fn GetUserNameW(buf: *mut u16, len: *mut u32) -> i32;
    pub(super) fn RegGetValueW(
        hkey: isize,
        subkey: *const u16,
        value: *const u16,
        flags: u32,
        kind: *mut u32,
        data: *mut std::ffi::c_void,
        size: *mut u32,
    ) -> i32;
    pub(super) fn RegSetKeyValueW(
        hkey: isize,
        subkey: *const u16,
        value: *const u16,
        kind: u32,
        data: *const std::ffi::c_void,
        size: u32,
    ) -> i32;
}

#[link(name = "kernel32")]
extern "system" {
    pub(super) fn GetConsoleWindow() -> isize;
    pub(super) fn FreeConsole() -> i32;
    pub(super) fn LoadLibraryA(name: *const u8) -> isize;
    pub(super) fn FreeLibrary(hmod: isize) -> i32;
    pub(super) fn GetProcAddress(hmod: isize, proc: *const u8) -> isize;
    pub(super) fn GlobalAlloc(flags: u32, bytes: usize) -> isize;
    pub(super) fn GlobalFree(hmem: isize) -> isize;
    pub(super) fn GlobalLock(hmem: isize) -> *mut u16;
    pub(super) fn GlobalUnlock(hmem: isize) -> i32;
    pub(super) fn GlobalSize(hmem: isize) -> usize;
    pub(super) fn GetLastError() -> u32;
    pub(super) fn ProcessIdToSessionId(pid: u32, sess: *mut u32) -> i32;
    pub(super) fn GetCurrentProcessId() -> u32;
    pub(super) fn OpenEventW(access: u32, inherit: i32, name: *const u16) -> isize;
    pub(super) fn SetEvent(h: isize) -> i32;
    pub(super) fn CloseHandle(h: isize) -> i32;
    pub(super) fn SetThreadExecutionState(flags: u32) -> u32;
}

#[link(name = "gdi32")]
extern "system" {
    pub(super) fn CreateCompatibleDC(hdc: isize) -> isize;
    pub(super) fn CreateCompatibleBitmap(hdc: isize, w: i32, h: i32) -> isize;
    pub(super) fn SelectObject(hdc: isize, obj: isize) -> isize;
    pub(super) fn BitBlt(
        dst: isize, x: i32, y: i32, w: i32, h: i32,
        src: isize, sx: i32, sy: i32, rop: u32,
    ) -> i32;
    pub(super) fn GetDIBits(
        hdc: isize, hbmp: isize, start: u32, lines: u32,
        bits: *mut u8, bmi: *mut BitmapInfo, usage: u32,
    ) -> i32;
    pub(super) fn DeleteObject(obj: isize) -> i32;
    pub(super) fn DeleteDC(hdc: isize) -> i32;
}

pub(super) fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

pub(super) fn now_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}

/// Resolve a Windows system binary under `%SystemRoot%\System32` so SYSTEM processes never depend on PATH.
pub(super) fn system32_exe(rel: &str) -> String {
    let root = std::env::var("SystemRoot").unwrap_or_else(|_| r"C:\Windows".to_string());
    format!(r"{}\System32\{}", root.trim_end_matches('\\'), rel)
}

/// True when the helper runs as SYSTEM, the only account that can show the lock / sign-in screen.
pub(super) fn running_as_system() -> bool {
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

/// Lets services send Ctrl+Alt+Del: SoftwareSASGeneration 1 = services, 2 = Ease of Access apps,
/// 3 = both. A value that already allows services is left alone. Only works as SYSTEM.
pub(super) fn allow_software_sas() {
    const HKLM: isize = 0x8000_0002u32 as i32 as isize;
    let key = to_wide("SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System");
    let name = to_wide("SoftwareSASGeneration");
    // SAFETY: NUL-terminated UTF-16 strings and 4-byte DWORD pointers are valid for the Win32 calls.
    unsafe {
        let mut cur: u32 = 0;
        let mut size = 4u32;
        // RRF_RT_REG_DWORD = 0x10
        let found = RegGetValueW(
            HKLM,
            key.as_ptr(),
            name.as_ptr(),
            0x10,
            std::ptr::null_mut(),
            (&mut cur as *mut u32).cast(),
            &mut size,
        ) == 0;
        if found && (cur & 1) == 1 {
            return;
        }
        let want: u32 = if found { cur | 1 } else { 1 };
        RegSetKeyValueW(HKLM, key.as_ptr(), name.as_ptr(), 4, (&want as *const u32).cast(), 4); // REG_DWORD
    }
}

/// True when this helper's Windows session is no longer active while another one is. Signing in on the
/// console's sign-in screen does that: Windows starts a new session for the user and moves the screen to it,
/// and a helper left in the old session only ever sees its Winlogon desktop.
pub(super) fn session_moved() -> bool {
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
    // SAFETY: `p` is allocated by `WTSEnumerateSessionsW` with `n` valid entries and freed via `WTSFreeMemory`.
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
pub(super) fn attach_input_desktop() -> &'static str {
    // SAFETY: Win32 desktop handle is checked for non-zero and closed immediately after `SetThreadDesktop`.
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
pub(super) fn input_desktop_name() -> String {
    // SAFETY: `buf` is 64 u16 elements (128 bytes), matching the byte length passed to `GetUserObjectInformationW`.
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
