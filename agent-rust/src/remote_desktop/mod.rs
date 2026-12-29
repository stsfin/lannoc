//! Remote Desktop helpers, shared tile/hash utilities, video encoding, and WebRTC transport.
//! Platform implementations live under `windows/` and `macos/`.

pub mod macos;
#[cfg(target_os = "macos")]
mod native_h264_mac;
#[cfg(windows)]
mod native_h264_win;
#[cfg(any(windows, target_os = "macos"))]
mod sos;
#[cfg(any(windows, target_os = "macos"))]
pub mod texts;
pub(crate) mod tiles;
pub mod video_enc;
pub mod webrtc;
pub mod windows;
pub(crate) mod yuv;
