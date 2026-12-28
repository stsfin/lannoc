//! Native macOS VideoToolbox H.264 encoder (zero Homebrew, zero `ffmpeg`, zero extra crates).
//! Uses macOS's built-in `VideoToolbox`, `CoreMedia`, and `CoreVideo` frameworks to hardware-encode
//! NV12 frames directly into Annex-B H.264 access units.
#![cfg(target_os = "macos")]

use std::ffi::c_void;
use std::sync::Mutex;

use super::yuv::rgb24_to_nv12;

type CFTypeRef = *const c_void;

const K_CM_VIDEO_CODEC_H264: u32 = 0x6176_6331; // 'avc1'
const K_CV_PIXEL_FORMAT_NV12: u32 = 0x3432_3076; // '420v' (420YpCbCr8BiPlanarVideoRange)
const K_CF_NUMBER_SINT32: isize = 3;

#[repr(C)]
#[derive(Clone, Copy)]
struct CMTime {
    value: i64,
    timescale: i32,
    flags: u32,
    epoch: i64,
}

#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    fn CFRelease(cf: CFTypeRef);
    fn CFNumberCreate(alloc: CFTypeRef, the_type: isize, value_ptr: *const c_void) -> CFTypeRef;
    fn CFArrayGetCount(arr: CFTypeRef) -> isize;
    fn CFArrayGetValueAtIndex(arr: CFTypeRef, idx: isize) -> CFTypeRef;
    fn CFDictionaryGetValueIfPresent(dict: CFTypeRef, key: CFTypeRef, value: *mut CFTypeRef) -> u8;
    static kCFBooleanTrue: CFTypeRef;
    static kCFBooleanFalse: CFTypeRef;
}

#[link(name = "CoreVideo", kind = "framework")]
extern "C" {
    fn CVPixelBufferCreate(
        alloc: CFTypeRef,
        width: usize,
        height: usize,
        pixel_format: u32,
        attrs: CFTypeRef,
        out: *mut CFTypeRef,
    ) -> i32;
    fn CVPixelBufferLockBaseAddress(buf: CFTypeRef, flags: u64) -> i32;
    fn CVPixelBufferUnlockBaseAddress(buf: CFTypeRef, flags: u64) -> i32;
    fn CVPixelBufferGetBaseAddressOfPlane(buf: CFTypeRef, plane: usize) -> *mut u8;
    fn CVPixelBufferGetBytesPerRowOfPlane(buf: CFTypeRef, plane: usize) -> usize;
    fn CVPixelBufferRelease(buf: CFTypeRef);
}

#[link(name = "CoreMedia", kind = "framework")]
extern "C" {
    fn CMTimeMake(value: i64, timescale: i32) -> CMTime;
    fn CMSampleBufferGetDataBuffer(sbuf: CFTypeRef) -> CFTypeRef;
    fn CMSampleBufferGetFormatDescription(sbuf: CFTypeRef) -> CFTypeRef;
    fn CMSampleBufferGetSampleAttachmentsArray(sbuf: CFTypeRef, create_if_necessary: u8) -> CFTypeRef;
    fn CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
        desc: CFTypeRef,
        idx: usize,
        ptr_out: *mut *const u8,
        size_out: *mut usize,
        count_out: *mut usize,
        nal_len_out: *mut i32,
    ) -> i32;
    fn CMBlockBufferGetDataPointer(
        bbuf: CFTypeRef,
        offset: usize,
        len_at_offset: *mut usize,
        total_len: *mut usize,
        data_ptr: *mut *const u8,
    ) -> i32;
    static kCMSampleAttachmentKey_NotSync: CFTypeRef;
}

#[link(name = "VideoToolbox", kind = "framework")]
extern "C" {
    fn VTCompressionSessionCreate(
        alloc: CFTypeRef,
        width: i32,
        height: i32,
        codec: u32,
        enc_spec: CFTypeRef,
        src_attrs: CFTypeRef,
        comp_alloc: CFTypeRef,
        cb: Option<extern "C" fn(*mut c_void, *mut c_void, i32, u32, CFTypeRef)>,
        refcon: *mut c_void,
        out: *mut CFTypeRef,
    ) -> i32;
    fn VTSessionSetProperty(session: CFTypeRef, key: CFTypeRef, value: CFTypeRef) -> i32;
    fn VTCompressionSessionPrepareToEncodeFrames(session: CFTypeRef) -> i32;
    fn VTCompressionSessionEncodeFrame(
        session: CFTypeRef,
        img_buf: CFTypeRef,
        pts: CMTime,
        dur: CMTime,
        frame_props: CFTypeRef,
        src_refcon: *mut c_void,
        info_flags_out: *mut u32,
    ) -> i32;
    fn VTCompressionSessionCompleteFrames(session: CFTypeRef, until_pts: CMTime) -> i32;
    fn VTCompressionSessionInvalidate(session: CFTypeRef);
    static kVTCompressionPropertyKey_RealTime: CFTypeRef;
    static kVTCompressionPropertyKey_AllowFrameReordering: CFTypeRef;
    static kVTCompressionPropertyKey_AverageBitRate: CFTypeRef;
    static kVTCompressionPropertyKey_MaxKeyFrameInterval: CFTypeRef;
    static kVTCompressionPropertyKey_ExpectedFrameRate: CFTypeRef;
    static kVTCompressionPropertyKey_ProfileLevel: CFTypeRef;
    static kVTProfileLevel_H264_Baseline_AutoLevel: CFTypeRef;
}

