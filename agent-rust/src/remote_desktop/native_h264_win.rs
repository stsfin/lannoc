//! Native Windows Media Foundation H.264 MFT encoder (zero external DLLs, zero `ffmpeg`).
//! Automatically selects hardware H.264 MFTs (NVIDIA NVENC, Intel QSV, AMD AMF) when available
//! and falls back to Windows' built-in Microsoft H.264 Video Encoder MFT.
#![cfg(windows)]

use std::sync::OnceLock;
use windows::core::{Interface, GUID, VARIANT};
use windows::Win32::Media::MediaFoundation::{
    ICodecAPI, IMFActivate, IMFMediaEventGenerator, IMFSample, IMFTransform, MFCreateMediaType,
    MFCreateMemoryBuffer, MFCreateSample, MFStartup, MFTEnumEx, MFVideoFormat_H264,
    MFVideoFormat_NV12, MFVideoInterlace_Progressive, MFMediaType_Video,
    MFT_CATEGORY_VIDEO_ENCODER, MFT_ENUM_FLAG_ASYNCMFT, MFT_ENUM_FLAG_HARDWARE,
    MFT_ENUM_FLAG_SORTANDFILTER, MFT_ENUM_FLAG_SYNCMFT, MFT_MESSAGE_COMMAND_FLUSH,
    MFT_MESSAGE_NOTIFY_BEGIN_STREAMING, MFT_MESSAGE_NOTIFY_END_OF_STREAM,
    MFT_MESSAGE_NOTIFY_START_OF_STREAM, MFT_OUTPUT_DATA_BUFFER, MFT_REGISTER_TYPE_INFO,
    MF_EVENT_FLAG_NONE, MF_E_TRANSFORM_NEED_MORE_INPUT, MF_E_TRANSFORM_STREAM_CHANGE,
    MF_MT_AVG_BITRATE, MF_MT_FRAME_RATE, MF_MT_FRAME_SIZE, MF_MT_INTERLACE_MODE,
    MF_MT_MAJOR_TYPE, MF_MT_MPEG2_PROFILE, MF_MT_SUBTYPE, MFSTARTUP_NOSOCKET,
    MF_TRANSFORM_ASYNC, MF_TRANSFORM_ASYNC_UNLOCK, MF_VERSION, eAVEncH264VProfile_Base,
    METransformHaveOutput, METransformNeedInput,
};
use windows::Win32::System::Com::{CoInitializeEx, CoTaskMemFree, COINIT_MULTITHREADED};

use super::video_enc::h264_has_idr;
use super::yuv::rgb24_to_nv12;

// CodecAPI GUIDs (from codecapi.h)
const CODECAPI_AV_LOW_LATENCY_MODE: GUID = GUID::from_u128(0x9c27891a_ed7a_40e1_88e8_b22727a024ee);
const CODECAPI_AV_ENC_MPV_GOP_SIZE: GUID = GUID::from_u128(0x95f31b26_95a4_41aa_9303_246a7fc6eef1);

static MF_INIT: OnceLock<bool> = OnceLock::new();

#[link(name = "kernel32")]
extern "system" {
    fn LoadLibraryExA(name: *const u8, file: isize, flags: u32) -> isize;
}

/// Windows Server without Media Foundation and the Windows "N" editions have no mfplat.dll. build.rs links it so that it is
/// looked up at the first call instead of at the start of the agent; that call must not happen when it is missing.
fn mf_installed() -> bool {
    // SAFETY: a NUL-terminated name; 0x800 = LOAD_LIBRARY_SEARCH_SYSTEM32.
    unsafe { LoadLibraryExA(b"mfplat.dll\0".as_ptr(), 0, 0x800) != 0 }
}

fn ensure_mf_started() -> bool {
    *MF_INIT.get_or_init(|| {
        if !mf_installed() {
            return false;
        }
        // SAFETY: Initializes COM (MTA) and Media Foundation once per process.
        unsafe {
            let _ = CoInitializeEx(None, COINIT_MULTITHREADED);
            MFStartup(MF_VERSION, MFSTARTUP_NOSOCKET).is_ok()
        }
    })
}

fn pack_u64(hi: u32, lo: u32) -> u64 {
    ((hi as u64) << 32) | (lo as u64)
}

pub(crate) struct NativeWinH264 {
    mft: IMFTransform,
    /// Made the transform. Shutting it down ends the transform, so that waits until the encoder is dropped.
    activate: Option<IMFActivate>,
    event_gen: Option<IMFMediaEventGenerator>,
    is_hw: bool,
    width: usize,
    height: usize,
    fps: u8,
    frame_idx: u64,
    out_buf_size: u32,
}

