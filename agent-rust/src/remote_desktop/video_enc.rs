//! Phase 24.9 / 31.1 — OS-Native Hardware H.264 (Media Foundation / VideoToolbox / VAAPI / NVENC)
//! & Royalty-Free VP8/VP9 Persistent Low-Latency Video Encoder Bridge (30 FPS default, up to 60 FPS).
//!
//! Zero GPL/patent link-time dependencies: dynamically probes OS-native hardware encoders
//! (`h264_mf`/`h264_nvenc`/`h264_qsv`/`h264_amf` on Windows, `h264_videotoolbox` on macOS,
//! `h264_vaapi`/`h264_nvenc`/`libvpx`/`libvpx-vp9` on Linux) and falls back cleanly to 64x64
//! dirty-tile JPEG streaming when unavailable.

#![allow(dead_code)]

use std::io::{Read, Write};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver};
use std::sync::Arc;
use std::time::Duration;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum VideoCodec {
    H264,
    Vp8,
    Vp9,
}

impl VideoCodec {
    pub fn as_str(&self) -> &'static str {
        match self {
            VideoCodec::H264 => "h264",
            VideoCodec::Vp8 => "vp8",
            VideoCodec::Vp9 => "vp9",
        }
    }
}

fn configure_no_window(cmd: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    #[cfg(not(windows))]
    {
        let _ = cmd;
    }
}

fn ffmpeg_bin() -> &'static str {
    #[cfg(target_os = "macos")]
    {
        for p in ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"] {
            if std::path::Path::new(p).exists() {
                return p;
            }
        }
    }
    "ffmpeg"
}

fn add_pre_input_args(cmd: &mut Command, encoder: &str) {
    if encoder == "h264_vaapi" {
        cmd.args(["-vaapi_device", "/dev/dri/renderD128"]);
    }
}

fn add_encoder_args(
    cmd: &mut Command,
    codec: VideoCodec,
    encoder: &str,
    crop_vf: Option<&str>,
    bitrate: &str,
    gop: Option<&str>,
) {
    match encoder {
        "h264_vaapi" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", &format!("{crop},format=nv12,hwupload")]);
            } else {
                cmd.args(["-vf", "format=nv12,hwupload"]);
            }
            cmd.args(["-c:v", encoder, "-b:v", bitrate, "-bf", "0"]);
        }
        "h264_nvenc" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args([
                "-c:v", encoder, "-pix_fmt", "yuv420p", "-b:v", bitrate,
                "-bf", "0", "-preset", "p1", "-tune", "ull", "-zerolatency", "1",
            ]);
        }
        "h264_qsv" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args([
                "-c:v", encoder, "-pix_fmt", "nv12", "-b:v", bitrate,
                "-bf", "0", "-preset", "veryfast", "-look_ahead", "0",
            ]);
        }
        "h264_amf" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args([
                "-c:v", encoder, "-pix_fmt", "nv12", "-b:v", bitrate,
                "-bf", "0", "-usage", "ultralowlatency", "-quality", "speed",
            ]);
        }
        "h264_mf" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args([
                "-c:v", encoder, "-pix_fmt", "nv12", "-b:v", bitrate,
                "-bf", "0", "-rate_control", "cbr", "-scenario", "display_remoting",
            ]);
        }
        "h264_videotoolbox" => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args([
                "-c:v", encoder, "-pix_fmt", "nv12", "-b:v", bitrate,
                "-bf", "0", "-realtime", "1", "-allow_sw", "0",
            ]);
        }
        _ => {
            if let Some(crop) = crop_vf {
                cmd.args(["-vf", crop]);
            }
            cmd.args(["-c:v", encoder, "-pix_fmt", "yuv420p", "-b:v", bitrate]);
            if codec == VideoCodec::H264 {
                cmd.args(["-bf", "0"]);
            } else {
                cmd.args(["-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1"]);
            }
        }
    }
    if let Some(g) = gop {
        cmd.args(["-g", g]);
    }
}

fn smoke_test_encoder(codec: VideoCodec, encoder: &str) -> bool {
    let mut cmd = Command::new(ffmpeg_bin());
    cmd.args(["-hide_banner", "-loglevel", "error"]);
    add_pre_input_args(&mut cmd, encoder);
    cmd.args(["-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.04", "-frames:v", "1"]);
    add_encoder_args(&mut cmd, codec, encoder, None, "500k", Some("1"));
    cmd.args(["-f", "null", "-"])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    configure_no_window(&mut cmd);
    cmd.status().map(|s| s.success()).unwrap_or(false)
}

