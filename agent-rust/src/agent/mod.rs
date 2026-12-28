//! Core RMM agent runtime: config, enrollment, telemetry loop, built-in scans, signed scripts,
//! self-update, self-uninstall, wake channel, decoy ports, and network scan.

#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub mod apple_cache;
pub mod apt_cache;
pub mod config;
pub mod decoys;
pub mod enroll;
pub mod loop_run;
#[cfg_attr(windows, allow(dead_code))]
pub mod mirror_clients;
pub mod net_scan;
pub mod package_mirror;
pub mod scans;
pub mod scripts;
pub mod uninstall;
pub mod update;
pub mod update_cache;
pub mod wake;

pub use config::{build_http_client, load_pin_from_config, server_and_token, usual_config};
pub use enroll::enroll;
pub use loop_run::{run_agent, NEVER_STOP};
#[cfg(windows)]
pub use loop_run::run_agent_as_service;