impl NativeWinH264 {
    pub(crate) fn new(w: usize, h: usize, fps: u8, bitrate_kbps: u32, prefer_hw: bool) -> Option<Self> {
        if !ensure_mf_started() {
            return None;
        }
        let ew = w & !1;
        let eh = h & !1;
        if ew < 16 || eh < 16 {
            return None;
        }
        let fps_c = fps.clamp(8, 60);
        let flags_order: &[u32] = if prefer_hw {
            &[
                (MFT_ENUM_FLAG_HARDWARE | MFT_ENUM_FLAG_SORTANDFILTER).0 as u32,
                (MFT_ENUM_FLAG_SYNCMFT | MFT_ENUM_FLAG_ASYNCMFT | MFT_ENUM_FLAG_SORTANDFILTER).0 as u32,
            ]
        } else {
            &[(MFT_ENUM_FLAG_SYNCMFT | MFT_ENUM_FLAG_ASYNCMFT | MFT_ENUM_FLAG_SORTANDFILTER).0 as u32]
        };

        for (pass_idx, &flags) in flags_order.iter().enumerate() {
            let is_hw = prefer_hw && pass_idx == 0;
            if let Some(enc) = Self::try_create(ew, eh, fps_c, bitrate_kbps, flags, is_hw) {
                return Some(enc);
            }
        }
        None
    }

    fn try_create(
        ew: usize,
        eh: usize,
        fps: u8,
        bitrate_kbps: u32,
        flags: u32,
        is_hw: bool,
    ) -> Option<Self> {
        let in_info = MFT_REGISTER_TYPE_INFO {
            guidMajorType: MFMediaType_Video,
            guidSubtype: MFVideoFormat_NV12,
        };
        let out_info = MFT_REGISTER_TYPE_INFO {
            guidMajorType: MFMediaType_Video,
            guidSubtype: MFVideoFormat_H264,
        };
        // SAFETY: `MFTEnumEx` allocates an array of `IMFActivate` pointers freed via `CoTaskMemFree`.
        unsafe {
            let mut activates_ptr: *mut Option<IMFActivate> = std::ptr::null_mut();
            let mut count: u32 = 0;
            if MFTEnumEx(
                MFT_CATEGORY_VIDEO_ENCODER,
                windows::Win32::Media::MediaFoundation::MFT_ENUM_FLAG(flags as i32),
                Some(&in_info),
                Some(&out_info),
                &mut activates_ptr,
                &mut count,
            )
            .is_err()
                || activates_ptr.is_null()
                || count == 0
            {
                if !activates_ptr.is_null() {
                    CoTaskMemFree(Some(activates_ptr.cast()));
                }
                return None;
            }
            // Taken out of the array, so that each is released; CoTaskMemFree frees only the array itself.
            let activates: Vec<Option<IMFActivate>> = (0..count as usize).map(|i| std::ptr::read(activates_ptr.add(i))).collect();
            CoTaskMemFree(Some(activates_ptr.cast()));
            let mut chosen: Option<Self> = None;
            for act in activates.into_iter().flatten() {
                if chosen.is_some() {
                    break; // never activated: the rest is released with the list
                }
                if let Ok(mft) = act.ActivateObject::<IMFTransform>() {
                    if let Some(mut enc) = Self::configure_mft(mft, ew, eh, fps, bitrate_kbps, is_hw) {
                        enc.activate = Some(act);
                        chosen = Some(enc);
                        continue;
                    }
                }
                let _ = act.ShutdownObject();
            }
            chosen
        }
    }

