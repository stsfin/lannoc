//! LAN NOC Native Rust Zero-Trust RMM Agent (Outbound-Only HTTPS).
//! Command line parsing and top-level dispatch only; implementation lives in `agent/`, `security/`,
//! `telemetry/`, `usb/`, `windows/`, `remote_desktop/`, and `companion/`.

mod agent;
mod companion;
mod remote_desktop;
mod security;
mod telemetry;
mod usb;
pub use companion::fs_helper;
pub use remote_desktop::macos as mac_rd;
#[cfg(any(windows, target_os = "macos"))]
pub use remote_desktop::texts as rd_texts;
pub use remote_desktop::video_enc;
pub use remote_desktop::webrtc as rd_webrtc;
pub use remote_desktop::windows as win_rd;
pub use security::tls_pin;
#[cfg(windows)]
mod windows;
#[cfg(windows)]
pub use windows::service as win_service;

use clap::{Parser, Subcommand};
use std::path::PathBuf;
#[cfg(windows)]
use std::time::Duration;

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
        /// Optional comma-separated Standby LAN NOC server URLs for Active-Passive HA Failover
        #[arg(long, default_value = "")]
        failover_urls: String,
    },
    /// Run the outbound-only telemetry & signed command polling daemon
    Run {
        #[arg(long)]
        config: PathBuf,
    },
    /// Show optional Windows System Tray (Notification Area) status icon using HKLM\SOFTWARE\LAN-NOC\Agent
    Tray,
    /// Run the non-enrolled Tech Companion loopback helper (127.0.0.1:17945) for the local file tree.
    /// Runs as the signed-in technician only; it refuses to start as root / LocalSystem.
    Companion {
        #[arg(long, default_value_t = 17945)]
        port: u16,
        /// Only this web origin (e.g. https://noc.example.lan:8765) may call the companion. Repeatable.
        /// Without it, any localhost / private-LAN / .local / .lan / .internal origin may.
        #[arg(long = "allow-origin")]
        allow_origin: Vec<String>,
        /// Shared secret required in X-Z9-Companion-Secret (prefer --secret-file on shared hosts).
        #[arg(long)]
        secret: Option<String>,
        /// Path to a user-private file containing the shared companion secret.
        #[arg(long = "secret-file")]
        secret_file: Option<PathBuf>,
    },
    /// Native Windows Remote Desktop helper (runs in active user desktop session, zero PowerShell/AMSI)
    RdHelper {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        session_id: String,
        #[arg(long, default_value = "LAN NOC Admin")]
        operator: String,
        #[arg(long, default_value = "Remote support")]
        reason: String,
        #[arg(long, default_value_t = false)]
        require_consent: bool,
        /// Diagnostics: only capture for 60 s and log each attempt to this file.
        #[arg(long, hide = true)]
        probe_file: Option<String>,
        /// The server's TLS public-key pin. Given when the helper runs as the signed-in user, who may not be
        /// allowed to read the agent's config file (only SYSTEM and Administrators can).
        #[arg(long, hide = true, default_value = "")]
        pin_sha256: String,
        /// Internal: started by the helper of another Windows session, for the same remote desktop session.
        #[arg(long, default_value_t = false, hide = true)]
        follows: bool,
        /// Internal: this user agreed; ask each other user before their desktop is shown.
        #[arg(long, default_value_t = false, hide = true)]
        ask_each: bool,
    },
    /// Points dnf, apt, Flatpak and Homebrew back to the internet; run before the agent is removed.
    #[command(hide = true)]
    LeaveMirror,
    /// macOS: print which Remote Desktop permissions are still missing ("screen", "accessibility").
    #[command(hide = true)]
    MacPermCheck,
    /// Remote file manager: answer LAN NOC's file requests (list, read, write, make folder) for one session.
    /// Without --server and --token it reads both from the agent's config, so the token is not in the process list.
    FsHelper {
        #[arg(long, default_value = "")]
        server: String,
        #[arg(long, default_value = "")]
        token: String,
        #[arg(long)]
        session_id: String,
    },
    /// Spawn rd-helper as NT AUTHORITY\SYSTEM inside the active Console/RDP session (captures Lock Screen & UAC)
    RdSpawn {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        session_id: String,
        #[arg(long, default_value = "LAN NOC Admin")]
        operator: String,
        #[arg(long, default_value = "Remote support")]
        reason: String,
        #[arg(long, default_value_t = false)]
        require_consent: bool,
        /// Internal: this run is the winlogon stepping stone; do not hop again.
        #[arg(long, default_value_t = false, hide = true)]
        no_hop: bool,
        /// Diagnostics: start the helper in capture-only mode, logging to this file.
        #[arg(long, hide = true)]
        probe_file: Option<String>,
    },
}

