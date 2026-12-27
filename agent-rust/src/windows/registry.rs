//! Windows Registry, Safe Mode detection, SafeBoot registration, and installed-software enumeration
//! via direct Win32 FFI (zero PowerShell).

#![cfg(windows)]
#![allow(dead_code)]

use std::ffi::{c_void, OsStr, OsString};
use std::os::windows::ffi::{OsStrExt, OsStringExt};

pub fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

/// Reads a NUL-terminated UTF-16 string from a Win32 pointer, bounded to 4096 UTF-16 code units.
///
/// # Safety
/// `p` must either be null or point to a valid NUL-terminated UTF-16 buffer readable up to the first
/// NUL or 4096 code units.
pub unsafe fn from_wide_ptr(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    let mut len = 0usize;
    while len < 4096 && *p.add(len) != 0 {
        len += 1;
    }
    OsString::from_wide(std::slice::from_raw_parts(p, len))
        .to_string_lossy()
        .into_owned()
}

#[link(name = "user32")]
extern "system" {
    fn GetSystemMetrics(n_index: i32) -> i32;
}

#[link(name = "advapi32")]
extern "system" {
    fn RegOpenKeyExW(hkey: isize, subkey: *const u16, options: u32, sam: u32, result: *mut isize) -> i32;
    fn RegCreateKeyExW(
        hkey: isize,
        subkey: *const u16,
        reserved: u32,
        class: *const u16,
        options: u32,
        sam: u32,
        sec_attrs: *const c_void,
        result: *mut isize,
        disposition: *mut u32,
    ) -> i32;
    fn RegSetValueExW(
        hkey: isize,
        value_name: *const u16,
        reserved: u32,
        typ: u32,
        data: *const u8,
        cb_data: u32,
    ) -> i32;
    fn RegQueryValueExW(
        hkey: isize,
        value_name: *const u16,
        reserved: *mut u32,
        typ: *mut u32,
        data: *mut u8,
        cb_data: *mut u32,
    ) -> i32;
    fn RegEnumKeyExW(
        hkey: isize,
        index: u32,
        name: *mut u16,
        name_len: *mut u32,
        reserved: *mut u32,
        class: *mut u16,
        class_len: *mut u32,
        last_write: *mut c_void,
    ) -> i32;
    fn RegCloseKey(hkey: isize) -> i32;
}

const HKEY_LOCAL_MACHINE: isize = -2147483646i32 as isize;
const HKEY_USERS: isize = -2147483645i32 as isize;
const KEY_READ: u32 = 0x20019;
const KEY_SET_VALUE: u32 = 0x0002;

/// Detects Windows boot mode via Win32 `GetSystemMetrics(SM_CLEANBOOT = 67)`:
/// `""` = Normal boot, `"minimal"` = Safe Mode, `"network"` = Safe Mode with Networking.
pub fn detect_safe_mode_native() -> String {
    // SAFETY: GetSystemMetrics takes a plain integer index and has no pointer preconditions.
    let mode = unsafe { GetSystemMetrics(67) };
    match mode {
        1 => "minimal".to_string(),
        2 => "network".to_string(),
        _ => String::new(),
    }
}

/// Ensures `HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent` `(Default) = "Service"`
/// exists on every agent startup / self-update so Windows servers remain manageable in Safe Mode with Networking.
pub fn ensure_safeboot_network_registered() {
    let subkey = to_wide(r"SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent");
    let val = to_wide("Service");
    let mut hkey: isize = 0;
    let mut disp: u32 = 0;
    // SAFETY: `subkey` and `val` are NUL-terminated UTF-16 buffers valid for the duration of the calls;
    // `val.len() * 2` matches the exact byte size of the `Vec<u16>` buffer, and `hkey` is closed before returning.
    unsafe {
        if RegCreateKeyExW(
            HKEY_LOCAL_MACHINE,
            subkey.as_ptr(),
            0,
            std::ptr::null(),
            0,
            KEY_READ | KEY_SET_VALUE,
            std::ptr::null(),
            &mut hkey,
            &mut disp,
        ) == 0
        {
            let bytes = std::slice::from_raw_parts(val.as_ptr() as *const u8, val.len() * 2);
            // REG_SZ = 1, null value_name sets the (Default) value
            RegSetValueExW(hkey, std::ptr::null(), 0, 1, bytes.as_ptr(), bytes.len() as u32);
            RegCloseKey(hkey);
        }
    }
}

pub fn reg_read_sz(subkey: &str, name: &str) -> String {
    let sk = to_wide(subkey);
    let vn = to_wide(name);
    let mut hkey: isize = 0;
    // SAFETY: `sk` and `vn` are NUL-terminated UTF-16 buffers; `buf` is allocated to `cb` bytes (capped at 8192),
    // the second query writes at most `buf.len()` bytes, and `cb` is clamped to `buf.len()` before slicing.
    unsafe {
        if RegOpenKeyExW(HKEY_LOCAL_MACHINE, sk.as_ptr(), 0, KEY_READ, &mut hkey) != 0 {
            return String::new();
        }
        let mut typ: u32 = 0;
        let mut cb: u32 = 0;
        let rc = RegQueryValueExW(hkey, vn.as_ptr(), std::ptr::null_mut(), &mut typ, std::ptr::null_mut(), &mut cb);
        let mut out = String::new();
        if rc == 0 && (typ == 1 || typ == 2) && cb >= 2 && cb <= 8192 {
            let mut buf = vec![0u8; cb as usize];
            let mut got = cb;
            if RegQueryValueExW(hkey, vn.as_ptr(), std::ptr::null_mut(), &mut typ, buf.as_mut_ptr(), &mut got) == 0 {
                let used = (got as usize).min(buf.len());
                let words: Vec<u16> = buf[..used]
                    .chunks_exact(2)
                    .map(|c| u16::from_le_bytes([c[0], c[1]]))
                    .take_while(|&w| w != 0)
                    .collect();
                out = OsString::from_wide(&words).to_string_lossy().into_owned();
            }
        }
        RegCloseKey(hkey);
        out
    }
}

