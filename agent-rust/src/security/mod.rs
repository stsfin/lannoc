//! Security primitives for the Z9 Rust RMM agent:
//! - `signatures`: Ed25519 + HMAC-SHA256 verification and anti-replay guard
//! - `tls_pin`: TLS certificate / SPKI SHA-256 pinning for self-signed servers

pub mod signatures;
pub mod tls_pin;

pub use signatures::{
    sha256_hex, CommandPayload, ReplayGuard, SignedCommandEnvelope, SignedUninstallEnvelope,
    SignedUpdateEnvelope, UninstallPayload, UpdatePayload, MAX_COMMAND_TTL_SEC,
};
