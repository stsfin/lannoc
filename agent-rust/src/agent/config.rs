//! Agent config file types, TLS-pinned HTTP client builder, and primary-IP discovery.

use crate::security::{tls_pin, SignedCommandEnvelope, SignedUninstallEnvelope, SignedUpdateEnvelope};
use crate::telemetry::DiskConfig;
use reqwest::blocking::Client;
use serde::{Deserialize, Serialize};
use std::fs;
use std::time::Duration;

#[derive(Debug, Serialize, Deserialize)]
pub struct AgentConfig {
    pub server: String,
    #[serde(default)]
    pub failover_urls: Vec<String>,
    pub agent_id: String,
    pub agent_token: String,
    pub signing_key: String,
    #[serde(default)]
    pub server_ed25519_pubkey: String,
    #[serde(default)]
    pub pin_sha256: String,
    #[serde(default)]
    pub allow_remote_exec: bool,
    #[serde(default = "default_poll_sec")]
    pub poll_interval_sec: u64,
}

fn default_poll_sec() -> u64 {
    20
}

#[derive(Debug, Deserialize)]
pub struct EnrollResponse {
    pub ok: bool,
    pub agent_id: Option<String>,
    pub agent_token: Option<String>,
    pub signing_key: Option<String>,
    pub ed25519_pubkey: Option<String>,
    pub poll_interval_sec: Option<u64>,
    pub error: Option<String>,
}

#[derive(Debug, Deserialize)]
#[allow(dead_code)]
pub struct WindowsTrayConfig {
    pub show_tray_icon: bool,
    pub icon_path: String,
    #[serde(default)]
    pub theme: Option<serde_json::Value>,
}

#[derive(Debug, Deserialize)]
#[allow(dead_code)]
pub struct WindowsPolicyConfig {
    #[serde(default)]
    pub uninstall_pin_sha256: String,
}

#[derive(Debug, Deserialize, Clone, PartialEq, Eq)]
pub struct DecoyPortSpec {
    pub port: u16,
    #[serde(default)]
    pub service: String,
    /// Listen on IPv6 too: "Enable IPv6 Support" is on in Z9.
    #[serde(default)]
    pub ipv6: bool,
}

#[derive(Debug, Deserialize)]
#[allow(dead_code)]
pub struct TelemetryResponse {
    pub ok: bool,
    #[serde(default)]
    pub ed25519_pubkey: String,
    #[serde(default)]
    pub commands: Vec<SignedCommandEnvelope>,
    #[serde(default)]
    pub update: Option<SignedUpdateEnvelope>,
    #[serde(default)]
    pub uninstall: Option<SignedUninstallEnvelope>,
    #[serde(default)]
    pub windows_tray: Option<WindowsTrayConfig>,
    #[serde(default)]
    pub windows_policy: Option<WindowsPolicyConfig>,
    /// Built-in scans the server asks for now ("inventory", "updates"). Only names: the code is ours.
    #[serde(default)]
    pub report_now: Vec<String>,
    /// The endpoint's "Choose drives" setting; used from the next report on.
    #[serde(default)]
    pub disk_config: Option<DiskConfig>,
    /// Assigned decoy TCP ports (server-role agents only).
    #[serde(default)]
    pub decoy_ports: Vec<DecoyPortSpec>,
    /// This computer keeps the updates of its site (server-role agents only).
    #[serde(default)]
    pub update_cache: Option<UpdateCacheSpec>,
    /// The caches this computer gets its updates from, separated by commas; None from a server that knows none of this.
    #[serde(default)]
    #[cfg_attr(target_os = "macos", allow(dead_code))]
    pub update_cache_host: Option<String>,
    /// Where this computer finds packages from https servers; None from a server that knows none of this.
    #[serde(default)]
    pub package_mirror: Option<PackageMirrorSpec>,
    /// This computer looks for the devices of its networks (server-role agents only).
    #[serde(default)]
    pub network_scan: Option<NetworkScanSpec>,
    /// The server keeps a log of the USB devices of this computer.
    #[serde(default)]
    pub usb_log: bool,
}

#[derive(Debug, Deserialize, Clone, PartialEq, Eq)]
pub struct NetworkScanSpec {
    pub every_min: u32,
    /// Only this network; empty: every network this computer is on.
    #[serde(default)]
    pub subnet: String,
    /// "address:port" of the decoy ports of other computers.
    #[serde(default)]
    pub skip: Vec<String>,
}

