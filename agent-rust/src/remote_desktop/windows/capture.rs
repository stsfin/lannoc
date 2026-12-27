//! Windows screen capture (GDI BitBlt/GetDIBits), monitor enumeration, and dirty-tile JPEG encoding.
#![cfg(windows)]

use base64::Engine as _;
use jpeg_encoder::{ColorType, Encoder};
use std::sync::atomic::{AtomicBool, AtomicU8, AtomicUsize, Ordering};
use std::sync::Mutex;

use super::ffi::{
    attach_input_desktop, BitBlt, BitmapInfo, BitmapInfoHeader, CreateCompatibleBitmap,
    CreateCompatibleDC, DeleteDC, DeleteObject, EnumDisplayMonitors, GetDC, GetDIBits,
    GetLastError, GetSystemMetrics, Rect, ReleaseDC, SelectObject,
};

/// Whether the last screen capture worked; reported so the operator sees why the picture is blank.
pub(super) static CAPTURE_OK: AtomicBool = AtomicBool::new(true);
/// Which step of the last capture failed, with its Windows error code ("" when it worked).
static CAPTURE_ERR: Mutex<String> = Mutex::new(String::new());
/// Picture quality the operator picked: 0 low, 1 balanced (default), 2 high, 3 full.
pub(super) static RD_QUALITY: AtomicU8 = AtomicU8::new(1);
pub(super) static RD_MONITOR: AtomicUsize = AtomicUsize::new(0);
pub(super) static RD_MON_ORIGIN: Mutex<(i32, i32)> = Mutex::new((0, 0));

pub(super) fn note_capture_err(step: &str) {
    // SAFETY: `GetLastError` reads thread-local error state with no pointer arguments.
    let code = unsafe { GetLastError() };
    if let Ok(mut e) = CAPTURE_ERR.lock() {
        *e = if step.is_empty() { String::new() } else { format!("{step} (error {code})") };
    }
}

pub(super) fn capture_err() -> String {
    CAPTURE_ERR.lock().map(|e| e.clone()).unwrap_or_default()
}

/// (largest width sent, JPEG quality) for the current quality level. 0 = native resolution.
pub(super) fn quality_profile() -> (i32, u8) {
    match RD_QUALITY.load(Ordering::Relaxed) {
        0 => (1366, 55),
        2 => (2560, 85),
        3 => (0, 92),
        _ => (1920, 75),
    }
}

extern "system" fn enum_mon_cb(_hmon: isize, _hdc: isize, rect: *const Rect, data: isize) -> i32 {
    if !rect.is_null() && data != 0 {
        // SAFETY: `rect` is provided by Win32 `EnumDisplayMonitors`; `data` points to `mons` on the caller's stack.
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

pub(super) fn list_monitors() -> Vec<(i32, i32, i32, i32)> {
    let mut mons: Vec<(i32, i32, i32, i32)> = Vec::new();
    // SAFETY: `mons` outlives the synchronous `EnumDisplayMonitors` callback.
    unsafe {
        EnumDisplayMonitors(0, std::ptr::null(), enum_mon_cb, &mut mons as *mut _ as isize);
    }
    if mons.is_empty() {
        // SAFETY: `GetSystemMetrics` takes scalar metric indices only.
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

/// Screen as RGB, shrunk by a whole-number factor when wider than the quality level allows.
/// Returns (screen w, screen h, out w, out h, rgb, active_idx, monitors).
#[allow(clippy::type_complexity)]
pub(super) fn capture_rgb() -> Option<(i32, i32, i32, i32, Vec<u8>, usize, Vec<(i32, i32, i32, i32)>)> {
    // SAFETY: All GDI handles (`hdc_screen`, `hdc_mem`, `hbmp`) are checked for non-zero and released on every exit path;
    // `bgra` is sized to `w * h * 4` bytes matching `BitmapInfoHeader` (32-bit top-down DIB).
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
        if blt_ok == 0 {
            note_capture_err(&format!(
                "{}BitBlt",
                if attach.is_empty() { String::new() } else { format!("{attach} failed, then ") }
            ));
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

pub(super) fn frame_hash(buf: &[u8]) -> u64 {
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
