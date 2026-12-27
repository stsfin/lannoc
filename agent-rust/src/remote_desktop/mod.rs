//! Remote Desktop helpers, shared tile/hash utilities, video encoding, and WebRTC transport.
//! Platform implementations live under `windows/` and `macos/`.

pub mod macos;
pub(crate) mod tiles;
pub mod video_enc;
pub mod webrtc;
pub mod windows;
