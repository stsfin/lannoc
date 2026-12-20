//! Phase 24.2 — Native Win32 RMM Collectors (Zero PowerShell, Zero AMSI, Native UTF-16 -> UTF-8).
//!
//! Replaces slow `powershell.exe` shelling on Windows with direct Win32 FFI calls:
//! - Hardware / SMBIOS (Type 1 System + Type 3 Chassis) + Power Status + Registry BIOS fallback
//! - Local User Accounts (`NetUserEnum` level 1) + Active Signed-In Sessions (`WTSEnumerateSessionsW`)
//! - Stopped Plain-Automatic Services (`EnumServicesStatusExW` + `QueryServiceConfigW`/`2W`)

#![cfg(windows)]
#![allow(dead_code)]

use std::ffi::{c_void, OsStr, OsString};
use std::os::windows::ffi::{OsStrExt, OsStringExt};

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

unsafe fn from_wide_ptr(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    let mut len = 0usize;
    while *p.add(len) != 0 && len < 4096 {
        len += 1;
    }
    OsString::from_wide(std::slice::from_raw_parts(p, len))
        .to_string_lossy()
        .into_owned()
}

// ── 1. Native SMBIOS Hardware Info + Battery + BIOS Registry Fallback ────────

#[repr(C)]
struct SystemPowerStatus {
    ac_line_status: u8,
    battery_flag: u8,
    battery_life_percent: u8,
    system_status_flag: u8,
    battery_life_time: u32,
    battery_full_life_time: u32,
}

#[link(name = "kernel32")]
extern "system" {
    fn GetSystemFirmwareTable(provider: u32, id: u32, buf: *mut u8, size: u32) -> u32;
    fn GetSystemPowerStatus(lp_status: *mut SystemPowerStatus) -> i32;
}

#[link(name = "user32")]
extern "system" {
    fn GetSystemMetrics(n_index: i32) -> i32;
}

/// Detects Windows boot mode via Win32 `GetSystemMetrics(SM_CLEANBOOT = 67)`:
/// `""` = Normal boot, `"minimal"` = Safe Mode, `"network"` = Safe Mode with Networking.
pub fn detect_safe_mode_native() -> String {
    let mode = unsafe { GetSystemMetrics(67) };
    match mode {
        1 => "minimal".to_string(),
        2 => "network".to_string(),
        _ => String::new(),
    }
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
    fn OpenEventLogW(unc_server: *const u16, source_name: *const u16) -> isize;
    fn ReadEventLogW(
        h_event_log: isize,
        read_flags: u32,
        record_offset: u32,
        buffer: *mut u8,
        bytes_to_read: u32,
        bytes_read: *mut u32,
        min_bytes_needed: *mut u32,
    ) -> i32;
    fn CloseEventLog(h_event_log: isize) -> i32;
}

const HKEY_LOCAL_MACHINE: isize = -2147483646i32 as isize;
const HKEY_USERS: isize = -2147483645i32 as isize;
const KEY_READ: u32 = 0x20019;
const KEY_SET_VALUE: u32 = 0x0002;

/// Ensures `HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent` `(Default) = "Service"`
/// exists on every agent startup / self-update so Windows servers remain manageable in Safe Mode with Networking.
pub fn ensure_safeboot_network_registered() {
    unsafe {
        let subkey = to_wide(r"SYSTEM\CurrentControlSet\Control\SafeBoot\Network\LANNOCAgent");
        let mut hkey: isize = 0;
        let mut disp: u32 = 0;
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
            let val = to_wide("Service");
            let bytes = std::slice::from_raw_parts(val.as_ptr() as *const u8, val.len() * 2);
            // REG_SZ = 1, null value_name sets the (Default) value
            RegSetValueExW(hkey, std::ptr::null(), 0, 1, bytes.as_ptr(), bytes.len() as u32);
            RegCloseKey(hkey);
        }
    }
}