/// Probe which OS-native / royalty-free video encoder is available on this host.
/// On Windows and macOS, tries the built-in OS H.264 encoder first (Media Foundation / VideoToolbox,
/// requiring zero external `ffmpeg` or DLLs). Falls back to `ffmpeg` if installed, or `None` to stay on 64x64 dirty tiles.
pub fn detect_hw_encoder(preferred: &str) -> Option<(VideoCodec, &'static str)> {
    let pref = preferred.trim().to_ascii_lowercase();
    if pref == "tiles" || pref == "jpeg" || pref.is_empty() {
        return None;
    }
    #[cfg(windows)]
    {
        if pref == "h264" || pref == "auto" {
            if let Some(name) = super::native_h264_win::probe_native_h264() {
                return Some((VideoCodec::H264, name));
            }
        }
    }
    #[cfg(target_os = "macos")]
    {
        if pref == "h264" || pref == "auto" {
            if let Some(name) = super::native_h264_mac::probe_native_h264() {
                return Some((VideoCodec::H264, name));
            }
        }
    }
    let mut cmd = Command::new(ffmpeg_bin());
    cmd.args(["-hide_banner", "-encoders"])
        .stdin(Stdio::null())
        .stderr(Stdio::null());
    configure_no_window(&mut cmd);
    let out = cmd.output().ok()?;
    if !out.status.success() {
        return None;
    }
    let list = String::from_utf8_lossy(&out.stdout);
    #[cfg(windows)]
    {
        if pref == "h264" || pref == "auto" {
            for cand in ["h264_nvenc", "h264_qsv", "h264_amf", "h264_mf"] {
                if list.contains(cand) && smoke_test_encoder(VideoCodec::H264, cand) {
                    return Some((VideoCodec::H264, cand));
                }
            }
        }
    }
    #[cfg(target_os = "macos")]
    {
        if (pref == "h264" || pref == "auto")
            && list.contains("h264_videotoolbox")
            && smoke_test_encoder(VideoCodec::H264, "h264_videotoolbox")
        {
            return Some((VideoCodec::H264, "h264_videotoolbox"));
        }
    }
    #[cfg(target_os = "linux")]
    {
        if pref == "h264" || pref == "auto" {
            for cand in ["h264_nvenc", "h264_vaapi", "h264_qsv"] {
                if list.contains(cand) && smoke_test_encoder(VideoCodec::H264, cand) {
                    return Some((VideoCodec::H264, cand));
                }
            }
        }
    }
    if (pref == "vp8" || pref == "auto")
        && list.contains("libvpx ")
        && smoke_test_encoder(VideoCodec::Vp8, "libvpx")
    {
        return Some((VideoCodec::Vp8, "libvpx"));
    }
    if (pref == "vp9" || pref == "auto")
        && list.contains("libvpx-vp9")
        && smoke_test_encoder(VideoCodec::Vp9, "libvpx-vp9")
    {
        return Some((VideoCodec::Vp9, "libvpx-vp9"));
    }
    None
}

/// Persistent low-latency hardware video encoder (Phase 31.1).
/// Keeps one `ffmpeg` child process open across frames so encoding takes a few milliseconds
/// instead of spawning a new process per frame, enabling smooth 30 FPS (or 60 FPS) streaming.
pub struct PersistentVideoEncoder {
    codec: VideoCodec,
    encoder: &'static str,
    width: usize,
    height: usize,
    fps: u8,
    bitrate_kbps: u32,
    #[cfg(windows)]
    native_win: Option<super::native_h264_win::NativeWinH264>,
    #[cfg(target_os = "macos")]
    native_mac: Option<super::native_h264_mac::NativeMacH264>,
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    rx: Option<Receiver<(Vec<u8>, bool)>>,
    /// Set by the reader thread when a frame had to be dropped (queue full).
    lost: Arc<AtomicBool>,
}

impl PersistentVideoEncoder {
    pub fn new(codec: VideoCodec, encoder: &'static str) -> Self {
        Self {
            codec,
            encoder,
            width: 0,
            height: 0,
            fps: 30,
            bitrate_kbps: 1500,
            #[cfg(windows)]
            native_win: None,
            #[cfg(target_os = "macos")]
            native_mac: None,
            child: None,
            stdin: None,
            rx: None,
            lost: Arc::new(AtomicBool::new(false)),
        }
    }