    unsafe fn configure_mft(
        mft: IMFTransform,
        ew: usize,
        eh: usize,
        fps: u8,
        bitrate_kbps: u32,
        is_hw: bool,
    ) -> Option<Self> {
        let mut is_async = false;
        if let Ok(attrs) = mft.GetAttributes() {
            if attrs.GetUINT32(&MF_TRANSFORM_ASYNC).unwrap_or(0) != 0 {
                if attrs.SetUINT32(&MF_TRANSFORM_ASYNC_UNLOCK, 1).is_err() {
                    return None;
                }
                is_async = true;
            }
        }
        let event_gen = if is_async {
            mft.cast::<IMFMediaEventGenerator>().ok()
        } else {
            None
        };
        if is_async && event_gen.is_none() {
            return None;
        }

        // Configure output type (H.264 Annex-B)
        let out_type = MFCreateMediaType().ok()?;
        out_type.SetGUID(&MF_MT_MAJOR_TYPE, &MFMediaType_Video).ok()?;
        out_type.SetGUID(&MF_MT_SUBTYPE, &MFVideoFormat_H264).ok()?;
        out_type
            .SetUINT32(&MF_MT_AVG_BITRATE, bitrate_kbps.clamp(300, 8000) * 1000)
            .ok()?;
        out_type.SetUINT32(&MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive.0 as u32).ok()?;
        out_type.SetUINT64(&MF_MT_FRAME_SIZE, pack_u64(ew as u32, eh as u32)).ok()?;
        out_type.SetUINT64(&MF_MT_FRAME_RATE, pack_u64(fps as u32, 1)).ok()?;
        let _ = out_type.SetUINT32(&MF_MT_MPEG2_PROFILE, eAVEncH264VProfile_Base.0 as u32);
        mft.SetOutputType(0, &out_type, 0).ok()?;

        // Configure input type (NV12)
        let in_type = MFCreateMediaType().ok()?;
        in_type.SetGUID(&MF_MT_MAJOR_TYPE, &MFMediaType_Video).ok()?;
        in_type.SetGUID(&MF_MT_SUBTYPE, &MFVideoFormat_NV12).ok()?;
        in_type.SetUINT32(&MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive.0 as u32).ok()?;
        in_type.SetUINT64(&MF_MT_FRAME_SIZE, pack_u64(ew as u32, eh as u32)).ok()?;
        in_type.SetUINT64(&MF_MT_FRAME_RATE, pack_u64(fps as u32, 1)).ok()?;
        mft.SetInputType(0, &in_type, 0).ok()?;

        // Best-effort low-latency & GOP tuning via ICodecAPI
        if let Ok(codec_api) = mft.cast::<ICodecAPI>() {
            let low_lat = VARIANT::from(true);
            let _ = codec_api.SetValue(&CODECAPI_AV_LOW_LATENCY_MODE, &low_lat);
            let gop = VARIANT::from((fps as u32) * 2);
            let _ = codec_api.SetValue(&CODECAPI_AV_ENC_MPV_GOP_SIZE, &gop);
        }

        let _ = mft.ProcessMessage(MFT_MESSAGE_NOTIFY_BEGIN_STREAMING, 0);
        let _ = mft.ProcessMessage(MFT_MESSAGE_NOTIFY_START_OF_STREAM, 0);

        let out_buf_size = mft
            .GetOutputStreamInfo(0)
            .map(|i| i.cbSize.max(256 * 1024))
            .unwrap_or(512 * 1024);

        Some(Self {
            mft,
            activate: None,
            event_gen,
            is_hw,
            width: ew,
            height: eh,
            fps,
            frame_idx: 0,
            out_buf_size,
        })
    }

    pub(crate) fn is_hardware(&self) -> bool {
        self.is_hw
    }

    pub(crate) fn encode_frame(&mut self, rgb: &[u8], src_w: usize, src_h: usize) -> Vec<(Vec<u8>, bool)> {
        let mut out = Vec::new();
        let sample = match self.make_nv12_sample(rgb, src_w, src_h) {
            Some(s) => s,
            None => return out,
        };
        // SAFETY: Drives the configured Media Foundation transform with a valid NV12 IMFSample.
        unsafe {
            if let Some(eg) = self.event_gen.clone() {
                // Async MFT loop: wait for NeedInput, feed one sample, then drain available HaveOutput events.
                let mut fed = false;
                for _ in 0..32 {
                    let Ok(ev) = eg.GetEvent(MF_EVENT_FLAG_NONE) else {
                        break;
                    };
                    let Ok(ev_type) = ev.GetType() else {
                        break;
                    };
                    if ev_type == METransformNeedInput.0 as u32 && !fed {
                        if self.mft.ProcessInput(0, &sample, 0).is_err() {
                            break;
                        }
                        fed = true;
                    } else if ev_type == METransformHaveOutput.0 as u32 {
                        if let Some(frame) = self.pull_one_output() {
                            out.push(frame);
                        }
                        if fed {
                            break;
                        }
                    }
                }
            } else {
                // Sync MFT: feed input then drain all ready output samples.
                if self.mft.ProcessInput(0, &sample, 0).is_err() {
                    return out;
                }
                for _ in 0..8 {
                    match self.pull_one_output() {
                        Some(frame) => out.push(frame),
                        None => break,
                    }
                }
            }
        }
        out
    }

