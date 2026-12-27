//! Windows service support for `lannoc-agent run`.
//!
//! * Started by the Service Control Manager, `run` becomes the LANNOCAgent service (LocalSystem,
//!   automatic start, restart on failure). Started any other way it runs in the foreground as before.
//! * A global mutex lets only one agent loop run at a time, so a scheduled-task copy and the service
//!   never poll the server side by side.
//! * Agents installed before 5.10.7 run as the SYSTEM scheduled task `LANNOCAgent`. That copy installs
//!   the service, starts it, checks it is running and only then deletes the task and exits; if any step
//!   fails it keeps running as a task, so an endpoint is never left without an agent.

#![cfg(windows)]

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, AtomicIsize, Ordering};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

pub const SERVICE_NAME: &str = "LANNOCAgent";
const DISPLAY_NAME: &str = "Z9 Control Center RMM Agent";
const DESCRIPTION: &str = "LAN NOC Zero-Trust RMM agent: outbound-only telemetry, signed scripts, updates and remote desktop.";
const MUTEX_NAME: &str = "Global\\LANNOCAgentRunLoop";

const SERVICE_WIN32_OWN_PROCESS: u32 = 0x10;
const SERVICE_STOPPED: u32 = 1;
const SERVICE_START_PENDING: u32 = 2;
const SERVICE_STOP_PENDING: u32 = 3;
const SERVICE_RUNNING: u32 = 4;
const SERVICE_ACCEPT_STOP: u32 = 0x1;
const SERVICE_ACCEPT_SHUTDOWN: u32 = 0x4;
const SERVICE_CONTROL_STOP: u32 = 1;
const SERVICE_CONTROL_INTERROGATE: u32 = 4;
const SERVICE_CONTROL_SHUTDOWN: u32 = 5;
const ERROR_FAILED_SERVICE_CONTROLLER_CONNECT: u32 = 1063;
const ERROR_SERVICE_ALREADY_RUNNING: u32 = 1056;
const ERROR_SERVICE_DOES_NOT_EXIST: u32 = 1060;
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[repr(C)]
struct ServiceTableEntryW {
    name: *mut u16,
    proc_: Option<unsafe extern "system" fn(u32, *mut *mut u16)>,
}

#[repr(C)]
#[derive(Default, Clone, Copy)]
struct ServiceStatus {
    service_type: u32,
    current_state: u32,
    controls_accepted: u32,
    win32_exit_code: u32,
    service_exit_code: u32,
    check_point: u32,
    wait_hint: u32,
}

#[repr(C)]
struct ScAction {
    kind: u32,
    delay_ms: u32,
}

#[repr(C)]
struct ServiceFailureActionsW {
    reset_period_sec: u32,
    reboot_msg: *mut u16,
    command: *mut u16,
    actions_count: u32,
    actions: *mut ScAction,
}

#[repr(C)]
struct ServiceDescriptionW {
    description: *mut u16,
}

#[repr(C)]
struct ServiceFailureActionsFlag {
    on_non_crash_failures: i32,
}

#[link(name = "advapi32")]
extern "system" {
    fn StartServiceCtrlDispatcherW(table: *const ServiceTableEntryW) -> i32;
    fn RegisterServiceCtrlHandlerExW(
        name: *const u16,
        handler: unsafe extern "system" fn(u32, u32, *mut std::ffi::c_void, *mut std::ffi::c_void) -> u32,
        ctx: *mut std::ffi::c_void,
    ) -> isize;
    fn SetServiceStatus(handle: isize, status: *const ServiceStatus) -> i32;
    fn OpenSCManagerW(machine: *const u16, db: *const u16, access: u32) -> isize;
    fn OpenServiceW(scm: isize, name: *const u16, access: u32) -> isize;
    fn CreateServiceW(
        scm: isize,
        name: *const u16,
        display: *const u16,
        access: u32,
        service_type: u32,
        start_type: u32,
        error_control: u32,
        binary_path: *const u16,
        load_order_group: *const u16,
        tag_id: *mut u32,
        dependencies: *const u16,
        start_name: *const u16,
        password: *const u16,
    ) -> isize;
    fn ChangeServiceConfigW(
        svc: isize,
        service_type: u32,
        start_type: u32,
        error_control: u32,
        binary_path: *const u16,
        load_order_group: *const u16,
        tag_id: *mut u32,
        dependencies: *const u16,
        start_name: *const u16,
        password: *const u16,
        display: *const u16,
    ) -> i32;
    fn ChangeServiceConfig2W(svc: isize, level: u32, info: *const std::ffi::c_void) -> i32;
    fn StartServiceW(svc: isize, argc: u32, argv: *const *const u16) -> i32;
    fn QueryServiceStatus(svc: isize, status: *mut ServiceStatus) -> i32;
    fn DeleteService(svc: isize) -> i32;
    fn CloseServiceHandle(h: isize) -> i32;
}