    pub fn encoder_name(&self) -> &'static str {
        self.encoder
    }

    pub fn codec(&self) -> VideoCodec {
        self.codec
    }

    fn is_native(&self) -> bool {
        matches!(self.encoder, "mf_h264_hw" | "mf_h264" | "vt_h264")
    }

    pub fn stop(&mut self) {
        #[cfg(windows)]
        {
            self.native_win.take();
        }
        #[cfg(target_os = "macos")]
        {
            self.native_mac.take();
        }
        self.stdin.take();
        self.rx.take();
        if let Some(mut ch) = self.child.take() {
            let _ = ch.kill();
            let _ = ch.wait();
        }
    }

    fn start(&mut self, w: usize, h: usize, fps: u8, bitrate_kbps: u32) -> bool {
        self.stop();
        let ew = w & !1;
        let eh = h & !1;
        if ew < 16 || eh < 16 {
            return false;
        }
        let fps_c = fps.clamp(8, 60);
        #[cfg(windows)]
        if matches!(self.encoder, "mf_h264_hw" | "mf_h264") {
            let prefer_hw = self.encoder == "mf_h264_hw";
            let Some(enc) = super::native_h264_win::NativeWinH264::new(w, h, fps_c, bitrate_kbps, prefer_hw) else {
                return false;
            };
            self.native_win = Some(enc);
            self.width = w;
            self.height = h;
            self.fps = fps_c;
            self.bitrate_kbps = bitrate_kbps;
            return true;
        }
        #[cfg(target_os = "macos")]
        if self.encoder == "vt_h264" {
            let Some(enc) = super::native_h264_mac::NativeMacH264::new(w, h, fps_c, bitrate_kbps) else {
                return false;
            };
            self.native_mac = Some(enc);
            self.width = w;
            self.height = h;
            self.fps = fps_c;
            self.bitrate_kbps = bitrate_kbps;
            return true;
        }
        let br = format!("{}k", bitrate_kbps.clamp(300, 8000));
        let size = format!("{w}x{h}");
        let fps_s = fps_c.to_string();
        let gop_s = (fps_c as u32 * 2).to_string();
        let fmt = match self.codec {
            VideoCodec::H264 => "h264",
            VideoCodec::Vp8 | VideoCodec::Vp9 => "ivf",
        };

        let crop = format!("crop={ew}:{eh}:0:0");
        let mut cmd = Command::new(ffmpeg_bin());
        cmd.args([
            "-hide_banner", "-loglevel", "error",
            "-fflags", "nobuffer", "-flags", "low_delay",
        ]);
        add_pre_input_args(&mut cmd, self.encoder);
        cmd.args([
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", &size, "-r", &fps_s, "-i", "pipe:0",
        ]);
        add_encoder_args(&mut cmd, self.codec, self.encoder, Some(&crop), &br, Some(&gop_s));
        cmd.args(["-f", fmt, "pipe:1"])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        configure_no_window(&mut cmd);

        let mut child = match cmd.spawn() {
            Ok(c) => c,
            Err(_) => return false,
        };
        let stdin = match child.stdin.take() {
            Some(s) => s,
            None => {
                let _ = child.kill();
                return false;
            }
        };
        let mut stdout = match child.stdout.take() {
            Some(o) => o,
            None => {
                let _ = child.kill();
                return false;
            }
        };
        let (tx, rx) = mpsc::sync_channel::<(Vec<u8>, bool)>(120);
        let codec = self.codec;
        self.lost.store(false, Ordering::SeqCst);
        let lost = self.lost.clone();
        std::thread::spawn(move || {
            if codec == VideoCodec::H264 {
                // Stream Annex-B H.264 access units split at SPS/IDR/non-IDR boundaries.
                let mut buf = Vec::with_capacity(65536);
                let mut tmp = [0u8; 16384];
                while let Ok(n) = stdout.read(&mut tmp) {
                    if n == 0 {
                        break;
                    }
                    buf.extend_from_slice(&tmp[..n]);
                    // Emit accumulated access unit whenever a new VCL/SPS start code arrives after existing data.
                    while let Some(pos) = find_next_au_boundary(&buf) {
                        let unit: Vec<u8> = buf.drain(..pos).collect();
                        if !unit.is_empty() {
                            let is_key = h264_has_idr(&unit);
                            // A full queue drops the frame; encode_all() then sees the gap and restarts the encoder.
                            if tx.try_send((unit, is_key)).is_err() {
                                lost.store(true, Ordering::SeqCst);
                            }
                        }
                    }
                    // Also flush if buffer already contains a complete frame slice and no more bytes are buffered.
                    if buf.len() >= 128 && h264_has_vcl(&buf) && n < tmp.len() {
                        let unit = std::mem::take(&mut buf);
                        let is_key = h264_has_idr(&unit);
                        if tx.try_send((unit, is_key)).is_err() {
                            lost.store(true, Ordering::SeqCst);
                        }
                    }
                }
            } else {
                // IVF stream (VP8/VP9): 32-byte header followed by [u32_le size][u64_le pts][payload].
                let mut hdr = [0u8; 32];
                if stdout.read_exact(&mut hdr).is_err() {
                    return;
                }
                let mut fhdr = [0u8; 12];
                let mut idx: u64 = 0;
                while stdout.read_exact(&mut fhdr).is_ok() {
                    let sz = u32::from_le_bytes([fhdr[0], fhdr[1], fhdr[2], fhdr[3]]) as usize;
                    if sz == 0 || sz > 8_000_000 {
                        break;
                    }
                    let mut frame = vec![0u8; sz];
                    if stdout.read_exact(&mut frame).is_err() {
                        break;
                    }
                    let is_key = idx == 0 || (codec == VideoCodec::Vp8 && (frame[0] & 0x01) == 0);
                    idx = idx.saturating_add(1);
                    if tx.try_send((frame, is_key)).is_err() {
                        lost.store(true, Ordering::SeqCst);
                    }
                }
            }
        });

        self.width = w;
        self.height = h;
        self.fps = fps_c;
        self.bitrate_kbps = bitrate_kbps;
        self.child = Some(child);
        self.stdin = Some(stdin);
        self.rx = Some(rx);
        true
    }

    /// Push one RGB24 frame and return `(encoded_bytes, is_keyframe)` if ready.
    pub fn encode(
        &mut self,
        rgb: &[u8],
        w: usize,
        h: usize,
        fps: u8,
        bitrate_kbps: u32,
    ) -> Option<(Vec<u8>, bool)> {
        if self.is_native() {
            return self.encode_all(rgb, w, h, fps, bitrate_kbps).pop();
        }
        if w == 0 || h == 0 || rgb.len() != w * h * 3 {
            return None;
        }
        let fps_c = fps.clamp(8, 60);
        if self.stdin.is_none() || self.width != w || self.height != h || self.fps != fps_c {
            if !self.start(w, h, fps_c, bitrate_kbps) {
                return None;
            }
        }
        if let Some(ref mut sin) = self.stdin {
            if sin.write_all(rgb).is_err() || sin.flush().is_err() {
                self.stop();
                return None;
            }
        }
        if let Some(ref rx) = self.rx {
            let mut latest = rx.recv_timeout(Duration::from_millis(80)).ok();
            while let Ok(more) = rx.try_recv() {
                latest = Some(more);
            }
            return latest;
        }
        None
    }
}