    fn make_nv12_sample(&mut self, rgb: &[u8], src_w: usize, src_h: usize) -> Option<IMFSample> {
        let y_bytes = self.width * self.height;
        let uv_bytes = y_bytes / 2;
        let total = y_bytes + uv_bytes;
        // SAFETY: Allocates an MF memory buffer of size `total`, writes NV12 planes inside `Lock`/`Unlock`.
        unsafe {
            let buf = MFCreateMemoryBuffer(total as u32).ok()?;
            let mut ptr: *mut u8 = std::ptr::null_mut();
            buf.Lock(&mut ptr, None, None).ok()?;
            let slice = std::slice::from_raw_parts_mut(ptr, total);
            let (y_plane, uv_plane) = slice.split_at_mut(y_bytes);
            rgb24_to_nv12(rgb, src_w, src_h, self.width, self.height, y_plane, self.width, uv_plane, self.width);
            let _ = buf.Unlock();
            buf.SetCurrentLength(total as u32).ok()?;

            let sample = MFCreateSample().ok()?;
            sample.AddBuffer(&buf).ok()?;
            let dur = 10_000_000i64 / (self.fps.max(1) as i64);
            let ts = (self.frame_idx as i64).saturating_mul(dur);
            self.frame_idx = self.frame_idx.saturating_add(1);
            let _ = sample.SetSampleTime(ts);
            let _ = sample.SetSampleDuration(dur);
            Some(sample)
        }
    }

    unsafe fn pull_one_output(&mut self) -> Option<(Vec<u8>, bool)> {
        let info = self.mft.GetOutputStreamInfo(0).ok()?;
        let provides_samples = (info.dwFlags & 0x100) != 0 || (info.dwFlags & 0x200) != 0; // MFT_OUTPUT_STREAM_PROVIDES_SAMPLES | CAN_PROVIDE_SAMPLES
        let out_sample = if provides_samples {
            None
        } else {
            let s = MFCreateSample().ok()?;
            let b = MFCreateMemoryBuffer(self.out_buf_size.max(info.cbSize)).ok()?;
            s.AddBuffer(&b).ok()?;
            Some(s)
        };
        let mut odb = MFT_OUTPUT_DATA_BUFFER {
            dwStreamID: 0,
            pSample: std::mem::ManuallyDrop::new(out_sample),
            dwStatus: 0,
            pEvents: std::mem::ManuallyDrop::new(None),
        };
        let mut status: u32 = 0;
        let res = self.mft.ProcessOutput(0, std::slice::from_mut(&mut odb), &mut status);
        let sample_opt = std::mem::ManuallyDrop::into_inner(odb.pSample);
        let _events = std::mem::ManuallyDrop::into_inner(odb.pEvents);
        if let Err(e) = res {
            if e.code() == MF_E_TRANSFORM_STREAM_CHANGE {
                if let Ok(nt) = self.mft.GetOutputAvailableType(0, 0) {
                    let _ = self.mft.SetOutputType(0, &nt, 0);
                }
            }
            let _ = MF_E_TRANSFORM_NEED_MORE_INPUT;
            return None;
        }
        let sample = sample_opt?;
        let buf = sample.ConvertToContiguousBuffer().ok()?;
        let mut ptr: *mut u8 = std::ptr::null_mut();
        let mut cur_len: u32 = 0;
        buf.Lock(&mut ptr, None, Some(&mut cur_len)).ok()?;
        let bytes = if !ptr.is_null() && cur_len > 0 {
            std::slice::from_raw_parts(ptr, cur_len as usize).to_vec()
        } else {
            Vec::new()
        };
        let _ = buf.Unlock();
        if bytes.is_empty() {
            return None;
        }
        let is_key = h264_has_idr(&bytes);
        Some((bytes, is_key))
    }
}

impl Drop for NativeWinH264 {
    fn drop(&mut self) {
        // SAFETY: Signals end-of-stream and flushes the MFT cleanly before COM release.
        unsafe {
            let _ = self.mft.ProcessMessage(MFT_MESSAGE_NOTIFY_END_OF_STREAM, 0);
            let _ = self.mft.ProcessMessage(MFT_MESSAGE_COMMAND_FLUSH, 0);
            if let Some(act) = self.activate.take() {
                let _ = act.ShutdownObject();
            }
        }
    }
}

/// Smoke-test Windows Media Foundation H.264 encoding with a single 64x64 black frame.
/// Returns `"mf_h264_hw"` when a hardware MFT succeeds, `"mf_h264"` for the built-in software MFT, or `None`.
pub(crate) fn probe_native_h264() -> Option<&'static str> {
    let mut enc = NativeWinH264::new(64, 64, 30, 500, true)?;
    let black = vec![0u8; 64 * 64 * 3];
    for _ in 0..3 {
        let frames = enc.encode_frame(&black, 64, 64);
        if !frames.is_empty() {
            return Some(if enc.is_hardware() { "mf_h264_hw" } else { "mf_h264" });
        }
    }
    None
}
