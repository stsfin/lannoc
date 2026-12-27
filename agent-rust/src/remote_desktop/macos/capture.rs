//! macOS display enumeration, CoreGraphics capture, screencapture fallback, and dirty-tile JPEG encoding.
#![cfg(target_os = "macos")]

use base64::Engine as _;
use jpeg_encoder::{ColorType, Encoder};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU8, AtomicUsize, Ordering};
use std::sync::Mutex;

use super::ffi::{
    CFDataGetBytePtr, CFDataGetLength, CFRelease, CGDataProviderCopyData, CGDisplayBounds,
    CGDisplayCreateImage, CGGetActiveDisplayList, CGImageGetBitsPerPixel, CGImageGetBytesPerRow,
    CGImageGetDataProvider, CGImageGetHeight, CGImageGetWidth, CGImageRelease, CGMainDisplayID,
    CGRect,
};

/// Picture quality the operator picked: 0 low, 1 balanced (default), 2 high, 3 full.
pub(super) static RD_QUALITY: AtomicU8 = AtomicU8::new(1);
pub(super) static RD_MONITOR: AtomicUsize = AtomicUsize::new(0);
pub(super) static RD_MON_ORIGIN: Mutex<(i32, i32)> = Mutex::new((0, 0));

pub(super) fn quality_profile() -> (usize, u8) {
    match RD_QUALITY.load(Ordering::Relaxed) {
        0 => (1366, 55),
        2 => (2560, 85),
        3 => (0, 92),
        _ => (1920, 75),
    }
}

pub(super) fn list_displays() -> Vec<(u32, CGRect)> {
    // SAFETY: `ids` holds up to 16 display IDs and `cnt` is clamped to 16 before slicing.
    let main = unsafe { CGMainDisplayID() };
    let mut ids = [0u32; 16];
    let mut cnt: u32 = 0;
    let rc = unsafe { CGGetActiveDisplayList(16, ids.as_mut_ptr(), &mut cnt) };
    let mut out: Vec<(u32, CGRect)> = Vec::new();
    if rc == 0 && cnt > 0 {
        for &id in &ids[..(cnt as usize).min(16)] {
            let b = unsafe { CGDisplayBounds(id) };
            if b.size.width > 0.0 && b.size.height > 0.0 {
                out.push((id, b));
            }
        }
    }
    if out.is_empty() {
        out.push((main, unsafe { CGDisplayBounds(main) }));
    } else {
        out.sort_by(|a, b| {
            let pa = if a.0 == main { 0 } else { 1 };
            let pb = if b.0 == main { 0 } else { 1 };
            pa.cmp(&pb).then_with(|| (a.1.origin.x as i32).cmp(&(b.1.origin.x as i32)))
        });
    }
    out
}

/// Active display as RGB, shrunk by a whole-number factor for the quality level. Returns
/// (screen width, screen height in points, out w, out h, rgb, active_idx, displays).
#[allow(clippy::type_complexity)]
pub(super) fn capture_rgb() -> Option<(i32, i32, usize, usize, Vec<u8>, usize, Vec<(u32, CGRect)>)> {
    // SAFETY: `img` and `data` are checked for null and released on every exit path; `src` is bounded by `len`.
    unsafe {
        let disps = list_displays();
        let req_idx = RD_MONITOR.load(Ordering::Relaxed);
        let active_idx = if req_idx < disps.len() { req_idx } else { 0 };
        let (disp, b) = disps[active_idx];
        if let Ok(mut o) = RD_MON_ORIGIN.lock() {
            *o = (b.origin.x.round() as i32, b.origin.y.round() as i32);
        }
        let img = CGDisplayCreateImage(disp);
        if img.is_null() {
            return None;
        }
        let (w, h) = (CGImageGetWidth(img), CGImageGetHeight(img));
        let bpr = CGImageGetBytesPerRow(img);
        let bpp = CGImageGetBitsPerPixel(img);
        let data = CGDataProviderCopyData(CGImageGetDataProvider(img));
        if data.is_null() || bpp != 32 || w == 0 || h == 0 || w > 16384 || h > 16384 {
            if !data.is_null() {
                CFRelease(data);
            }
            CGImageRelease(img);
            return None;
        }
        let len = CFDataGetLength(data).max(0) as usize;
        let src = std::slice::from_raw_parts(CFDataGetBytePtr(data), len);
        let (max_w, _) = quality_profile();
        // Retina screens are 2x the point size: shrink by whole numbers, which keeps text sharp.
        let scale = if max_w > 0 && w > max_w { (w + max_w - 1) / max_w } else { 1 };
        let (ow, oh) = (w / scale, h / scale);
        if ow == 0 || oh == 0 {
            CFRelease(data);
            CGImageRelease(img);
            return None;
        }
        let mut rgb = vec![0u8; ow * oh * 3];
        let n = (scale * scale) as u32;
        // CGDisplayCreateImage gives 32-bit BGRA (little-endian, alpha first in the 32-bit word).
        for oy in 0..oh {
            for ox in 0..ow {
                let mut acc = [0u32; 3];
                for dy in 0..scale {
                    let row = (oy * scale + dy) * bpr + ox * scale * 4;
                    for dx in 0..scale {
                        let px = row + dx * 4;
                        if px + 2 < len {
                            acc[0] += src[px] as u32;
                            acc[1] += src[px + 1] as u32;
                            acc[2] += src[px + 2] as u32;
                        }
                    }
                }
                let o = (oy * ow + ox) * 3;
                rgb[o] = (acc[2] / n) as u8;
                rgb[o + 1] = (acc[1] / n) as u8;
                rgb[o + 2] = (acc[0] / n) as u8;
            }
        }
        CFRelease(data);
        CGImageRelease(img);
        let (pw, ph) = (b.size.width.round() as i32, b.size.height.round() as i32);
        Some((if pw > 0 { pw } else { w as i32 }, if ph > 0 { ph } else { h as i32 }, ow, oh, rgb, active_idx, disps))
    }
}

/// Fallback when CGDisplayCreateImage gives nothing (Apple is retiring it): macOS's own `screencapture`
/// tool, shrunk with `sips`. Slower, but needs only the same Screen Recording permission.
pub(super) fn capture_jpeg_fallback() -> Option<(i32, i32, Vec<u8>)> {
    let path = std::env::temp_dir().join(format!("lannoc-rd-{}.jpg", std::process::id()));
    let p = path.to_string_lossy().to_string();
    let ok = Command::new("/usr/sbin/screencapture")
        .args(["-x", "-m", "-t", "jpg", &p])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false);
    if !ok {
        return None;
    }
    let (max_w, _) = quality_profile();
    if max_w > 0 {
        let _ = Command::new("/usr/bin/sips")
            .args(["-Z", &max_w.to_string(), &p])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
    let bytes = std::fs::read(&path).ok()?;
    let _ = std::fs::remove_file(&path);
    // SAFETY: `CGDisplayBounds(CGMainDisplayID())` takes scalar display IDs only.
    let b = unsafe { CGDisplayBounds(CGMainDisplayID()) };
    Some((b.size.width.round() as i32, b.size.height.round() as i32, bytes))
}

pub(super) fn frame_hash(buf: &[u8]) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for c in buf.chunks(8) {
        let mut a = [0u8; 8];
        a[..c.len()].copy_from_slice(c);
        h = (h ^ u64::from_le_bytes(a)).wrapping_mul(0x0100_0000_01b3);
    }
    h
}

pub(super) fn encode_dirty_tiles(prev: &[u8], curr: &[u8], ow: usize, oh: usize, quality: u8) -> Option<Vec<serde_json::Value>> {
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