/// # Safety
/// `hkey` must be a valid open Windows registry key handle.
unsafe fn reg_read_hkey_sz(hkey: isize, value_name: &str) -> String {
    let wname = to_wide(value_name);
    let mut typ: u32 = 0;
    let mut size: u32 = 0;
    if RegQueryValueExW(hkey, wname.as_ptr(), std::ptr::null_mut(), &mut typ, std::ptr::null_mut(), &mut size) != 0
        || size == 0
        || size > 65536
        || (typ != 1 && typ != 2)
    {
        return String::new();
    }
    let mut buf = vec![0u8; size as usize];
    let mut got = size;
    if RegQueryValueExW(hkey, wname.as_ptr(), std::ptr::null_mut(), &mut typ, buf.as_mut_ptr(), &mut got) != 0 {
        return String::new();
    }
    let used = (got as usize).min(buf.len());
    let wide: Vec<u16> = buf[..used]
        .chunks_exact(2)
        .map(|c| u16::from_le_bytes([c[0], c[1]]))
        .take_while(|&w| w != 0)
        .collect();
    OsString::from_wide(&wide).to_string_lossy().trim().to_string()
}

/// # Safety
/// `root` must be a valid predefined or open Windows registry root handle.
unsafe fn scan_uninstall_hive(
    root: isize,
    subkey_path: &str,
    scope: &str,
    seen: &mut std::collections::HashSet<(String, String)>,
    out: &mut Vec<serde_json::Value>,
) {
    let wpath = to_wide(subkey_path);
    let mut hroot: isize = 0;
    if RegOpenKeyExW(root, wpath.as_ptr(), 0, KEY_READ, &mut hroot) != 0 {
        return;
    }
    let mut idx: u32 = 0;
    let mut name_buf = vec![0u16; 260];
    while idx < 4000 && out.len() < 1200 {
        let mut nlen = name_buf.len() as u32;
        let rc = RegEnumKeyExW(
            hroot,
            idx,
            name_buf.as_mut_ptr(),
            &mut nlen,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            std::ptr::null_mut(),
        );
        idx += 1;
        if rc != 0 {
            break;
        }
        let used = (nlen as usize).min(name_buf.len());
        let sub_name = OsString::from_wide(&name_buf[..used]).to_string_lossy().into_owned();
        let wsub = to_wide(&sub_name);
        let mut hsub: isize = 0;
        if RegOpenKeyExW(hroot, wsub.as_ptr(), 0, KEY_READ, &mut hsub) != 0 {
            continue;
        }
        let disp = reg_read_hkey_sz(hsub, "DisplayName");
        if !disp.is_empty() {
            let ver = reg_read_hkey_sz(hsub, "DisplayVersion");
            let pubr = reg_read_hkey_sz(hsub, "Publisher");
            let idate = reg_read_hkey_sz(hsub, "InstallDate");
            let key = (disp.to_lowercase(), ver.to_lowercase());
            if seen.insert(key) {
                out.push(serde_json::json!({
                    "name": disp,
                    "version": ver,
                    "publisher": pubr,
                    "install_date": idate,
                    "scope": scope,
                }));
            }
        }
        RegCloseKey(hsub);
    }
    RegCloseKey(hroot);
}

/// Enumerates installed software directly from Windows Registry (`HKLM`, `WOW6432Node`, and loaded `HKU` user hives)
/// without spawning `powershell.exe`.
pub fn collect_installed_software_native() -> Vec<serde_json::Value> {
    let mut seen = std::collections::HashSet::new();
    let mut out = Vec::new();
    // SAFETY: `HKEY_LOCAL_MACHINE` and `HKEY_USERS` are valid predefined Win32 registry roots; `sid_buf`
    // length is passed to `RegEnumKeyExW` and `nlen` is clamped to `sid_buf.len()` before slicing.
    unsafe {
        scan_uninstall_hive(HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "machine", &mut seen, &mut out);
        scan_uninstall_hive(HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", "machine32", &mut seen, &mut out);
        let mut idx: u32 = 0;
        let mut sid_buf = vec![0u16; 260];
        while idx < 128 && out.len() < 1200 {
            let mut nlen = sid_buf.len() as u32;
            let rc = RegEnumKeyExW(
                HKEY_USERS,
                idx,
                sid_buf.as_mut_ptr(),
                &mut nlen,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            );
            idx += 1;
            if rc != 0 {
                break;
            }
            let used = (nlen as usize).min(sid_buf.len());
            let sid = OsString::from_wide(&sid_buf[..used]).to_string_lossy().into_owned();
            if sid.starts_with("S-1-5-21-") && !sid.ends_with("_Classes") {
                let path = format!(r"{}\Software\Microsoft\Windows\CurrentVersion\Uninstall", sid);
                scan_uninstall_hive(HKEY_USERS, &path, "user", &mut seen, &mut out);
            }
        }
    }
    out.sort_by(|a, b| {
        let sa = a.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
        let sb = b.get("name").and_then(|v| v.as_str()).unwrap_or("").to_lowercase();
        sa.cmp(&sb)
    });
    out
}
