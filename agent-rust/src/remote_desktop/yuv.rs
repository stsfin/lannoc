//! Fast BT.601 RGB24 -> NV12 color-space conversion shared by native Windows Media Foundation
//! and macOS VideoToolbox H.264 encoders.

/// Convert tightly packed RGB24 (`src_w` x `src_h`) into NV12 (Y plane + interleaved UV plane)
/// cropped to even dimensions (`out_w = src_w & !1`, `out_h = src_h & !1`).
#[cfg_attr(not(any(windows, target_os = "macos")), allow(dead_code))]
#[allow(clippy::too_many_arguments)]
pub(crate) fn rgb24_to_nv12(
    rgb: &[u8],
    src_w: usize,
    src_h: usize,
    out_w: usize,
    out_h: usize,
    dst_y: &mut [u8],
    y_stride: usize,
    dst_uv: &mut [u8],
    uv_stride: usize,
) {
    debug_assert!(out_w % 2 == 0 && out_h % 2 == 0);
    debug_assert!(out_w <= src_w && out_h <= src_h);
    debug_assert!(rgb.len() >= src_w * src_h * 3);
    debug_assert!(dst_y.len() >= out_h * y_stride);
    debug_assert!(dst_uv.len() >= (out_h / 2) * uv_stride);

    let src_stride = src_w * 3;
    // BT.601 studio swing (Y: 16..235, Cb/Cr: 16..240) — matches NV12 video range on Windows MF & macOS VT.
    for y in 0..out_h {
        let srow = &rgb[y * src_stride..y * src_stride + out_w * 3];
        let yrow = &mut dst_y[y * y_stride..y * y_stride + out_w];
        for x in 0..out_w {
            let p = x * 3;
            let r = srow[p] as i32;
            let g = srow[p + 1] as i32;
            let b = srow[p + 2] as i32;
            let luma = ((66 * r + 129 * g + 25 * b + 128) >> 8) + 16;
            yrow[x] = luma.clamp(0, 255) as u8;
        }
    }

    for cy in 0..(out_h / 2) {
        let row0 = &rgb[(cy * 2) * src_stride..(cy * 2) * src_stride + out_w * 3];
        let row1 = &rgb[(cy * 2 + 1) * src_stride..(cy * 2 + 1) * src_stride + out_w * 3];
        let uvrow = &mut dst_uv[cy * uv_stride..cy * uv_stride + out_w];
        for cx in 0..(out_w / 2) {
            let p0 = (cx * 2) * 3;
            let p1 = p0 + 3;
            let r = (row0[p0] as i32 + row0[p1] as i32 + row1[p0] as i32 + row1[p1] as i32 + 2) >> 2;
            let g = (row0[p0 + 1] as i32 + row0[p1 + 1] as i32 + row1[p0 + 1] as i32 + row1[p1 + 1] as i32 + 2) >> 2;
            let b = (row0[p0 + 2] as i32 + row0[p1 + 2] as i32 + row1[p0 + 2] as i32 + row1[p1 + 2] as i32 + 2) >> 2;
            let u = ((-38 * r - 74 * g + 112 * b + 128) >> 8) + 128;
            let v = ((112 * r - 94 * g - 18 * b + 128) >> 8) + 128;
            uvrow[cx * 2] = u.clamp(0, 255) as u8;
            uvrow[cx * 2 + 1] = v.clamp(0, 255) as u8;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::rgb24_to_nv12;

    #[test]
    fn rgb24_to_nv12_converts_black_white_and_respects_stride() {
        // 4x4 white image, with padded strides (y_stride=8, uv_stride=8).
        let rgb = vec![255u8; 4 * 4 * 3];
        let mut y = vec![0u8; 4 * 8];
        let mut uv = vec![0u8; 2 * 8];
        rgb24_to_nv12(&rgb, 4, 4, 4, 4, &mut y, 8, &mut uv, 8);
        assert_eq!(y[0], 235);
        assert_eq!(y[8], 235);
        assert_eq!(y[4], 0, "padding beyond width must remain untouched");
        assert_eq!(uv[0], 128);
        assert_eq!(uv[1], 128);

        // 2x2 pure black -> Y=16, U=128, V=128
        let black = vec![0u8; 2 * 2 * 3];
        let mut yb = vec![0u8; 4];
        let mut uvb = vec![0u8; 2];
        rgb24_to_nv12(&black, 2, 2, 2, 2, &mut yb, 2, &mut uvb, 2);
        assert_eq!(yb, [16, 16, 16, 16]);
        assert_eq!(uvb, [128, 128]);
    }
}
