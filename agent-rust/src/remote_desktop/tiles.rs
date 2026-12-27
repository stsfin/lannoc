//! Shared Remote Desktop helpers used by both Windows and macOS helpers:
//! quality profiles, FNV-1a frame hashing, and 64x64 dirty-tile JPEG encoding.

use base64::Engine as _;
use jpeg_encoder::{ColorType, Encoder};

/// `(largest_width, jpeg_quality)` for a quality level: 0 low, 1 balanced (default), 2 high, 3 full.
/// A width of `0` means native resolution.
#[cfg_attr(not(any(windows, target_os = "macos")), allow(dead_code))]
pub(crate) fn quality_profile(level: u8) -> (usize, u8) {
    match level {
        0 => (1366, 55),
        2 => (2560, 85),
        3 => (0, 92),
        _ => (1920, 75),
    }
}

/// Fast 64-bit FNV-1a hash over an RGB24 or JPEG frame buffer for change detection.
#[cfg_attr(not(any(windows, target_os = "macos")), allow(dead_code))]
pub(crate) fn frame_hash(buf: &[u8]) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    let mut chunks = buf.chunks_exact(8);
    for c in &mut chunks {
        h = (h ^ u64::from_le_bytes([c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7]]))
            .wrapping_mul(0x0100_0000_01b3);
    }
    for b in chunks.remainder() {
        h = (h ^ *b as u64).wrapping_mul(0x0100_0000_01b3);
    }
    h
}

/// Compare `prev` and `curr` RGB24 frames in 64x64 tiles and JPEG-encode only the changed tiles.
/// Returns `None` when nothing changed, dimensions mismatch, or more than 35% of tiles (capped at 96)
/// changed — in which case the caller sends a full frame.
#[cfg_attr(not(any(windows, target_os = "macos")), allow(dead_code))]
pub(crate) fn encode_dirty_tiles(
    prev: &[u8],
    curr: &[u8],
    ow: usize,
    oh: usize,
    quality: u8,
) -> Option<Vec<serde_json::Value>> {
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
        if Encoder::new(&mut jpg, quality)
            .encode(&tile_rgb, tw as u16, th as u16, ColorType::Rgb)
            .is_ok()
        {
            out_tiles.push(serde_json::json!({
                "x": x0, "y": y0, "w": tw, "h": th,
                "b64": base64::engine::general_purpose::STANDARD.encode(&jpg),
            }));
        }
    }
    if out_tiles.is_empty() {
        None
    } else {
        Some(out_tiles)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quality_profile_maps_all_levels() {
        assert_eq!(quality_profile(0), (1366, 55));
        assert_eq!(quality_profile(1), (1920, 75));
        assert_eq!(quality_profile(2), (2560, 85));
        assert_eq!(quality_profile(3), (0, 92));
        assert_eq!(quality_profile(99), (1920, 75));
    }

    #[test]
    fn frame_hash_changes_on_single_byte_diff() {
        let a = vec![10u8; 64];
        let mut b = a.clone();
        assert_eq!(frame_hash(&a), frame_hash(&b));
        b[31] = 11;
        assert_ne!(frame_hash(&a), frame_hash(&b));
    }

    #[test]
    fn encode_dirty_tiles_emits_only_changed_tile() {
        let (w, h) = (128, 128);
        let prev = vec![20u8; w * h * 3];
        assert!(encode_dirty_tiles(&prev, &prev, w, h, 75).is_none());

        let mut curr = prev.clone();
        // Mutate a pixel inside tile (1, 0) -> x=64..128, y=0..64 (even coords so step_by(2) sees it).
        let idx = (2 * w + 66) * 3;
        curr[idx] = 200;
        let tiles = encode_dirty_tiles(&prev, &curr, w, h, 75).expect("expected 1 dirty tile");
        assert_eq!(tiles.len(), 1);
        assert_eq!(tiles[0]["x"], 64);
        assert_eq!(tiles[0]["y"], 0);
        assert_eq!(tiles[0]["w"], 64);
        assert_eq!(tiles[0]["h"], 64);
        assert!(!tiles[0]["b64"].as_str().unwrap_or("").is_empty());

        // Mutating all 4 tiles exceeds 35% threshold -> returns None for full frame.
        let all_changed = vec![200u8; w * h * 3];
        assert!(encode_dirty_tiles(&prev, &all_changed, w, h, 75).is_none());
    }
}