#[link(name = "kernel32")]
extern "system" {
    fn CreateMutexW(attrs: *const std::ffi::c_void, initial_owner: i32, name: *const u16) -> isize;
    fn WaitForSingleObject(h: isize, ms: u32) -> u32;
    fn ReleaseMutex(h: isize) -> i32;
    fn CloseHandle(h: isize) -> i32;
    fn GetLastError() -> u32;
    fn CreateEventW(attrs: *const std::ffi::c_void, manual_reset: i32, initial: i32, name: *const u16) -> isize;
    fn LoadLibraryA(name: *const u8) -> isize;
    fn GetProcAddress(hmod: isize, proc_name: *const u8) -> isize;
}

/// Set by the remote desktop helper when the operator presses Ctrl+Alt+Del (see win_rd.rs).
pub const SAS_EVENT_NAME: &str = "Global\\LANNOCSendSAS";

/// Sends Ctrl+Alt+Del for the remote desktop helper. Windows only accepts `SendSAS` from session 0
/// (a service): the helper runs in the user's session to see the screen, so it asks the agent through
/// a named event. The event gets the default security of a SYSTEM process (SYSTEM and Administrators).
pub fn start_sas_listener() {
    std::thread::spawn(|| {
        let name = wide(SAS_EVENT_NAME);
        // SAFETY: `name` and the `sas.dll` / `SendSAS` byte literals are NUL-terminated.
        // `SendSAS(BOOL AsUser)` has the exact `extern "system" fn(i32)` ABI documented in Win32 `sas.h`.
        // The event handle `ev` is closed before the thread exits.
        unsafe {
            let ev = CreateEventW(std::ptr::null(), 0, 0, name.as_ptr()); // auto-reset
            if ev == 0 {
                return;
            }
            let hmod = LoadLibraryA(b"sas.dll\0".as_ptr());
            let proc_addr = if hmod != 0 { GetProcAddress(hmod, b"SendSAS\0".as_ptr()) } else { 0 };
            if proc_addr == 0 {
                CloseHandle(ev);
                return;
            }
            let send_sas: extern "system" fn(i32) = std::mem::transmute(proc_addr);
            loop {
                if WaitForSingleObject(ev, 0xFFFF_FFFF) != 0 {
                    break;
                }
                send_sas(0);
            }
            CloseHandle(ev);
        }
    });
}

fn wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

/// Set by the service control handler; the agent loop checks it between polls.
pub static STOP: AtomicBool = AtomicBool::new(false);
static STATUS_HANDLE: AtomicIsize = AtomicIsize::new(0);
static SERVICE_CONFIG: OnceLock<PathBuf> = OnceLock::new();
static SERVICE_BODY: OnceLock<fn(&Path, &AtomicBool)> = OnceLock::new();

fn report(state: u32, exit_code: u32, wait_hint_ms: u32) {
    let handle = STATUS_HANDLE.load(Ordering::SeqCst);
    if handle == 0 {
        return;
    }
    let status = ServiceStatus {
        service_type: SERVICE_WIN32_OWN_PROCESS,
        current_state: state,
        controls_accepted: if state == SERVICE_RUNNING { SERVICE_ACCEPT_STOP | SERVICE_ACCEPT_SHUTDOWN } else { 0 },
        win32_exit_code: exit_code,
        service_exit_code: 0,
        check_point: 0,
        wait_hint: wait_hint_ms,
    };
    // SAFETY: `handle` came from `RegisterServiceCtrlHandlerExW` and `&status` is a valid `#[repr(C)]` struct.
    unsafe {
        SetServiceStatus(handle, &status);
    }
}

