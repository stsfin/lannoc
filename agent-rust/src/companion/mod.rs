//! Tech Companion loopback server and remote file manager helper (`fs-helper`).

pub mod fs_helper;
mod server;

pub use server::{pin_origins, privileged_account, run_companion_server, set_secret, DEFAULT_PORT};
