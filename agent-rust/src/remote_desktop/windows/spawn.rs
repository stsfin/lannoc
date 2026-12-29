//! Launching `lannoc-agent.exe rd-helper ...` as NT AUTHORITY\SYSTEM inside the active interactive
//! Windows session (Console or RDP) so `OpenInputDesktop` can capture BOTH the unlocked desktop
//! AND the Windows Lock Screen / Login Screen (`Winlogon`) + UAC prompts + `SendSAS` (Ctrl+Alt+Del).
#![cfg(windows)]

use super::ffi::to_wide;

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
unsafe fn spawn_under_winlogon(
    session: u32,
    app_exe: &std::path::Path,
    cmd: &str,
    desk_w: &mut [u16],
    wait_ms: u32,
) -> Result<u32, String> {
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
        fn AdjustTokenPrivileges(
            tok: isize,
            dis: i32,
            ns: *const TokenPriv,
            len: u32,
            prev: *mut std::ffi::c_void,
            ret: *mut u32,
        ) -> i32;
    }

    // SeDebugPrivilege on, to open winlogon.exe
    let mut tok: isize = 0;
    if OpenProcessToken(GetCurrentProcess(), 0x0020 | 0x0008, &mut tok) != 0 {
        let name = to_wide("SeDebugPrivilege");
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
        si.w_show_window = 0; // SW_HIDE
        si.attr_list = list;
        let app_w = to_wide(&app_exe.to_string_lossy());
        let mut cmd_w = to_wide(cmd);
        let mut pi: SpawnProcessInformation = std::mem::zeroed();
        // EXTENDED_STARTUPINFO_PRESENT | DETACHED_PROCESS (avoids Windows Terminal wt.exe popup on Win11/Server 2025)
        if CreateProcessW(
            app_w.as_ptr(),
            cmd_w.as_mut_ptr(),
            std::ptr::null(),
            std::ptr::null(),
            0,
            0x0008_0000 | 0x0000_0008,
            std::ptr::null(),
            std::ptr::null(),
            &si,
            &mut pi,
        ) == 0
        {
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

/// `hop_cmd`: the arguments of `rd-spawn ... --no-hop`, used when this process sits in a job object that
/// forbids starting processes in another session (PowerShell `Start-Process -Wait` puts its child in one).
pub fn spawn_rd_helper_in_active_session(args_tail: &str, hop_cmd: Option<&str>) -> Result<u32, String> {
    spawn_rd_helper_in_session(None, args_tail, hop_cmd)
}

/// `wanted`: the Windows session to start it in; None for the one that has the screen.
pub(super) fn spawn_rd_helper_in_session(wanted: Option<u32>, args_tail: &str, hop_cmd: Option<&str>) -> Result<u32, String> {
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

    // SAFETY: All Win32 token/process/WTS handles and allocations are checked and freed on every exit path,
    // and `CreateProcessAsUserW` receives an explicit `exe_w` application path.
    unsafe {
        // Find active RDP or Console session ID (prefer non-zero WTSActive session)
        let mut target_sess: u32 = wanted.unwrap_or(0xFFFF_FFFF);
        let mut p_info: *mut WtsSessionInfoW = std::ptr::null_mut();
        let mut count: u32 = 0;
        if wanted.is_none() && WTSEnumerateSessionsW(0, 0, 1, &mut p_info, &mut count) != 0 && !p_info.is_null() {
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
            si.w_show_window = 0; // SW_HIDE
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