fn reg_read_sz(subkey: &str, name: &str) -> String {
    unsafe {
        let mut hkey: isize = 0;
        let sk = to_wide(subkey);
        if RegOpenKeyExW(HKEY_LOCAL_MACHINE, sk.as_ptr(), 0, KEY_READ, &mut hkey) != 0 {
            return String::new();
        }
        let vn = to_wide(name);
        let mut typ: u32 = 0;
        let mut cb: u32 = 0;
        let rc = RegQueryValueExW(hkey, vn.as_ptr(), std::ptr::null_mut(), &mut typ, std::ptr::null_mut(), &mut cb);
        let mut out = String::new();
        if rc == 0 && (typ == 1 || typ == 2) && cb >= 2 && cb <= 8192 {
            let mut buf = vec![0u8; cb as usize];
            if RegQueryValueExW(hkey, vn.as_ptr(), std::ptr::null_mut(), &mut typ, buf.as_mut_ptr(), &mut cb) == 0 {
                let words: Vec<u16> = buf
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

fn smbios_string(data: &[u8], str_table_start: usize, idx: u8) -> String {
    if idx == 0 || str_table_start >= data.len() {
        return String::new();
    }
    let mut cur = str_table_start;
    let mut n = 1u8;
    while cur < data.len() {
        if data[cur] == 0 {
            break;
        }
        let end = data[cur..].iter().position(|&b| b == 0).map(|p| cur + p).unwrap_or(data.len());
        if n == idx {
            return String::from_utf8_lossy(&data[cur..end]).trim().to_string();
        }
        cur = end + 1;
        n = n.saturating_add(1);
    }
    String::new()
}

/// Returns `(serial_number, manufacturer, model, chassis_types, has_battery)` via Win32 SMBIOS & Power APIs.
pub fn collect_hardware_native() -> Option<(String, String, String, Vec<u32>, bool)> {
    let mut serial = String::new();
    let mut manufacturer = String::new();
    let mut model = String::new();
    let mut chassis: Vec<u32> = Vec::new();

    unsafe {
        // 'RSMB' = 0x52534D42 (Raw SMBIOS)
        let sz = GetSystemFirmwareTable(0x5253_4D42, 0, std::ptr::null_mut(), 0);
        if sz > 8 && sz < 1_048_576 {
            let mut buf = vec![0u8; sz as usize];
            let got = GetSystemFirmwareTable(0x5253_4D42, 0, buf.as_mut_ptr(), sz);
            if got > 8 {
                let data = &buf[8..(got as usize).min(buf.len())];
                let mut pos = 0usize;
                while pos + 4 <= data.len() {
                    let stype = data[pos];
                    let slen = data[pos + 1] as usize;
                    if slen < 4 || pos + slen > data.len() {
                        break;
                    }
                    let str_start = pos + slen;
                    if stype == 1 && slen >= 8 {
                        if manufacturer.is_empty() {
                            manufacturer = smbios_string(data, str_start, data[pos + 4]);
                        }
                        if model.is_empty() {
                            model = smbios_string(data, str_start, data[pos + 5]);
                        }
                        if serial.is_empty() {
                            serial = smbios_string(data, str_start, data[pos + 7]);
                        }
                    } else if stype == 3 && slen >= 6 {
                        let ct = (data[pos + 5] & 0x7F) as u32;
                        if ct > 0 && !chassis.contains(&ct) {
                            chassis.push(ct);
                        }
                    } else if stype == 127 {
                        break;
                    }
                    // Advance past string-set terminator (\0\0)
                    let mut p = str_start;
                    while p + 1 < data.len() {
                        if data[p] == 0 && data[p + 1] == 0 {
                            p += 2;
                            break;
                        }
                        p += 1;
                    }
                    if p <= pos {
                        break;
                    }
                    pos = p;
                }
            }
        }
    }

    if manufacturer.is_empty() {
        manufacturer = reg_read_sz(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemManufacturer");
    }
    if model.is_empty() {
        model = reg_read_sz(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemProductName");
    }

    let mut has_battery = false;
    unsafe {
        let mut sps: SystemPowerStatus = std::mem::zeroed();
        if GetSystemPowerStatus(&mut sps) != 0 {
            // 128 = No system battery, 255 = Unknown status
            has_battery = sps.battery_flag != 128 && sps.battery_flag != 255;
        }
    }

    if serial.is_empty() && manufacturer.is_empty() && model.is_empty() {
        return None;
    }
    Some((serial, manufacturer, model, chassis, has_battery))
}

// ── 2. Native Local User Accounts & Active WTS Sessions ──────────────────────

#[repr(C)]
struct UserInfo1 {
    usri1_name: *mut u16,
    usri1_password: *mut u16,
    usri1_password_age: u32,
    usri1_priv: u32,
    usri1_home_dir: *mut u16,
    usri1_comment: *mut u16,
    usri1_flags: u32,
    usri1_script_path: *mut u16,
}

#[repr(C)]
struct WtsSessionInfoW {
    session_id: u32,
    p_win_station_name: *mut u16,
    state: u32,
}

#[link(name = "netapi32")]
extern "system" {
    fn NetUserEnum(
        servername: *const u16,
        level: u32,
        filter: u32,
        bufptr: *mut *mut u8,
        prefmaxlen: u32,
        entriesread: *mut u32,
        totalentries: *mut u32,
        resume_handle: *mut u32,
    ) -> u32;
    fn NetApiBufferFree(buffer: *mut c_void) -> u32;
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
    fn WTSQuerySessionInformationW(
        hserver: isize,
        session_id: u32,
        info_class: u32,
        pp_buffer: *mut *mut u16,
        p_bytes_returned: *mut u32,
    ) -> i32;
    fn WTSFreeMemory(p_memory: *mut c_void);
}

/// Returns `(signed_in_usernames, Vec<(account_name, disabled)>)` via NetUserEnum + WTS APIs.
pub fn collect_users_native() -> Option<(Vec<String>, Vec<(String, bool)>)> {
    let mut signed: Vec<String> = Vec::new();
    let mut accounts: Vec<(String, bool)> = Vec::new();

    unsafe {
        // Active signed-in users via WTS (console & RDP sessions)
        let mut p_sess: *mut WtsSessionInfoW = std::ptr::null_mut();
        let mut count: u32 = 0;
        if WTSEnumerateSessionsW(0, 0, 1, &mut p_sess, &mut count) != 0 && !p_sess.is_null() {
            let slice = std::slice::from_raw_parts(p_sess, count as usize);
            for s in slice {
                if s.state == 0 && s.session_id != 0 {
                    let mut p_user: *mut u16 = std::ptr::null_mut();
                    let mut bytes: u32 = 0;
                    // WTSUserName = 5
                    if WTSQuerySessionInformationW(0, s.session_id, 5, &mut p_user, &mut bytes) != 0 && !p_user.is_null() {
                        let name = from_wide_ptr(p_user).trim().to_string();
                        if !name.is_empty() {
                            signed.push(name);
                        }
                        WTSFreeMemory(p_user as *mut c_void);
                    }
                }
            }
            WTSFreeMemory(p_sess as *mut c_void);
        }

        // Local user accounts via NetUserEnum(level=1, FILTER_NORMAL_ACCOUNT=0x0002)
        let mut resume: u32 = 0;
        loop {
            let mut buf: *mut u8 = std::ptr::null_mut();
            let mut read: u32 = 0;
            let mut total: u32 = 0;
            let status = NetUserEnum(
                std::ptr::null(),
                1,
                0x0002,
                &mut buf,
                0xFFFF_FFFF, // MAX_PREFERRED_LENGTH
                &mut read,
                &mut total,
                &mut resume,
            );
            // NERR_Success = 0, ERROR_MORE_DATA = 234
            if (status == 0 || status == 234) && !buf.is_null() {
                let items = std::slice::from_raw_parts(buf as *const UserInfo1, read as usize);
                for it in items {
                    let name = from_wide_ptr(it.usri1_name).trim().to_string();
                    if !name.is_empty() {
                        let disabled = (it.usri1_flags & 0x0002) != 0; // UF_ACCOUNTDISABLE
                        accounts.push((name, disabled));
                    }
                }
                NetApiBufferFree(buf as *mut c_void);
            } else {
                if !buf.is_null() {
                    NetApiBufferFree(buf as *mut c_void);
                }
                break;
            }
            if status != 234 || accounts.len() >= 256 {
                break;
            }
        }
    }

    if accounts.is_empty() && signed.is_empty() {
        return None;
    }
    Some((signed, accounts))
}

// ── 3. Native Stopped Plain-Automatic Windows Services (SCM API) ─────────────

#[repr(C)]
struct ServiceStatusProcess {
    dw_service_type: u32,
    dw_current_state: u32,
    dw_controls_accepted: u32,
    dw_win32_exit_code: u32,
    dw_service_specific_exit_code: u32,
    dw_check_point: u32,
    dw_wait_hint: u32,
    dw_process_id: u32,
    dw_service_flags: u32,
}

#[repr(C)]
struct EnumServiceStatusProcessW {
    lp_service_name: *mut u16,
    lp_display_name: *mut u16,
    service_status_process: ServiceStatusProcess,
}

#[repr(C)]
struct QueryServiceConfigWStruct {
    dw_service_type: u32,
    dw_start_type: u32,
    dw_error_control: u32,
    lp_binary_path_name: *mut u16,
    lp_load_order_group: *mut u16,
    dw_tag_id: u32,
    lp_dependencies: *mut u16,
    lp_service_start_name: *mut u16,
    lp_display_name: *mut u16,
}

#[link(name = "advapi32")]
extern "system" {
    fn OpenSCManagerW(machine: *const u16, database: *const u16, access: u32) -> isize;
    fn OpenServiceW(scm: isize, name: *const u16, access: u32) -> isize;
    fn CloseServiceHandle(handle: isize) -> i32;
    fn EnumServicesStatusExW(
        scm: isize,
        info_level: u32,
        service_type: u32,
        service_state: u32,
        lp_services: *mut u8,
        cb_buf_size: u32,
        pcb_bytes_needed: *mut u32,
        lp_services_returned: *mut u32,
        lp_resume_handle: *mut u32,
        psz_group_name: *const u16,
    ) -> i32;
    fn QueryServiceConfigW(
        service: isize,
        lp_service_config: *mut u8,
        cb_buf_size: u32,
        pcb_bytes_needed: *mut u32,
    ) -> i32;
    fn QueryServiceConfig2W(
        service: isize,
        dw_info_level: u32,
        lp_buffer: *mut u8,
        cb_buf_size: u32,
        pcb_bytes_needed: *mut u32,
    ) -> i32;
}

/// Returns up to 20 stopped plain-Automatic Win32 services (excluding Delayed-Auto and Trigger-Start).
pub fn collect_stopped_auto_services_native() -> Option<Vec<String>> {
    unsafe {
        // SC_MANAGER_ENUMERATE_SERVICE = 0x0004
        let scm = OpenSCManagerW(std::ptr::null(), std::ptr::null(), 0x0004);
        if scm == 0 {
            return None;
        }
        let mut bytes_needed: u32 = 0;
        let mut count: u32 = 0;
        let mut resume: u32 = 0;
        // SC_ENUM_PROCESS_INFO = 0, SERVICE_WIN32 = 0x30, SERVICE_INACTIVE = 2
        EnumServicesStatusExW(
            scm, 0, 0x30, 2, std::ptr::null_mut(), 0,
            &mut bytes_needed, &mut count, &mut resume, std::ptr::null(),
        );
        if bytes_needed == 0 || bytes_needed > 4_194_304 {
            CloseServiceHandle(scm);
            return Some(Vec::new());
        }
        let mut buf = vec![0u8; bytes_needed as usize];
        resume = 0;
        let ok = EnumServicesStatusExW(
            scm, 0, 0x30, 2, buf.as_mut_ptr(), bytes_needed,
            &mut bytes_needed, &mut count, &mut resume, std::ptr::null(),
        );
        let mut stopped_auto: Vec<String> = Vec::new();
        if ok != 0 {
            let items = std::slice::from_raw_parts(buf.as_ptr() as *const EnumServiceStatusProcessW, count as usize);
            let mut cfg_buf = vec![0u8; 8192];
            let mut trig_buf = vec![0u8; 4096];
            for it in items {
                if stopped_auto.len() >= 20 {
                    break;
                }
                if it.lp_service_name.is_null() {
                    continue;
                }
                // SERVICE_QUERY_CONFIG = 0x0001
                let svc = OpenServiceW(scm, it.lp_service_name, 0x0001);
                if svc == 0 {
                    continue;
                }
                let mut needed: u32 = 0;
                let mut is_plain_auto = false;
                if QueryServiceConfigW(svc, cfg_buf.as_mut_ptr(), cfg_buf.len() as u32, &mut needed) != 0 {
                    let cfg = &*(cfg_buf.as_ptr() as *const QueryServiceConfigWStruct);
                    // SERVICE_AUTO_START = 2
                    if cfg.dw_start_type == 2 {
                        // Check DelayedAutoStart (level 3: single i32/BOOL)
                        let mut delayed: i32 = 0;
                        let mut d_need: u32 = 0;
                        let is_delayed = QueryServiceConfig2W(
                            svc, 3, (&mut delayed as *mut i32) as *mut u8, 4, &mut d_need,
                        ) != 0 && delayed != 0;
                        // Check TriggerInfo (level 8: first u32 is cTriggers)
                        let mut t_need: u32 = 0;
                        let mut has_triggers = false;
                        if QueryServiceConfig2W(svc, 8, trig_buf.as_mut_ptr(), trig_buf.len() as u32, &mut t_need) != 0 && t_need >= 4 {
                            let c_triggers = u32::from_le_bytes([trig_buf[0], trig_buf[1], trig_buf[2], trig_buf[3]]);
                            has_triggers = c_triggers > 0;
                        }
                        if !is_delayed && !has_triggers {
                            is_plain_auto = true;
                        }
                    }
                }
                CloseServiceHandle(svc);
                if is_plain_auto {
                    let name = from_wide_ptr(it.lp_service_name).trim().to_string();
                    if !name.is_empty() {
                        stopped_auto.push(name);
                    }
                }
            }
        }
        CloseServiceHandle(scm);
        Some(stopped_auto)
    }
}

// ── 4. Phase 25.15: Zero-PowerShell Installed Software Collector (HKLM + WOW6432Node + HKU) ──
// Pure Win32 Registry FFI — zero powershell.exe processes spawned.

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
    if RegQueryValueExW(hkey, wname.as_ptr(), std::ptr::null_mut(), &mut typ, buf.as_mut_ptr(), &mut size) != 0 {
        return String::new();
    }
    let wide: Vec<u16> = buf
        .chunks_exact(2)
        .map(|c| u16::from_le_bytes([c[0], c[1]]))
        .take_while(|&w| w != 0)
        .collect();
    OsString::from_wide(&wide).to_string_lossy().trim().to_string()
}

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
        let sub_name = OsString::from_wide(&name_buf[..nlen as usize]).to_string_lossy().into_owned();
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
    unsafe {
        scan_uninstall_hive(HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "machine", &mut seen, &mut out);
        scan_uninstall_hive(HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", "machine32", &mut seen, &mut out);
        // Enumerate loaded HKU SIDs for per-user apps (VS Code User, Teams, Discord, etc.)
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
            let sid = OsString::from_wide(&sid_buf[..nlen as usize]).to_string_lossy().into_owned();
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

// ── 5. Phase 25.15: Zero-PowerShell Windows Event Log Reader (OpenEventLogW / ReadEventLogW) ──

#[repr(C)]
struct EventLogRecord {
    length: u32,
    reserved: u32,
    record_number: u32,
    time_generated: u32,
    time_written: u32,
    event_id: u32,
    event_type: u16,
    num_strings: u16,
    event_category: u16,
    reserved_flags: u16,
    closing_record_number: u32,
    string_offset: u32,
    user_sid_length: u32,
    user_sid_offset: u32,
    data_length: u32,
    data_offset: u32,
}

/// Reads the most recent `max_events` records from a classic Windows Event Log channel
/// (`System`, `Application`, `Security`) using pure Win32 FFI — zero PowerShell spawned.
pub fn collect_event_logs_native(channel: &str, max_events: usize) -> Vec<serde_json::Value> {
    let mut out = Vec::new();
    let cap = max_events.clamp(1, 200);
    let wchan = to_wide(if channel.is_empty() { "System" } else { channel });
    unsafe {
        let hlog = OpenEventLogW(std::ptr::null(), wchan.as_ptr());
        if hlog == 0 {
            return out;
        }
        // EVENTLOG_BACKWARDS_READ (0x0008) | EVENTLOG_SEQUENTIAL_READ (0x0001)
        const FLAGS: u32 = 0x0009;
        let mut buf = vec![0u8; 65536];
        let mut bytes_read: u32 = 0;
        let mut min_needed: u32 = 0;
        while out.len() < cap
            && ReadEventLogW(hlog, FLAGS, 0, buf.as_mut_ptr(), buf.len() as u32, &mut bytes_read, &mut min_needed) != 0
            && bytes_read > 0
        {
            let mut off = 0usize;
            while off + std::mem::size_of::<EventLogRecord>() <= bytes_read as usize && out.len() < cap {
                let rec = &*(buf.as_ptr().add(off) as *const EventLogRecord);
                if rec.length == 0 || off + (rec.length as usize) > bytes_read as usize {
                    break;
                }
                let src_ptr = buf.as_ptr().add(off + std::mem::size_of::<EventLogRecord>()) as *const u16;
                let source = from_wide_ptr(src_ptr);
                let mut msg_parts: Vec<String> = Vec::new();
                if rec.num_strings > 0 && (rec.string_offset as usize) < (rec.length as usize) {
                    let mut p = buf.as_ptr().add(off + rec.string_offset as usize) as *const u16;
                    let end = buf.as_ptr().add(off + rec.length as usize) as *const u16;
                    for _ in 0..rec.num_strings.min(8) {
                        if p >= end {
                            break;
                        }
                        let s = from_wide_ptr(p);
                        let step = s.encode_utf16().count() + 1;
                        if !s.trim().is_empty() {
                            msg_parts.push(s.trim().to_string());
                        }
                        p = p.add(step);
                    }
                }
                let level = match rec.event_type {
                    0x0001 => "Error",
                    0x0002 => "Warning",
                    0x0010 => "AuditFailure",
                    0x0008 => "AuditSuccess",
                    _ => "Information",
                };
                out.push(serde_json::json!({
                    "ts_epoch": rec.time_generated,
                    "level": level,
                    "source": source,
                    "id": rec.event_id & 0xFFFF,
                    "message": msg_parts.join(" | ").chars().take(600).collect::<String>(),
                }));
                off += rec.length as usize;
            }
        }
        CloseEventLog(hlog);
    }
    out
}