unsafe extern "system" fn control_handler(control: u32, _event: u32, _data: *mut std::ffi::c_void, _ctx: *mut std::ffi::c_void) -> u32 {
    match control {
        SERVICE_CONTROL_STOP | SERVICE_CONTROL_SHUTDOWN => {
            STOP.store(true, Ordering::SeqCst);
            report(SERVICE_STOP_PENDING, 0, 30_000);
            0
        }
        SERVICE_CONTROL_INTERROGATE => 0,
        _ => 120, // ERROR_CALL_NOT_IMPLEMENTED
    }
}

unsafe extern "system" fn service_main(_argc: u32, _argv: *mut *mut u16) {
    let name = wide(SERVICE_NAME);
    // SAFETY: `name` is NUL-terminated UTF-16 and `control_handler` matches the Win32 `LPHANDLER_FUNCTION_EX` ABI.
    let handle = RegisterServiceCtrlHandlerExW(name.as_ptr(), control_handler, std::ptr::null_mut());
    if handle == 0 {
        return;
    }
    STATUS_HANDLE.store(handle, Ordering::SeqCst);
    report(SERVICE_START_PENDING, 0, 10_000);
    // Running at once, even while an older task copy still holds the agent loop: the migration
    // waits for this state before it hands over.
    report(SERVICE_RUNNING, 0, 0);
    if let (Some(cfg), Some(body)) = (SERVICE_CONFIG.get(), SERVICE_BODY.get()) {
        if let Some(_lock) = SingleInstance::acquire(None, Some(&STOP)) {
            body(cfg, &STOP);
        }
    }
    report(SERVICE_STOPPED, 0, 0);
}

/// Hand the process to the Service Control Manager when it started us. Returns false when the
/// process was started some other way (console, scheduled task), so the caller runs in the foreground.
/// When it returns true the service has stopped and the process should exit.
pub fn run_as_service_if_started_by_scm(config: &Path, body: fn(&Path, &AtomicBool)) -> bool {
    let _ = SERVICE_CONFIG.set(config.to_path_buf());
    let _ = SERVICE_BODY.set(body);
    let mut name = wide(SERVICE_NAME);
    let table = [
        ServiceTableEntryW { name: name.as_mut_ptr(), proc_: Some(service_main) },
        ServiceTableEntryW { name: std::ptr::null_mut(), proc_: None },
    ];
    // SAFETY: `table` is null-terminated as required by `StartServiceCtrlDispatcherW` and `name` stays alive
    // for the entire blocking call.
    unsafe {
        if StartServiceCtrlDispatcherW(table.as_ptr()) != 0 {
            return true;
        }
        let e = GetLastError();
        if e != ERROR_FAILED_SERVICE_CONTROLLER_CONNECT {
            eprintln!("[lannoc-agent] StartServiceCtrlDispatcher failed: {e}");
        }
    }
    false
}

/// Global mutex: only one agent loop at a time. An abandoned mutex (the owner exited or crashed)
/// counts as acquired.
pub struct SingleInstance(isize);

impl SingleInstance {
    /// `timeout`: None waits until acquired or `stop` is set.
    pub fn acquire(timeout: Option<Duration>, stop: Option<&AtomicBool>) -> Option<SingleInstance> {
        let name = wide(MUTEX_NAME);
        // SAFETY: `name` is a NUL-terminated UTF-16 string; the returned handle `h` is either owned by the
        // returned `SingleInstance` (released and closed in `Drop`) or closed immediately on timeout/stop.
        let h = unsafe { CreateMutexW(std::ptr::null(), 0, name.as_ptr()) };
        if h == 0 {
            return Some(SingleInstance(0)); // cannot lock: run anyway, as before
        }
        let started = Instant::now();
        loop {
            // SAFETY: `h` is a valid Win32 mutex handle created above.
            let r = unsafe { WaitForSingleObject(h, 1000) };
            if r == 0 || r == 0x80 {
                return Some(SingleInstance(h));
            }
            let timed_out = timeout.map(|t| started.elapsed() >= t).unwrap_or(false);
            if stop.map(|s| s.load(Ordering::SeqCst)).unwrap_or(false) || timed_out {
                // SAFETY: `h` was not acquired, so close the handle without releasing ownership.
                unsafe { CloseHandle(h); }
                return None;
            }
        }
    }
}