impl PersistentVideoEncoder {
    /// Push one RGB24 frame and return every encoded frame that is ready, in order. For an ordered
    /// stream (WebRTC or WebSocket) no frame may be skipped: each delta frame depends on the one before it.
    pub fn encode_all(
        &mut self,
        rgb: &[u8],
        w: usize,
        h: usize,
        fps: u8,
        bitrate_kbps: u32,
    ) -> Vec<(Vec<u8>, bool)> {
        let mut out = Vec::new();
        if w == 0 || h == 0 || rgb.len() != w * h * 3 {
            return out;
        }
        let fps_c = fps.clamp(8, 60);
        #[cfg(windows)]
        if matches!(self.encoder, "mf_h264_hw" | "mf_h264") {
            if self.native_win.is_none() || self.width != w || self.height != h || self.fps != fps_c {
                if !self.start(w, h, fps_c, bitrate_kbps) {
                    return out;
                }
            }
            if let Some(ref mut enc) = self.native_win {
                return enc.encode_frame(rgb, w, h);
            }
            return out;
        }
        #[cfg(target_os = "macos")]
        if self.encoder == "vt_h264" {
            if self.native_mac.is_none() || self.width != w || self.height != h || self.fps != fps_c {
                if !self.start(w, h, fps_c, bitrate_kbps) {
                    return out;
                }
            }
            if let Some(ref mut enc) = self.native_mac {
                return enc.encode_frame(rgb, w, h);
            }
            return out;
        }
        if self.lost.swap(false, Ordering::SeqCst) {
            // A frame was dropped: restart so the stream continues from a fresh keyframe.
            self.stop();
        }
        if self.stdin.is_none() || self.width != w || self.height != h || self.fps != fps_c {
            if !self.start(w, h, fps_c, bitrate_kbps) {
                return out;
            }
        }
        if let Some(ref mut sin) = self.stdin {
            if sin.write_all(rgb).is_err() || sin.flush().is_err() {
                self.stop();
                return out;
            }
        }
        if let Some(ref rx) = self.rx {
            if let Ok(first) = rx.recv_timeout(Duration::from_millis(80)) {
                out.push(first);
                while let Ok(more) = rx.try_recv() {
                    out.push(more);
                }
            }
        }
        out
    }
}