extern "C" fn vt_output_callback(
    refcon: *mut c_void,
    _src_refcon: *mut c_void,
    status: i32,
    _info_flags: u32,
    sbuf: CFTypeRef,
) {
    if status != 0 || refcon.is_null() || sbuf.is_null() {
        return;
    }
    // SAFETY: `refcon` points to the heap-allocated `Mutex<Vec<(Vec<u8>, bool)>>` owned by `NativeMacH264`
    // which outlives the `VTCompressionSession` (invalidated and released before `out_queue` is dropped).
    unsafe {
        let mut is_key = true;
        let attach = CMSampleBufferGetSampleAttachmentsArray(sbuf, 0);
        if !attach.is_null() && CFArrayGetCount(attach) > 0 {
            let dict = CFArrayGetValueAtIndex(attach, 0);
            if !dict.is_null() {
                let mut not_sync: CFTypeRef = std::ptr::null();
                if CFDictionaryGetValueIfPresent(dict, kCMSampleAttachmentKey_NotSync, &mut not_sync) != 0
                    && not_sync == kCFBooleanTrue
                {
                    is_key = false;
                }
            }
        }

        let mut annex_b = Vec::with_capacity(32768);
        if is_key {
            let fmt = CMSampleBufferGetFormatDescription(sbuf);
            if !fmt.is_null() {
                let mut ps_count: usize = 0;
                let mut nal_len: i32 = 4;
                if CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
                    fmt,
                    0,
                    std::ptr::null_mut(),
                    std::ptr::null_mut(),
                    &mut ps_count,
                    &mut nal_len,
                ) == 0
                {
                    for idx in 0..ps_count.min(4) {
                        let mut ptr: *const u8 = std::ptr::null();
                        let mut len: usize = 0;
                        if CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
                            fmt,
                            idx,
                            &mut ptr,
                            &mut len,
                            std::ptr::null_mut(),
                            std::ptr::null_mut(),
                        ) == 0
                            && !ptr.is_null()
                            && len > 0
                        {
                            annex_b.extend_from_slice(&[0, 0, 0, 1]);
                            annex_b.extend_from_slice(std::slice::from_raw_parts(ptr, len));
                        }
                    }
                }
            }
        }

        let bbuf = CMSampleBufferGetDataBuffer(sbuf);
        if bbuf.is_null() {
            return;
        }
        let mut total_len: usize = 0;
        let mut data_ptr: *const u8 = std::ptr::null();
        if CMBlockBufferGetDataPointer(bbuf, 0, std::ptr::null_mut(), &mut total_len, &mut data_ptr) != 0
            || data_ptr.is_null()
            || total_len < 4
        {
            return;
        }
        let raw = std::slice::from_raw_parts(data_ptr, total_len);
        let mut pos = 0usize;
        while pos + 4 <= raw.len() {
            let nalu_len = u32::from_be_bytes([raw[pos], raw[pos + 1], raw[pos + 2], raw[pos + 3]]) as usize;
            pos += 4;
            if nalu_len == 0 || pos + nalu_len > raw.len() {
                break;
            }
            annex_b.extend_from_slice(&[0, 0, 0, 1]);
            annex_b.extend_from_slice(&raw[pos..pos + nalu_len]);
            pos += nalu_len;
        }
        if !annex_b.is_empty() {
            let q = &*(refcon as *const Mutex<Vec<(Vec<u8>, bool)>>);
            if let Ok(mut g) = q.lock() {
                g.push((annex_b, is_key));
            }
        }
    }
}

pub(crate) struct NativeMacH264 {
    session: CFTypeRef,
    out_queue: Box<Mutex<Vec<(Vec<u8>, bool)>>>,
    width: usize,
    height: usize,
    fps: u8,
    frame_idx: i64,
}

// SAFETY: `NativeMacH264` is only accessed from the single RD frame-loop thread.
unsafe impl Send for NativeMacH264 {}

