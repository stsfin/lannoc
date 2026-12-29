//! macOS asks every program that registered for it before it mounts a drive. While USB drives are blocked, the agent says no,
//! and it unmounts those that are mounted already. The file says what holds: "block", or "until <time>" for the 30 minutes.

use std::ffi::{c_char, c_void, CStr, CString};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

type Ref = *const c_void;
type Approval = extern "C" fn(Ref, *mut c_void) -> Ref;
type Appeared = extern "C" fn(Ref, *mut c_void);
type Unmounted = extern "C" fn(Ref, Ref, *mut c_void);

const FILE: &str = "/Library/Application Support/LAN-NOC/usb-block";
/// How often the file is read again, and drives that are still mounted are tried again.
const EVERY: Duration = Duration::from_secs(20);
const NOT_PERMITTED: i32 = 0xF8DA_0008_u32 as i32; // kDAReturnNotPermitted
/// kDADiskUnmountOptionDefault: only this volume. macOS hears "whole drive" only for the drive itself, not for a volume on it.
const THIS_VOLUME: u32 = 0;
const UTF8: u32 = 0x0800_0100;

#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    fn CFRelease(r: Ref);
    fn CFDictionaryGetValue(d: Ref, key: Ref) -> Ref;
    fn CFStringCreateWithCString(alloc: Ref, text: *const c_char, encoding: u32) -> Ref;
    fn CFStringGetCString(s: Ref, buf: *mut c_char, size: isize, encoding: u32) -> u8;
    fn CFRunLoopGetCurrent() -> Ref;
    fn CFRunLoopRunInMode(mode: Ref, seconds: f64, after_one: u8) -> i32;
    static kCFRunLoopDefaultMode: Ref;
}

#[link(name = "DiskArbitration", kind = "framework")]
extern "C" {
    fn DASessionCreate(alloc: Ref) -> Ref;
    fn DASessionScheduleWithRunLoop(session: Ref, run_loop: Ref, mode: Ref);
    fn DASessionUnscheduleFromRunLoop(session: Ref, run_loop: Ref, mode: Ref);
    fn DARegisterDiskMountApprovalCallback(session: Ref, matching: Ref, call: Approval, context: *mut c_void);
    fn DARegisterDiskAppearedCallback(session: Ref, matching: Ref, call: Appeared, context: *mut c_void);
    fn DADiskCopyDescription(disk: Ref) -> Ref;
    fn DADiskUnmount(disk: Ref, options: u32, call: Unmounted, context: *mut c_void);
    fn DADissenterCreate(alloc: Ref, status: i32, text: Ref) -> Ref;
    fn DADissenterGetStatus(dissenter: Ref) -> i32;
    static kDADiskDescriptionDeviceProtocolKey: Ref;
    static kDADiskDescriptionDeviceModelKey: Ref;
    static kDADiskDescriptionVolumeNameKey: Ref;
    static kDADiskDescriptionVolumePathKey: Ref;
}

/// Does the text of the file block at this time?
fn blocks(text: &str, now: u64) -> bool {
    match text.trim().strip_prefix("until ") {
        Some(t) => t.trim().parse::<u64>().map_or(true, |t| now >= t),
        None => text.trim() == "block",
    }
}

fn blocked() -> bool {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    std::fs::read_to_string(FILE).is_ok_and(|t| blocks(&t, now))
}

/// (protocol, name to show, is mounted)
fn about(disk: Ref) -> Option<(String, String, bool)> {
    // SAFETY: the description is ours to release; its values live as long as it does, and are strings for these keys.
    unsafe {
        let d = DADiskCopyDescription(disk);
        if d.is_null() {
            return None;
        }
        let text = |key: Ref| {
            let v = CFDictionaryGetValue(d, key);
            let mut buf = [0 as c_char; 256];
            if v.is_null() || CFStringGetCString(v, buf.as_mut_ptr(), buf.len() as isize, UTF8) == 0 {
                return String::new();
            }
            CStr::from_ptr(buf.as_ptr()).to_string_lossy().trim().to_string()
        };
        let name = format!("{} {}", text(kDADiskDescriptionDeviceModelKey), text(kDADiskDescriptionVolumeNameKey)).trim().to_string();
        let out = (text(kDADiskDescriptionDeviceProtocolKey), name, !CFDictionaryGetValue(d, kDADiskDescriptionVolumePathKey).is_null());
        CFRelease(d);
        Some(out)
    }
}