fn main() {
    // A copy for support with a PIN carries the address of its server. Finder of an old macOS adds "-psn_…".
    #[cfg(windows)]
    use win_rd::sos;
    #[cfg(target_os = "macos")]
    use mac_rd::sos;
    #[cfg(any(windows, target_os = "macos"))]
    if std::env::args_os().skip(1).all(|a| a.to_string_lossy().starts_with("-psn_")) {
        if let Some(note) = sos::own_note() {
            sos::run(&note);
            return;
        }
    }
    let cli = Cli::parse();
    match &cli.cmd {
        Commands::Enroll { pin_sha256, .. } => tls_pin::set_pin(pin_sha256),
        Commands::Run { config } => agent::load_pin_from_config(config),
        Commands::RdHelper { pin_sha256, .. } if !pin_sha256.is_empty() => tls_pin::set_pin(pin_sha256),
        // Helpers (file manager, remote desktop) are started by scripts or in another session: read the pin
        // from the agent's usual config file.
        _ => {
            if let Some(p) = agent::usual_config() {
                agent::load_pin_from_config(p);
            }
        }
    }
    let client = agent::build_http_client();

    match cli.cmd {
        Commands::Enroll {
            server,
            token,
            config,
            pin_sha256,
            allow_remote_exec,
            failover_urls,
        } => agent::enroll(&client, server, token, config, pin_sha256, allow_remote_exec, failover_urls),
        Commands::Run { config } => {
            #[cfg(windows)]
            {
                // Started by the Service Control Manager: run as the LANNOCAgent service until stopped.
                if win_service::run_as_service_if_started_by_scm(&config, agent::run_agent_as_service) {
                    return;
                }
                // Foreground (scheduled task or console): one agent loop at a time.
                let _lock = match win_service::SingleInstance::acquire(Some(Duration::from_secs(90)), None) {
                    Some(l) => l,
                    None => {
                        eprintln!("[lannoc-agent] Another agent copy is running (service: {}); exiting.", win_service::service_is_running());
                        return;
                    }
                };
                if win_service::migrate_from_scheduled_task(&config) {
                    std::process::exit(0);
                }
                agent::run_agent(&config, &client, &agent::NEVER_STOP);
            }
            #[cfg(not(windows))]
            agent::run_agent(&config, &client, &agent::NEVER_STOP);
        }
        Commands::LeaveMirror => {
            #[cfg(unix)]
            agent::mirror_clients::use_mirror(&Default::default());
        }
        Commands::Tray => {
            #[cfg(windows)]
            windows::tray::run_windows_tray_helper();
        }
        Commands::Companion { port, allow_origin, secret, secret_file } => {
            if let Some(who) = companion::privileged_account() {
                eprintln!(
                    "[lannoc-companion] refusing to run as {who}: the Tech Companion reads and writes files with the \
                     rights of the account it runs as. Start it as the signed-in technician instead."
                );
                std::process::exit(1);
            }
            // A secret file that cannot be read must not leave the companion open to every program on this computer.
            let from_file = secret_file.map(|p| {
                match std::fs::read_to_string(&p) {
                    Ok(s) if !s.trim().is_empty() => s,
                    _ => {
                        eprintln!("[lannoc-companion] {} is missing, empty or unreadable. Run the install command from Z9 again.", p.display());
                        std::process::exit(1);
                    }
                }
            });
            let resolved_secret = secret
                .filter(|s| !s.trim().is_empty())
                .or(from_file)
                .or_else(|| std::env::var("Z9_COMPANION_SECRET").ok().filter(|s| !s.trim().is_empty()));
            if let Some(sec) = resolved_secret {
                companion::set_secret(&sec);
            }
            companion::pin_origins(&allow_origin);
            companion::run_companion_server(port, "companion");
        }
        Commands::RdHelper {
            server,
            token,
            session_id,
            operator,
            reason,
            require_consent,
            probe_file,
            follows,
            ask_each,
            ..
        } => {
            #[cfg(windows)]
            win_rd::follow_on(follows, ask_each);
            #[cfg(not(windows))]
            let _ = (follows, ask_each);
            #[cfg(target_os = "macos")]
            {
                let _ = probe_file;
                let _ = mac_rd::run_rd_helper(&server, &token, &session_id, &operator, &reason, require_consent);
            }
            #[cfg(not(target_os = "macos"))]
            win_rd::run_rd_helper(&server, &token, &session_id, &operator, &reason, require_consent, probe_file.as_deref());
        }
        Commands::MacPermCheck => mac_rd::print_permission_check(),
        Commands::FsHelper { server, token, session_id } => {
            let (server, token) = if token.is_empty() {
                match agent::server_and_token() {
                    Some(found) => found,
                    None => {
                        eprintln!("[lannoc-agent] fs-helper: no readable agent config with a server and a token");
                        std::process::exit(1);
                    }
                }
            } else {
                (server, token)
            };
            fs_helper::run_fs_helper(&server, &token, &session_id);
        }
        Commands::RdSpawn {
            server,
            token,
            session_id,
            operator,
            reason,
            require_consent,
            no_hop,
            probe_file,
        } => {
            let mut consent_flag = if require_consent { " --require-consent" } else { "" }.to_string();
            if let Some(pf) = probe_file.as_deref() {
                consent_flag.push_str(&format!(" --probe-file \"{}\"", pf.replace('"', "")));
            }
            let common = format!(
                "--server \"{}\" --token \"{}\" --session-id {} --operator \"{}\" --reason \"{}\"{}",
                server.replace('"', ""),
                token.replace('"', ""),
                session_id.replace('"', ""),
                operator.replace('"', ""),
                reason.replace('"', ""),
                consent_flag
            );
            let tail = format!("rd-helper {common}");
            let hop = format!("rd-spawn {common} --no-hop");
            match win_rd::spawn_rd_helper_in_active_session(&tail, if no_hop { None } else { Some(&hop) }) {
                Ok(sess_id) => println!("Spawned SYSTEM rd-helper in active session {sess_id}"),
                Err(e) => {
                    eprintln!("rd-spawn failed: {e}");
                    std::process::exit(1);
                }
            }
        }
    }
}

