//! One-time endpoint enrollment using a single-use Z9 enrollment token.

use super::config::{write_config, AgentConfig, EnrollResponse};
use crate::telemetry;
use reqwest::blocking::Client;
use std::fs;
use std::path::PathBuf;

pub fn enroll(
    client: &Client,
    server: String,
    token: String,
    config: PathBuf,
    pin_sha256: String,
    allow_remote_exec: bool,
    failover_urls: String,
) {
    let url = format!("{}/api/v56/rmm-agent/register", server.trim_end_matches('/'));
    let rep = telemetry::collect_telemetry();
    let body = serde_json::json!({
        "enroll_token": token,
        "hostname": rep.hostname,
        "os": rep.os,
        "os_version": rep.os_version,
        "arch": rep.arch,
        "agent_version": rep.agent_version,
        "serial": rep.serial_number,
        "manufacturer": rep.manufacturer,
        "model": rep.model,
        "form_factor": rep.form_factor,
        "allow_remote_exec": allow_remote_exec,
    });
    let resp: EnrollResponse = client
        .post(&url)
        .json(&body)
        .send()
        .expect("Failed to contact LAN NOC server")
        .json()
        .expect("Invalid JSON from LAN NOC server");
    if !resp.ok {
        eprintln!("Enrollment failed: {}", resp.error.unwrap_or_default());
        std::process::exit(1);
    }
    let parsed_failovers: Vec<String> = failover_urls
        .split(',')
        .map(|s| s.trim().trim_end_matches('/').to_string())
        .filter(|s| s.starts_with("http://") || s.starts_with("https://"))
        .collect();
    let cfg = AgentConfig {
        server: server.trim_end_matches('/').to_string(),
        failover_urls: parsed_failovers,
        agent_id: resp.agent_id.expect("missing agent_id"),
        agent_token: resp.agent_token.expect("missing agent_token"),
        signing_key: resp.signing_key.expect("missing signing_key"),
        server_ed25519_pubkey: resp.ed25519_pubkey.unwrap_or_default(),
        pin_sha256,
        allow_remote_exec,
        poll_interval_sec: resp.poll_interval_sec.unwrap_or(30),
    };
    if let Some(parent) = config.parent() {
        let _ = fs::create_dir_all(parent);
    }
    write_config(&config, &serde_json::to_string_pretty(&cfg).unwrap())
        .expect("Failed to write config.json");
    println!("Enrolled successfully as {} (remote_exec={})", cfg.agent_id, cfg.allow_remote_exec);
}