#[derive(Debug, Default, Deserialize, Clone, PartialEq, Eq)]
pub struct PackageMirrorSpec {
    /// Addresses of the servers of this site that answer; empty: back to the internet.
    #[serde(default)]
    pub caches: Vec<String>,
    /// Package servers an administrator added to the known ones.
    #[serde(default)]
    pub hosts: Vec<String>,
}

#[derive(Debug, Deserialize, Clone, PartialEq, Eq)]
pub struct UpdateCacheSpec {
    pub max_gb: u32,
    /// Package servers an administrator added to the known ones.
    #[serde(default)]
    pub hosts: Vec<String>,
}

impl UpdateCacheSpec {
    pub fn max_bytes(&self) -> u64 {
        u64::from(self.max_gb) * 1024 * 1024 * 1024
    }
}

/// Writes the agent's config. It holds the agent's token, so only its owner may read it; on Windows the installer
/// sets the rights of the folder.
pub fn write_config(path: &std::path::Path, text: &str) -> std::io::Result<()> {
    let mut o = fs::OpenOptions::new();
    o.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    let mut f = o.open(path)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        f.set_permissions(fs::Permissions::from_mode(0o600))?; // the file may exist with wider rights
    }
    std::io::Write::write_all(&mut f, text.as_bytes())
}

/// Where the installers put the agent's config.
pub fn usual_config() -> Option<&'static std::path::Path> {
    [
        r"C:\ProgramData\LAN-NOC-Agent\config.json",
        "/etc/lannoc-agent/config.json",
        "/etc/lannoc-rmm/config.json",
        "/Library/Application Support/LAN-NOC/agent.json",
    ]
    .into_iter()
    .map(std::path::Path::new)
    .find(|p| p.exists())
}

/// The server address and agent token from the agent's config.
pub fn server_and_token() -> Option<(String, String)> {
    let txt = fs::read_to_string(usual_config()?).ok()?;
    let v: serde_json::Value = serde_json::from_str(txt.trim_start_matches('\u{feff}')).ok()?;
    let text = |k: &str| v.get(k).and_then(|x| x.as_str()).filter(|s| !s.is_empty()).map(str::to_string);
    Some((text("server")?, text("agent_token")?))
}

/// Pin from config.json, for the connection to the server (see tls_pin.rs).
pub fn load_pin_from_config(config: &std::path::Path) {
    if let Ok(txt) = fs::read_to_string(config) {
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(&txt) {
            tls_pin::set_pin(v.get("pin_sha256").and_then(|p| p.as_str()).unwrap_or(""));
        }
    }
}

pub fn build_http_client() -> Client {
    tls_pin::server_client_builder()
        .timeout(Duration::from_secs(20))
        .user_agent(concat!("LAN-NOC-Rust-Agent/", env!("CARGO_PKG_VERSION")))
        .build()
        .expect("Failed to build HTTPS client")
}

/// "host:port" of a server address; port 80 when it names none.
fn host_and_port(base: &str) -> String {
    let rest = base.split("://").nth(1).unwrap_or(base);
    let host_port = rest.split('/').next().unwrap_or(rest);
    // "[2001:db8::1]" without a port ends in "1]", which is no port number.
    if host_port.rsplit_once(':').map(|(_, p)| p.parse::<u16>().is_ok()).unwrap_or(false) {
        host_port.to_string()
    } else {
        format!("{}:80", host_port)
    }
}

/// Local source address the OS picks to reach `base` (e.g. "https://noc.lan:8765"). A UDP "connect" sends
/// nothing; it only asks the routing table which interface and address would be used.
pub fn primary_ip_towards(base: &str) -> Option<String> {
    use std::net::{ToSocketAddrs, UdpSocket};
    let addr = host_and_port(base).to_socket_addrs().ok()?.next()?;
    let bind = if addr.is_ipv4() { "0.0.0.0:0" } else { "[::]:0" };
    let sock = UdpSocket::bind(bind).ok()?;
    sock.connect(addr).ok()?;
    let ip = sock.local_addr().ok()?.ip();
    if ip.is_unspecified() || ip.is_loopback() { None } else { Some(ip.to_string()) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_server_address_with_and_without_a_port() {
        // Loopback is no address to report, so None; what counts is that each form is understood.
        for (base, want) in [
            ("https://[::1]", "[::1]:80"),
            ("https://[::1]:8765/x", "[::1]:8765"),
            ("http://192.0.2.1", "192.0.2.1:80"),
            ("http://noc.lan:8765", "noc.lan:8765"),
        ] {
            assert_eq!(host_and_port(base), want);
        }
    }
}
