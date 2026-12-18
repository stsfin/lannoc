//! Phase 24.9 — OS-Native Hardware H.264 (Media Foundation / VideoToolbox) & Royalty-Free VP9 Encoder Bridge.
//!
//! Zero GPL/patent link-time dependencies: dynamically probes OS-native hardware encoders
//! (Windows Media Foundation `h264_mf` / macOS VideoToolbox `h264_videotoolbox` / Linux `libvpx-vp9`)
//! and falls back cleanly to 64x64 dirty-tile JPEG streaming when unavailable or on plain HTTP.

#![allow(dead_code)]

use std::io::Write;
use std::process::{Command, Stdio};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum VideoCodec {
    H264,
    Vp9,
}

impl VideoCodec {
    pub fn as_str(&self) -> &'static str {
        match self {
            VideoCodec::H264 => "h264",
            VideoCodec::Vp9 => "vp9",
        }
    }
}

/// Probe which OS-native / royalty-free video encoder is available on this host.
/// Returns `(codec, encoder_name)` if an encoder is ready, or `None` to stay on 64x64 dirty tiles.
pub fn detect_hw_encoder(preferred: &str) -> Option<(VideoCodec, &'static str)> {
    let pref = preferred.trim().to_ascii_lowercase();
    if pref == "tiles" || pref == "jpeg" || pref.is_empty() {
        return None;
    }
    let out = Command::new("ffmpeg")
        .args(["-hide_banner", "-encoders"])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    let list = String::from_utf8_lossy(&out.stdout);
    #[cfg(windows)]
    {
        if pref == "h264" || pref == "auto" {
            for cand in ["h264_mf", "h264_nvenc", "h264_qsv", "h264_amf"] {
                if list.contains(cand) {
                    return Some((VideoCodec::H264, cand));
                }
            }
        }
    }
    #[cfg(target_os = "macos")]
    {
        if (pref == "h264" || pref == "auto") && list.contains("h264_videotoolbox") {
            return Some((VideoCodec::H264, "h264_videotoolbox"));
        }
    }
    if (pref == "vp9" || pref == "auto") && list.contains("libvpx-vp9") {
        return Some((VideoCodec::Vp9, "libvpx-vp9"));
    }
    None
}

/// Encode a single RGB24 frame into an Annex-B H.264 NAL or raw VP9 keyframe chunk for WebCodecs VideoDecoder.
pub fn encode_frame_chunk(
    codec: VideoCodec,
    encoder: &str,
    rgb: &[u8],
    w: usize,
    h: usize,
    bitrate_kbps: u32,
) -> Option<Vec<u8>> {
    if w == 0 || h == 0 || rgb.len() != w * h * 3 {
        return None;
    }
    // H.264/VP9 YUV420p requires even dimensions.
    let ew = w & !1;
    let eh = h & !1;
    if ew < 16 || eh < 16 {
        return None;
    }
    let size = format!("{w}x{h}");
    let br = format!("{}k", bitrate_kbps.clamp(250, 8000));
    let fmt = match codec {
        VideoCodec::H264 => "h264",
        VideoCodec::Vp9 => "ivf",
    };
    let mut cmd = Command::new("ffmpeg");
    cmd.args([
        "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", &size, "-r", "15", "-i", "pipe:0",
        "-vf", &format!("crop={ew}:{eh}:0:0"),
        "-frames:v", "1",
        "-c:v", encoder,
        "-pix_fmt", "yuv420p",
        "-b:v", &br,
    ]);
    if codec == VideoCodec::H264 {
        cmd.args(["-bf", "0", "-g", "1"]);
    } else {
        cmd.args(["-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1"]);
    }
    cmd.args(["-f", fmt, "pipe:1"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let mut child = cmd.spawn().ok()?;
    if let Some(mut stdin) = child.stdin.take() {
        if stdin.write_all(rgb).is_err() {
            let _ = child.kill();
            return None;
        }
    }
    let out = child.wait_with_output().ok()?;
    if !out.status.success() || out.stdout.is_empty() {
        return None;
    }
    // For IVF-wrapped VP9 single frame, strip the 32-byte IVF file header + 12-byte frame header to get raw VP9 payload.
    if codec == VideoCodec::Vp9 {
        if out.stdout.len() > 44 && &out.stdout[0..4] == b"DKIF" {
            return Some(out.stdout[44..].to_vec());
        }
        return None;
    }
    Some(out.stdout)
}
