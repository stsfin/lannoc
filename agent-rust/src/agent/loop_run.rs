//! Main outbound-only telemetry, failover, signed command, and self-update daemon loop.

use super::config::{primary_ip_towards, write_config, AgentConfig, TelemetryResponse};
use super::decoys::reconcile_decoy_ports;
use super::scans::run_builtin_scans;
use super::scripts::{run_command_in_background, RUNNING_COMMANDS};
use super::uninstall::spawn_signed_self_uninstall;
use super::update::{apply_signed_self_update, spawn_restart_after_update};
#[cfg(target_os = "macos")]
use super::update::renew_app_copy;
use super::wake::{start_wake_listener, WAKE_BASE, WAKE_NOW};
use crate::security::ReplayGuard;
use crate::telemetry;
use reqwest::blocking::Client;
use std::fs;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

#[cfg(unix)]
static NO_MIRROR: super::config::PackageMirrorSpec = super::config::PackageMirrorSpec { caches: Vec::new(), hosts: Vec::new() };

pub static NEVER_STOP: AtomicBool = AtomicBool::new(false);

/// The agent loop: telemetry, signed commands, updates. Returns when `stop` is set (service stop)
/// or after a signed uninstall.
pub fn run_agent(config: &std::path::Path, client: &Client, stop: &AtomicBool) {
    #[cfg(windows)]
    {
        crate::windows::tray::ensure_tray_icon_file();
        crate::windows::tray::hide_tray_window_at_sign_in();
        crate::windows::registry::ensure_safeboot_network_registered();
        crate::windows::tray::open_tray_folder();
        crate::windows::service::start_sas_listener();
    }
    // The Tech Companion file bridge is NOT started here: the agent runs as LocalSystem / root, and the
    // bridge reads and writes any path, so any local user could have used it to act as SYSTEM / root.
    // Technicians run it as themselves with `lannoc-agent companion` (see companion.rs).
    #[cfg(unix)]
    {
        // Older versions left it readable for every user of the computer (macOS).
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(config, fs::Permissions::from_mode(0o600));
    }
    #[cfg(target_os = "macos")]
    renew_app_copy();
    let raw = fs::read_to_string(config).expect("Failed to read agent config");
    let mut cfg: AgentConfig = serde_json::from_str(raw.trim_start_matches('\u{feff}')).expect("Invalid agent config JSON");
    // For the tray's "Request Remote Support": two computers may have the same name.
    #[cfg(windows)]
    let _ = std::process::Command::new("reg")
        .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "AgentId", "/t", "REG_SZ", "/d", &cfg.agent_id, "/f"])
        .output();
    let mut guard = ReplayGuard::new();
    let mut server_pool: Vec<String> = vec![cfg.server.trim_end_matches('/').to_string()];
    for u in &cfg.failover_urls {
        let cu = u.trim().trim_end_matches('/').to_string();
        if !cu.is_empty() && !server_pool.contains(&cu) {
            server_pool.push(cu);
        }
    }
    let mut active_idx: usize = 0;
    let mut consec_fail: u32 = 0;
    let mut ticks_on_standby: u32 = 0;
    start_wake_listener(client.clone(), cfg.agent_token.clone());
    #[cfg(target_os = "macos")]
    if crate::usb::MAC_BLOCK {
        crate::usb::start_mac_block();
    }

    while !stop.load(Ordering::SeqCst) {
        // Periodic failback check to Primary (index 0) when running on a Standby server
        if active_idx != 0 && ticks_on_standby >= 5 {
            let probe_url = format!("{}/api/health", server_pool[0]);
            if let Ok(r) = client.get(&probe_url).send() {
                if r.status().is_success() {
                    eprintln!("[lannoc-agent] Primary server {} recovered; failing back.", server_pool[0]);
                    active_idx = 0;
                    consec_fail = 0;
                    ticks_on_standby = 0;
                }
            }
        }
        let active_base = server_pool[active_idx].clone();
        if let Ok(mut b) = WAKE_BASE.lock() {
            *b = active_base.clone();
        }
        let tel_url = format!("{}/api/v56/rmm-agent/telemetry", active_base);
        let res_url = format!("{}/api/v56/rmm-agent/command-result", active_base);
        #[cfg(windows)]
        crate::windows::tray::send_tray_requests(client, active_base.as_str(), &cfg.agent_token);
        let report = telemetry::collect_telemetry();
        let mut report_json = serde_json::to_value(&report).unwrap_or_else(|_| serde_json::json!({}));
        if let Some(obj) = report_json.as_object_mut() {
            obj.insert("local_remote_exec".to_string(), serde_json::Value::Bool(cfg.allow_remote_exec));
            if let Some(cache) = super::update_cache::status() {
                obj.insert("update_cache".to_string(), cache);
            }
            // The address this endpoint uses towards the server, so the IP shown in RMM follows DHCP changes.
            if let Some(ip) = primary_ip_towards(&active_base) {
                obj.insert("ip".to_string(), serde_json::Value::String(ip));
            }
        }
        let mut delivered = false;
        if let Ok(resp) = client
            .post(&tel_url)
            .bearer_auth(&cfg.agent_token)
            .json(&report_json)
            .send()
        {
            if let Ok(parsed) = resp.json::<TelemetryResponse>() {
                delivered = true;
                consec_fail = 0;
                if active_idx != 0 {
                    ticks_on_standby = ticks_on_standby.saturating_add(1);
                }
                if parsed.ok {
                    // TOFU-pin server Ed25519 public key on first check-in if not already pinned.
                    if cfg.server_ed25519_pubkey.is_empty() && parsed.ed25519_pubkey.len() == 64 {
                        cfg.server_ed25519_pubkey = parsed.ed25519_pubkey.clone();
                        if let Ok(txt) = serde_json::to_string_pretty(&cfg) {
                            let _ = write_config(config, &txt);
                        }
                    }
                    if let Some(ref dc) = parsed.disk_config {
                        telemetry::set_disk_config(dc.clone());
                    }
                    reconcile_decoy_ports(client, &active_base, &cfg.agent_token, &parsed.decoy_ports, cfg.allow_remote_exec);
                    super::net_scan::reconcile(parsed.network_scan.as_ref(), client, &active_base, &cfg.agent_token);
                    crate::usb::reconcile_log(parsed.usb_log, client, &active_base, &cfg.agent_token);
                    // Both change this computer, so they need its own consent to that.
                    super::update_cache::reconcile(parsed.update_cache.as_ref().filter(|_| cfg.allow_remote_exec));
                    #[cfg(any(windows, target_os = "linux"))]
                    if let Some(ref hosts) = parsed.update_cache_host {
                        #[cfg(windows)]
                        use super::update_cache::use_cache;
                        #[cfg(target_os = "linux")]
                        use super::apt_cache::use_cache;
                        use_cache(if cfg.allow_remote_exec { hosts } else { "" });
                    }
                    #[cfg(unix)]
                    if let Some(ref mirror) = parsed.package_mirror {
                        super::mirror_clients::use_mirror(if cfg.allow_remote_exec { mirror } else { &NO_MIRROR });
                    }
                    #[cfg(windows)]
                    {
                        crate::windows::tray::update_windows_tray_status("online");
                        if let Some(ref tray) = parsed.windows_tray {
                            crate::windows::tray::sync_windows_tray_registry(tray);
                        }
                        if let Some(ref wpol) = parsed.windows_policy {
                            crate::windows::tray::sync_windows_uninstall_pin(wpol);
                        }
                    }
                    if let Some(uninst) = parsed.uninstall {
                        match guard.verify_uninstall(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &uninst) {
                            Ok(()) => {
                                eprintln!("[lannoc-agent] Verified signed uninstall directive; removing agent.");
                                spawn_signed_self_uninstall();
                                // A clean return: as a service this reports "stopped", so Windows does not
                                // restart the agent while the uninstaller removes it.
                                return;
                            }
                            Err(e) => eprintln!("[lannoc-agent] Rejected signed uninstall directive: {e}"),
                        }
                    }
                    if parsed.update.is_some() && RUNNING_COMMANDS.load(Ordering::SeqCst) > 0 {
                        eprintln!("[lannoc-agent] Update postponed: a command is still running.");
                    } else if let Some(upd) = parsed.update {
                        match guard.verify_update(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &upd) {
                            Ok(()) => {
                                match apply_signed_self_update(client, &upd.payload.download_url, &upd.payload.sha256) {
                                    Ok(true) => {
                                        eprintln!("[lannoc-agent] Updated to v{}; exiting for service restart.", upd.payload.version);
                                        spawn_restart_after_update();
                                        std::process::exit(0);
                                    }
                                    Ok(false) => eprintln!("[lannoc-agent] Already running the v{} build; nothing to update.", upd.payload.version),
                                    Err(e) => eprintln!("[lannoc-agent] Self-update to v{} failed: {e}", upd.payload.version),
                                }
                            }
                            Err(e) => eprintln!("[lannoc-agent] Update signature verification failed: {e}"),
                        }
                    }
                }
                if parsed.ok && !parsed.report_now.is_empty() {
                    run_builtin_scans(&parsed.report_now);
                }
                if parsed.ok && cfg.allow_remote_exec {
                    for env in parsed.commands {
                        match guard.verify_and_record(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &env) {
                            Ok(()) => run_command_in_background(
                                client,
                                &res_url,
                                &cfg.agent_token,
                                env.payload.cmd_id.clone(),
                                env.payload.shell.clone(),
                                env.payload.script.clone(),
                                env.payload.timeout_sec,
                            ),
                            Err(err) => {
                                let _ = client
                                    .post(&res_url)
                                    .bearer_auth(&cfg.agent_token)
                                    .json(&serde_json::json!({
                                        "cmd_id": env.payload.cmd_id,
                                        "exit_code": -2,
                                        "stdout": "",
                                        "stderr": format!("Zero-Trust verification rejected: {err}"),
                                        "duration_ms": 0,
                                    }))
                                    .send();
                            }
                        }
                    }
                }
            }
        }
        if !delivered {
            consec_fail = consec_fail.saturating_add(1);
            #[cfg(windows)]
            crate::windows::tray::update_windows_tray_status(if consec_fail >= 3 { "offline" } else { "degraded" });
            if server_pool.len() > 1 && consec_fail >= 3 {
                active_idx = (active_idx + 1) % server_pool.len();
                consec_fail = 0;
                ticks_on_standby = 0;
                eprintln!("[lannoc-agent] Failover -> switching active server to {}", server_pool[active_idx]);
            }
        }
        // Sleep in short steps so a service stop, or a wake from the server, is handled at once.
        let until = Instant::now() + Duration::from_secs(cfg.poll_interval_sec.max(10));
        while Instant::now() < until && !stop.load(Ordering::SeqCst) {
            if WAKE_NOW.swap(false, Ordering::SeqCst) {
                break;
            }
            std::thread::sleep(Duration::from_millis(250));
        }
    }
    if let Ok(mut b) = WAKE_BASE.lock() {
        b.clear();
    }
}

#[cfg(windows)]
pub fn run_agent_as_service(config: &std::path::Path, stop: &AtomicBool) {
    super::config::load_pin_from_config(config);
    let client = super::config::build_http_client();
    run_agent(config, &client, stop);
}
