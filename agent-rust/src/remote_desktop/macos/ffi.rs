//! macOS CoreFoundation, CoreGraphics, and ApplicationServices FFI declarations.
#![cfg(target_os = "macos")]

use std::ffi::c_void;
use std::time::{SystemTime, UNIX_EPOCH};

pub(super) type CFTypeRef = *const c_void;
pub(super) type CGImageRef = *const c_void;
pub(super) type CGEventRef = *const c_void;

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct CGPoint {
    pub x: f64,
    pub y: f64,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct CGSize {
    pub width: f64,
    pub height: f64,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct CGRect {
    pub origin: CGPoint,
    pub size: CGSize,
}

#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    pub(super) fn CFRelease(cf: CFTypeRef);
    pub(super) fn CFDataGetBytePtr(data: CFTypeRef) -> *const u8;
    pub(super) fn CFDataGetLength(data: CFTypeRef) -> isize;
    pub(super) fn CFDictionaryCreate(
        alloc: CFTypeRef,
        keys: *const CFTypeRef,
        values: *const CFTypeRef,
        n: isize,
        key_cb: *const c_void,
        val_cb: *const c_void,
    ) -> CFTypeRef;
    pub(super) static kCFTypeDictionaryKeyCallBacks: c_void;
    pub(super) static kCFTypeDictionaryValueCallBacks: c_void;
    pub(super) static kCFBooleanTrue: CFTypeRef;
}

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    pub(super) fn CGMainDisplayID() -> u32;
    pub(super) fn CGGetActiveDisplayList(max_displays: u32, active_displays: *mut u32, display_count: *mut u32) -> i32;
    pub(super) fn CGDisplayBounds(display: u32) -> CGRect;
    pub(super) fn CGDisplayCreateImage(display: u32) -> CGImageRef;
    pub(super) fn CGImageGetWidth(img: CGImageRef) -> usize;
    pub(super) fn CGImageGetHeight(img: CGImageRef) -> usize;
    pub(super) fn CGImageGetBytesPerRow(img: CGImageRef) -> usize;
    pub(super) fn CGImageGetBitsPerPixel(img: CGImageRef) -> usize;
    pub(super) fn CGImageGetDataProvider(img: CGImageRef) -> CFTypeRef;
    pub(super) fn CGDataProviderCopyData(provider: CFTypeRef) -> CFTypeRef;
    pub(super) fn CGImageRelease(img: CGImageRef);
    pub(super) fn CGPreflightScreenCaptureAccess() -> bool;
    pub(super) fn CGRequestScreenCaptureAccess() -> bool;
    pub(super) fn CGEventCreateMouseEvent(source: CFTypeRef, kind: u32, pos: CGPoint, button: u32) -> CGEventRef;
    pub(super) fn CGEventCreateKeyboardEvent(source: CFTypeRef, keycode: u16, down: bool) -> CGEventRef;
    pub(super) fn CGEventCreateScrollWheelEvent(source: CFTypeRef, units: u32, count: u32, wheel1: i32, ...) -> CGEventRef;
    pub(super) fn CGEventSetFlags(ev: CGEventRef, flags: u64);
    pub(super) fn CGEventSetIntegerValueField(ev: CGEventRef, field: u32, value: i64);
    pub(super) fn CGEventKeyboardSetUnicodeString(ev: CGEventRef, len: usize, chars: *const u16);
    pub(super) fn CGEventPost(tap: u32, ev: CGEventRef);
}

#[link(name = "ApplicationServices", kind = "framework")]
extern "C" {
    pub(super) fn AXIsProcessTrusted() -> bool;
    pub(super) fn AXIsProcessTrustedWithOptions(options: CFTypeRef) -> bool;
    pub(super) static kAXTrustedCheckOptionPrompt: CFTypeRef;
}

extern "C" {
    #[link_name = "geteuid"]
    pub(super) fn libc_geteuid() -> u32;
}

pub(super) fn now_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}