/// The test on GitHub's Mac has no USB drive and uses a disk image, found by its name: macOS has images of its own.
fn is_blocked_kind(protocol: &str, name: &str) -> bool {
    protocol == "USB" || (cfg!(test) && std::env::var("Z9_USB_TEST_NAME").is_ok_and(|n| !n.is_empty() && name.ends_with(&n)))
}

extern "C" fn may_mount(disk: Ref, _: *mut c_void) -> Ref {
    let Some((protocol, name, _)) = about(disk) else { return std::ptr::null() };
    if !is_blocked_kind(&protocol, &name) || !blocked() {
        return std::ptr::null();
    }
    eprintln!("[lannoc-agent] Refused a USB drive: {name}");
    super::note_refused(name);
    let why = CString::new("USB drives are blocked on this Mac.").unwrap_or_default();
    // SAFETY: macOS releases the answer; the text is ours and is kept by it.
    unsafe {
        let text = CFStringCreateWithCString(std::ptr::null(), why.as_ptr(), UTF8);
        let no = DADissenterCreate(std::ptr::null(), NOT_PERMITTED, text);
        CFRelease(text);
        no
    }
}

extern "C" fn is_there(disk: Ref, _: *mut c_void) {
    let Some((protocol, name, mounted)) = about(disk) else { return };
    if cfg!(test) {
        eprintln!("there: protocol '{protocol}', name '{name}', mounted {mounted}");
    }
    if mounted && is_blocked_kind(&protocol, &name) && blocked() {
        // SAFETY: `unmounted` has the signature macOS calls, and needs no context.
        unsafe { DADiskUnmount(disk, THIS_VOLUME, unmounted, std::ptr::null_mut()) };
    }
}

/// `refusal` is null when it worked. A drive in use stays mounted and is tried again.
extern "C" fn unmounted(disk: Ref, refusal: Ref, _: *mut c_void) {
    let name = about(disk).map(|(_, name, _)| name).unwrap_or_default();
    if refusal.is_null() {
        eprintln!("[lannoc-agent] Unmounted a USB drive, they are blocked: {name}");
    } else {
        // SAFETY: macOS owns the refusal, and it is valid during this call.
        let status = unsafe { DADissenterGetStatus(refusal) };
        eprintln!("[lannoc-agent] A blocked USB drive is still mounted: {name}. macOS answered 0x{status:08X}. Trying again.");
    }
}

/// A new session hears of every drive that is there, so each round also finds those still mounted.
fn watch(rounds: Option<u32>) {
    let mut old: Ref = std::ptr::null();
    let mut done = 0;
    while rounds.is_none_or(|n| done < n) {
        done += 1;
        if old.is_null() && !std::path::Path::new(FILE).exists() {
            std::thread::sleep(EVERY); // never blocked here: nothing to answer
            continue;
        }
        // SAFETY: the sessions belong to this thread, and the new one answers before the old one goes.
        unsafe {
            let (here, session) = (CFRunLoopGetCurrent(), DASessionCreate(std::ptr::null()));
            if session.is_null() {
                std::thread::sleep(EVERY);
                continue;
            }
            DARegisterDiskMountApprovalCallback(session, std::ptr::null(), may_mount, std::ptr::null_mut());
            DARegisterDiskAppearedCallback(session, std::ptr::null(), is_there, std::ptr::null_mut());
            DASessionScheduleWithRunLoop(session, here, kCFRunLoopDefaultMode);
            if !old.is_null() {
                DASessionUnscheduleFromRunLoop(old, here, kCFRunLoopDefaultMode);
                CFRelease(old);
            }
            old = session;
            CFRunLoopRunInMode(kCFRunLoopDefaultMode, EVERY.as_secs_f64(), 0);
        }
    }
}

pub fn start() {
    std::thread::spawn(|| watch(None));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_file_says_what_holds() {
        assert!(blocks("block\n", 5));
        assert!(!blocks("", 5));
        assert!(!blocks("until 100\n", 99));
        assert!(blocks("until 100\n", 100));
        assert!(blocks("until soon", 5), "a broken file must not open the drives");
    }

    /// For the GitHub Mac (see rust-check.yml): answers macOS for 80 seconds, with a disk image in the place of a USB drive.
    #[test]
    #[ignore]
    fn answers_macos_for_a_while() {
        watch(Some(4));
    }
}
