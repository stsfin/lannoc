//! LAN NOC Native Rust Zero-Trust RMM Agent (Outbound-Only HTTPS).

mod collectors;
mod security;

use clap::{Parser, Subcommand};
use reqwest::blocking::Client;
use security::{ReplayGuard, SignedCommandEnvelope};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant};

#[derive(Parser)]
#[command(name = "lannoc-agent", version, about = "LAN NOC Zero-Trust Rust RMM Agent")]
struct Cli {
    #[command(subcommand)]
    cmd: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Enroll this endpoint with a single-use LAN NOC enrollment token
    Enroll {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        config: PathBuf,
        #[arg(long, default_value = "")]
        pin_sha256: String,
        /// Explicitly opt in to signed remote script execution (default: read_only_telemetry)
        #[arg(long, default_value_t = false)]
        allow_remote_exec: bool,
    },
    /// Run the outbound-only telemetry & signed command polling daemon
    Run {
        #[arg(long)]
        config: PathBuf,
    },
}

#[derive(Debug, Serialize, Deserialize)]
struct AgentConfig {
    server: String,
    agent_id: String,
    agent_token: String,
    signing_key: String,
    pin_sha256: String,
    allow_remote_exec: bool,
    poll_interval_sec: u64,
}

#[derive(Debug, Deserialize)]
struct EnrollResponse {
    ok: bool,
    agent_id: Option<String>,
    agent_token: Option<String>,
    signing_key: Option<String>,
    poll_interval_sec: Option<u64>,
    error: Option<String>,
}

#[derive(Debug, Deserialize)]
struct TelemetryResponse {
    ok: bool,
    #[serde(default)]
    commands: Vec<SignedCommandEnvelope>,
}

fn build_http_client() -> Client {
    Client::builder()
        .timeout(Duration::from_secs(20))
        .user_agent(concat!("LAN-NOC-Rust-Agent/", env!("CARGO_PKG_VERSION")))
        .build()
        .expect("Failed to build HTTPS client")
}

fn execute_signed_script(shell: &str, script: &str) -> (i32, String, String, u128) {
    let start = Instant::now();
    let output = match shell {
        "powershell" => Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script])
            .output(),
        _ => Command::new("bash").args(["-c", script]).output(),
    };
    let elapsed = start.elapsed().as_millis();
    match output {
        Ok(out) => (
            out.status.code().unwrap_or(-1),
            String::from_utf8_lossy(&out.stdout).to_string(),
            String::from_utf8_lossy(&out.stderr).to_string(),
            elapsed,
        ),
        Err(e) => (-1, String::new(), format!("Execution failed: {e}"), elapsed),
    }
}

fn main() {
    let cli = Cli::parse();
    let client = build_http_client();

    match cli.cmd {
        Commands::Enroll {
            server,
            token,
            config,
            pin_sha256,
            allow_remote_exec,
        } => {
            let url = format!("{}/api/v56/rmm-agent/register", server.trim_end_matches('/'));
            let rep = collectors::collect_telemetry();
            let body = serde_json::json!({
                "enroll_token": token,
                "hostname": rep.hostname,
                "os": rep.os,
                "os_version": rep.os_version,
                "arch": rep.arch,
                "agent_version": rep.agent_version,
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
            let cfg = AgentConfig {
                server: server.trim_end_matches('/').to_string(),
                agent_id: resp.agent_id.expect("missing agent_id"),
                agent_token: resp.agent_token.expect("missing agent_token"),
                signing_key: resp.signing_key.expect("missing signing_key"),
                pin_sha256,
                allow_remote_exec,
                poll_interval_sec: resp.poll_interval_sec.unwrap_or(30),
            };
            if let Some(parent) = config.parent() {
                let _ = fs::create_dir_all(parent);
            }
            fs::write(&config, serde_json::to_string_pretty(&cfg).unwrap())
                .expect("Failed to write config.json");
            println!("Enrolled successfully as {} (remote_exec={})", cfg.agent_id, cfg.allow_remote_exec);
        }
        Commands::Run { config } => {
            let raw = fs::read_to_string(&config).expect("Failed to read agent config");
            let cfg: AgentConfig = serde_json::from_str(&raw).expect("Invalid agent config JSON");
            let mut guard = ReplayGuard::new();
            let tel_url = format!("{}/api/v56/rmm-agent/telemetry", cfg.server);
            let res_url = format!("{}/api/v56/rmm-agent/command-result", cfg.server);

            loop {
                let report = collectors::collect_telemetry();
                if let Ok(resp) = client
                    .post(&tel_url)
                    .bearer_auth(&cfg.agent_token)
                    .json(&report)
                    .send()
                {
                    if let Ok(parsed) = resp.json::<TelemetryResponse>() {
                        if parsed.ok && cfg.allow_remote_exec {
                            for env in parsed.commands {
                                match guard.verify_and_record(&cfg.signing_key, &cfg.agent_id, &env) {
                                    Ok(()) => {
                                        let (code, stdout, stderr, ms) =
                                            execute_signed_script(&env.payload.shell, &env.payload.script);
                                        let _ = client
                                            .post(&res_url)
                                            .bearer_auth(&cfg.agent_token)
                                            .json(&serde_json::json!({
                                                "cmd_id": env.payload.cmd_id,
                                                "exit_code": code,
                                                "stdout": stdout,
                                                "stderr": stderr,
                                                "duration_ms": ms,
                                            }))
                                            .send();
                                    }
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
                std::thread::sleep(Duration::from_secs(cfg.poll_interval_sec.max(10)));
            }
        }
    }
}