impl Drop for SingleInstance {
    fn drop(&mut self) {
        if self.0 != 0 {
            // SAFETY: `self.0` is an acquired Win32 mutex handle owned exclusively by this guard.
            unsafe {
                ReleaseMutex(self.0);
                CloseHandle(self.0);
            }
        }
    }
}

fn hidden(cmd: &str, args: &[&str]) -> bool {
    Command::new(cmd)
        .args(args)
        .creation_flags(CREATE_NO_WINDOW)
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

fn scheduled_task_exists() -> bool {
    hidden("schtasks.exe", &["/Query", "/TN", SERVICE_NAME])
}

/// Create the LANNOCAgent service, or point an existing one at this exe, with automatic start
/// and restart on failure. Returns (service handle, created now).
///
/// # Safety
/// `scm` must be a valid Service Control Manager handle opened with `SC_MANAGER_CREATE_SERVICE`.
unsafe fn install_or_update_service(scm: isize, exe: &Path, config: &Path) -> Result<(isize, bool), String> {
    let name = wide(SERVICE_NAME);
    let display = wide(DISPLAY_NAME);
    let bin = wide(&format!("\"{}\" run --config \"{}\"", exe.display(), config.display()));
    const SERVICE_ALL_ACCESS: u32 = 0xF01FF;
    const SERVICE_AUTO_START: u32 = 2;
    const SERVICE_ERROR_NORMAL: u32 = 1;
    let mut created = false;
    let mut svc = OpenServiceW(scm, name.as_ptr(), SERVICE_ALL_ACCESS);
    if svc == 0 {
        let e = GetLastError();
        if e != ERROR_SERVICE_DOES_NOT_EXIST {
            return Err(format!("OpenService: {e}"));
        }
        svc = CreateServiceW(
            scm,
            name.as_ptr(),
            display.as_ptr(),
            SERVICE_ALL_ACCESS,
            SERVICE_WIN32_OWN_PROCESS,
            SERVICE_AUTO_START,
            SERVICE_ERROR_NORMAL,
            bin.as_ptr(),
            std::ptr::null(),
            std::ptr::null_mut(),
            std::ptr::null(),
            std::ptr::null(), // LocalSystem
            std::ptr::null(),
        );
        if svc == 0 {
            return Err(format!("CreateService: {}", GetLastError()));
        }
        created = true;
    } else {
        let local_system = wide("LocalSystem");
        if ChangeServiceConfigW(
            svc,
            SERVICE_WIN32_OWN_PROCESS,
            SERVICE_AUTO_START,
            SERVICE_ERROR_NORMAL,
            bin.as_ptr(),
            std::ptr::null(),
            std::ptr::null_mut(),
            std::ptr::null(),
            local_system.as_ptr(),
            std::ptr::null(),
            display.as_ptr(),
        ) == 0
        {
            let e = GetLastError();
            CloseServiceHandle(svc);
            return Err(format!("ChangeServiceConfig: {e}"));
        }
    }
    let mut desc = wide(DESCRIPTION);
    let d = ServiceDescriptionW { description: desc.as_mut_ptr() };
    ChangeServiceConfig2W(svc, 1, (&d as *const ServiceDescriptionW).cast());
    // Restart after 5 s, 10 s, then every 30 s; the failure count resets after a day.
    let mut actions = [
        ScAction { kind: 1, delay_ms: 5_000 },
        ScAction { kind: 1, delay_ms: 10_000 },
        ScAction { kind: 1, delay_ms: 30_000 },
    ];
    let fa = ServiceFailureActionsW {
        reset_period_sec: 86_400,
        reboot_msg: std::ptr::null_mut(),
        command: std::ptr::null_mut(),
        actions_count: actions.len() as u32,
        actions: actions.as_mut_ptr(),
    };
    ChangeServiceConfig2W(svc, 2, (&fa as *const ServiceFailureActionsW).cast());
    // Also restart when the process ends without reporting "stopped" (e.g. after a self-update).
    let flag = ServiceFailureActionsFlag { on_non_crash_failures: 1 };
    ChangeServiceConfig2W(svc, 4, (&flag as *const ServiceFailureActionsFlag).cast());
    Ok((svc, created))
}

/// Called by a foreground agent that holds the agent-loop lock. When this copy was started by the
/// old SYSTEM scheduled task, move to the service. Returns true when the service has taken over and
/// this process should exit (which releases the lock to the service).
pub fn migrate_from_scheduled_task(config: &Path) -> bool {
    if !scheduled_task_exists() {
        return false;
    }
    let exe = match std::env::current_exe() {
        Ok(p) => p,
        Err(_) => return false,
    };
    let config = std::fs::canonicalize(config).unwrap_or_else(|_| config.to_path_buf());
    let config_str = config.display().to_string();
    let config = PathBuf::from(config_str.trim_start_matches(r"\\?\"));
    // SAFETY: `scm` and `svc` handles are checked for non-zero and closed on every exit path;
    // `st` is a valid aligned `#[repr(C)]` `ServiceStatus` out-pointer.
    unsafe {
        // SC_MANAGER_CONNECT | SC_MANAGER_CREATE_SERVICE
        let scm = OpenSCManagerW(std::ptr::null(), std::ptr::null(), 0x0001 | 0x0002);
        if scm == 0 {
            eprintln!("[lannoc-agent] Service migration: OpenSCManager failed: {}", GetLastError());
            return false;
        }
        let (svc, created) = match install_or_update_service(scm, &exe, &config) {
            Ok(v) => v,
            Err(e) => {
                eprintln!("[lannoc-agent] Service migration: {e}");
                CloseServiceHandle(scm);
                return false;
            }
        };
        let started = StartServiceW(svc, 0, std::ptr::null()) != 0 || GetLastError() == ERROR_SERVICE_ALREADY_RUNNING;
        let mut running = false;
        if started {
            let until = Instant::now() + Duration::from_secs(20);
            while Instant::now() < until {
                let mut st = ServiceStatus::default();
                if QueryServiceStatus(svc, &mut st) != 0 && st.current_state == SERVICE_RUNNING {
                    running = true;
                    break;
                }
                std::thread::sleep(Duration::from_millis(500));
            }
        }
        if !running {
            eprintln!("[lannoc-agent] Service migration: the service did not start; staying a scheduled task.");
            if created {
                DeleteService(svc);
            }
            CloseServiceHandle(svc);
            CloseServiceHandle(scm);
            return false;
        }
        CloseServiceHandle(svc);
        CloseServiceHandle(scm);
    }
    // The service runs (and waits for our lock). Remove the task so it does not start again at boot.
    if !hidden("schtasks.exe", &["/Delete", "/TN", SERVICE_NAME, "/F"]) {
        eprintln!("[lannoc-agent] Service migration: could not delete the scheduled task; it will exit at once when it starts.");
    }
    eprintln!("[lannoc-agent] Moved to the {SERVICE_NAME} Windows service.");
    true
}

/// Restart helper after a self-update: the service restarts by itself (failure actions), this is
/// the fallback, and also covers agents still running as a scheduled task.
pub fn restart_command() -> &'static str {
    "Start-Sleep -Seconds 3; if (Get-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue) { Start-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue } else { Start-ScheduledTask -TaskName 'LANNOCAgent' }"
}

/// True when another copy of the agent loop is running and this one should not start.
pub fn service_is_running() -> bool {
    let name = wide(SERVICE_NAME);
    // SAFETY: `name` is NUL-terminated UTF-16; `scm` and `svc` handles are checked for non-zero and closed before returning.
    unsafe {
        let scm = OpenSCManagerW(std::ptr::null(), std::ptr::null(), 0x0001);
        if scm == 0 {
            return false;
        }
        let svc = OpenServiceW(scm, name.as_ptr(), 0x0004); // SERVICE_QUERY_STATUS
        let mut running = false;
        if svc != 0 {
            let mut st = ServiceStatus::default();
            running = QueryServiceStatus(svc, &mut st) != 0 && st.current_state == SERVICE_RUNNING;
            CloseServiceHandle(svc);
        }
        CloseServiceHandle(scm);
        running
    }
}