impl Drop for PersistentVideoEncoder {
    fn drop(&mut self) {
        self.stop();
    }
}

fn find_next_au_boundary(buf: &[u8]) -> Option<usize> {
    if buf.len() < 10 {
        return None;
    }
    let mut seen_vcl = false;
    let mut i = 0usize;
    while i + 4 < buf.len() {
        let sc = if buf[i] == 0 && buf[i + 1] == 0 && buf[i + 2] == 0 && buf[i + 3] == 1 {
            4
        } else if buf[i] == 0 && buf[i + 1] == 0 && buf[i + 2] == 1 {
            3
        } else {
            i += 1;
            continue;
        };
        let nalu_type = buf[i + sc] & 0x1F;
        if seen_vcl && matches!(nalu_type, 1 | 5 | 7 | 9) {
            return Some(i);
        }
        if matches!(nalu_type, 1 | 5) {
            seen_vcl = true;
        }
        i += sc + 1;
    }
    None
}

pub(crate) fn h264_has_idr(buf: &[u8]) -> bool {
    let mut i = 0usize;
    while i + 3 < buf.len() {
        if buf[i] == 0 && buf[i + 1] == 0 && buf[i + 2] == 1 {
            if (buf[i + 3] & 0x1F) == 5 || (buf[i + 3] & 0x1F) == 7 {
                return true;
            }
            i += 3;
        } else {
            i += 1;
        }
    }
    false
}

fn h264_has_vcl(buf: &[u8]) -> bool {
    let mut i = 0usize;
    while i + 3 < buf.len() {
        if buf[i] == 0 && buf[i + 1] == 0 && buf[i + 2] == 1 {
            let nt = buf[i + 3] & 0x1F;
            if nt == 1 || nt == 5 {
                return true;
            }
            i += 3;
        } else {
            i += 1;
        }
    }
    false
}

/// Encode a single RGB24 frame into an Annex-B H.264 NAL or raw VP8/VP9 keyframe chunk (fallback).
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
    let ew = w & !1;
    let eh = h & !1;
    if ew < 16 || eh < 16 {
        return None;
    }
    let size = format!("{w}x{h}");
    let br = format!("{}k", bitrate_kbps.clamp(250, 8000));
    let fmt = match codec {
        VideoCodec::H264 => "h264",
        VideoCodec::Vp8 | VideoCodec::Vp9 => "ivf",
    };
    let crop = format!("crop={ew}:{eh}:0:0");
    let mut cmd = Command::new(ffmpeg_bin());
    cmd.args(["-hide_banner", "-loglevel", "error"]);
    add_pre_input_args(&mut cmd, encoder);
    cmd.args([
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", &size, "-r", "30", "-i", "pipe:0",
        "-frames:v", "1",
    ]);
    add_encoder_args(
        &mut cmd,
        codec,
        encoder,
        Some(&crop),
        &br,
        if codec == VideoCodec::H264 { Some("1") } else { None },
    );
    cmd.args(["-f", fmt, "pipe:1"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    configure_no_window(&mut cmd);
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
    if matches!(codec, VideoCodec::Vp8 | VideoCodec::Vp9) {
        if out.stdout.len() > 44 && &out.stdout[0..4] == b"DKIF" {
            return Some(out.stdout[44..].to_vec());
        }
        return None;
    }
    Some(out.stdout)
}

#[cfg(test)]
mod tests {
    use super::{find_next_au_boundary, h264_has_idr, h264_has_vcl};

    #[test]
    fn h264_nal_helpers_detect_idr_vcl_and_boundaries() {
        // SPS (7) + IDR (5) followed by non-IDR (1)
        let stream = [
            0, 0, 0, 1, 0x67, 0x42, 0x00, 0x1e,
            0, 0, 0, 1, 0x65, 0x88, 0x84,
            0, 0, 0, 1, 0x41, 0x9a, 0x01,
        ];
        assert!(h264_has_idr(&stream));
        assert!(h264_has_vcl(&stream));
        assert_eq!(find_next_au_boundary(&stream), Some(15));
        assert!(!h264_has_idr(&[0, 0, 0, 1, 0x41, 0x00]));
        assert!(h264_has_idr(&[0, 0, 1, 0x65]));
    }
}