#[cfg(test)]
mod cli_inventory_tests {
    use super::Cli;
    use clap::CommandFactory;

    fn clean(s: &str) -> String {
        s.split_whitespace().collect::<Vec<_>>().join(" ")
    }

    #[test]
    fn cli_inventory_matches_snapshot() {
        let root = Cli::command();
        let mut lines = Vec::new();
        let root_about = root.get_about().map(|s| clean(&s.to_string())).unwrap_or_default();
        lines.push(format!("{} | {}", root.get_name(), root_about));
        for sub in root.get_subcommands() {
            let s_about = sub.get_about().map(|s| clean(&s.to_string())).unwrap_or_default();
            lines.push(format!("{} | hidden={} | {}", sub.get_name(), sub.is_hide_set(), s_about));
            for arg in sub.get_arguments() {
                let Some(long) = arg.get_long() else { continue };
                if long == "help" || long == "version" {
                    continue;
                }
                let help = arg.get_help().map(|s| clean(&s.to_string())).unwrap_or_default();
                if help.is_empty() {
                    lines.push(format!("  --{} | hidden={} |", long, arg.is_hide_set()));
                } else {
                    lines.push(format!("  --{} | hidden={} | {}", long, arg.is_hide_set(), help));
                }
            }
        }
        let actual = format!("{}\n", lines.join("\n"));
        let expected = include_str!("../cli_inventory.txt").replace("\r\n", "\n");
        assert_eq!(actual, expected, "CLI changed: update agent-rust/cli_inventory.txt if intentional");
    }
}
