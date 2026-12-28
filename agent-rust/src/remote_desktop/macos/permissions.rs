//! macOS Screen Recording and Accessibility TCC permission checks and prompts.
#![cfg(target_os = "macos")]

use std::ffi::c_void;
use std::process::{Command, Stdio};

use super::ffi::{
    kAXTrustedCheckOptionPrompt, kCFBooleanTrue, kCFTypeDictionaryKeyCallBacks,
    kCFTypeDictionaryValueCallBacks, AXIsProcessTrusted, AXIsProcessTrustedWithOptions,
    CFDictionaryCreate, CFRelease, CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess,
};

/// Which permissions are missing, as the viewer's guide expects them ("screen", "accessibility").
pub(super) fn missing_permissions(prompt: bool) -> Vec<&'static str> {
    let mut out = Vec::new();
    // SAFETY: CoreGraphics/ApplicationServices TCC check APIs; `opts` is released via `CFRelease` if non-null.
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
pub(super) fn open_screen_recording_settings() {
    let _ = Command::new("/usr/bin/open")
        .arg("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();
}

/// `lannoc-agent mac-perm-check`: prints the missing permissions (empty line when none). A process
/// only sees a newly granted Screen Recording permission after it restarts, so the waiting helper asks
/// a fresh process.
pub fn print_permission_check() {
    println!("{}", missing_permissions(false).join(","));
}

pub(super) fn fresh_permission_check() -> Option<Vec<String>> {
    let exe = std::env::current_exe().ok()?;
    let out = Command::new(exe)
        .arg("mac-perm-check")
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()?;
    let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
    Some(s.split(',').filter(|x| !x.is_empty()).map(|x| x.to_string()).collect())
}