impl NativeMacH264 {
    pub(crate) fn new(w: usize, h: usize, fps: u8, bitrate_kbps: u32) -> Option<Self> {
        let ew = w & !1;
        let eh = h & !1;
        if ew < 16 || eh < 16 {
            return None;
        }
        let fps_c = fps.clamp(8, 60);
        let mut out_queue: Box<Mutex<Vec<(Vec<u8>, bool)>>> = Box::new(Mutex::new(Vec::new()));
        let refcon = (&mut *out_queue as *mut Mutex<Vec<(Vec<u8>, bool)>>).cast::<c_void>();
        let mut session: CFTypeRef = std::ptr::null();
        // SAFETY: Creates and configures a VideoToolbox H.264 compression session; `out_queue` is boxed
        // so its address stays stable until `Drop` invalidates and releases `session`.
        unsafe {
            let rc = VTCompressionSessionCreate(
                std::ptr::null(),
                ew as i32,
                eh as i32,
                K_CM_VIDEO_CODEC_H264,
                std::ptr::null(),
                std::ptr::null(),
                std::ptr::null(),
                Some(vt_output_callback),
                refcon,
                &mut session,
            );
            if rc != 0 || session.is_null() {
                return None;
            }
            let _ = VTSessionSetProperty(session, kVTCompressionPropertyKey_RealTime, kCFBooleanTrue);
            let _ = VTSessionSetProperty(session, kVTCompressionPropertyKey_AllowFrameReordering, kCFBooleanFalse);
            let _ = VTSessionSetProperty(
                session,
                kVTCompressionPropertyKey_ProfileLevel,
                kVTProfileLevel_H264_Baseline_AutoLevel,
            );
            let set_i32 = |key: CFTypeRef, val: i32| {
                let num = CFNumberCreate(std::ptr::null(), K_CF_NUMBER_SINT32, (&val as *const i32).cast());
                if !num.is_null() {
                    let _ = VTSessionSetProperty(session, key, num);
                    CFRelease(num);
                }
            };
            set_i32(kVTCompressionPropertyKey_AverageBitRate, (bitrate_kbps.clamp(300, 8000) * 1000) as i32);
            set_i32(kVTCompressionPropertyKey_ExpectedFrameRate, fps_c as i32);
            set_i32(kVTCompressionPropertyKey_MaxKeyFrameInterval, (fps_c as i32) * 2);

            if VTCompressionSessionPrepareToEncodeFrames(session) != 0 {
                VTCompressionSessionInvalidate(session);
                CFRelease(session);
                return None;
            }
        }
        Some(Self {
            session,
            out_queue,
            width: ew,
            height: eh,
            fps: fps_c,
            frame_idx: 0,
        })
    }

    pub(crate) fn encode_frame(&mut self, rgb: &[u8], src_w: usize, src_h: usize) -> Vec<(Vec<u8>, bool)> {
        let mut pbuf: CFTypeRef = std::ptr::null();
        // SAFETY: Allocates an NV12 `CVPixelBuffer`, writes planes within lock/unlock, encodes and flushes,
        // and releases `pbuf` before returning.
        unsafe {
            if CVPixelBufferCreate(
                std::ptr::null(),
                self.width,
                self.height,
                K_CV_PIXEL_FORMAT_NV12,
                std::ptr::null(),
                &mut pbuf,
            ) != 0
                || pbuf.is_null()
            {
                return Vec::new();
            }
            if CVPixelBufferLockBaseAddress(pbuf, 0) != 0 {
                CVPixelBufferRelease(pbuf);
                return Vec::new();
            }
            let y_ptr = CVPixelBufferGetBaseAddressOfPlane(pbuf, 0);
            let y_stride = CVPixelBufferGetBytesPerRowOfPlane(pbuf, 0);
            let uv_ptr = CVPixelBufferGetBaseAddressOfPlane(pbuf, 1);
            let uv_stride = CVPixelBufferGetBytesPerRowOfPlane(pbuf, 1);
            if !y_ptr.is_null() && !uv_ptr.is_null() && y_stride >= self.width && uv_stride >= self.width {
                let y_slice = std::slice::from_raw_parts_mut(y_ptr, y_stride * self.height);
                let uv_slice = std::slice::from_raw_parts_mut(uv_ptr, uv_stride * (self.height / 2));
                rgb24_to_nv12(rgb, src_w, src_h, self.width, self.height, y_slice, y_stride, uv_slice, uv_stride);
            }
            CVPixelBufferUnlockBaseAddress(pbuf, 0);

            let pts = CMTimeMake(self.frame_idx, self.fps.max(1) as i32);
            let dur = CMTimeMake(1, self.fps.max(1) as i32);
            self.frame_idx = self.frame_idx.saturating_add(1);
            let mut flags: u32 = 0;
            let rc = VTCompressionSessionEncodeFrame(
                self.session,
                pbuf,
                pts,
                dur,
                std::ptr::null(),
                std::ptr::null_mut(),
                &mut flags,
            );
            CVPixelBufferRelease(pbuf);
            if rc == 0 {
                let _ = VTCompressionSessionCompleteFrames(self.session, pts);
            }
        }
        self.out_queue
            .lock()
            .map(|mut g| std::mem::take(&mut *g))
            .unwrap_or_default()
    }
}

impl Drop for NativeMacH264 {
    fn drop(&mut self) {
        // SAFETY: Invalidates and releases the VideoToolbox session before `out_queue` is dropped.
        unsafe {
            VTCompressionSessionInvalidate(self.session);
            CFRelease(self.session);
        }
    }
}

/// Smoke-test macOS VideoToolbox H.264 encoding with a single 64x64 black frame.
pub(crate) fn probe_native_h264() -> Option<&'static str> {
    let mut enc = NativeMacH264::new(64, 64, 30, 500)?;
    let black = vec![0u8; 64 * 64 * 3];
    let frames = enc.encode_frame(&black, 64, 64);
    if !frames.is_empty() {
        Some("vt_h264")
    } else {
        None
    }
}
