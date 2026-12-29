//! Lightweight endpoint threat indicator collection (open remote connections, recent DNS names, and temp executable SHA-256 hashes).
//! Cached for 5 minutes so normal heartbeats stay fast.

use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::fs::File;
use std::io::Read;
use std::net::Ipv4Addr;
use std::path::Path;
use std::sync::Mutex;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Serialize)]
pub struct ConnectionInfo {
    pub ip: String,
    pub port: u16,
}

#[derive(Debug, Clone, Serialize)]
pub struct FileHashInfo {
    pub path: String,
    pub sha256: String,
}

#[derive(Debug, Clone, Default)]
pub struct EndpointIocs {
    pub open_connections: Vec<ConnectionInfo>,
    pub dns_queries: Vec<String>,
    pub file_hashes: Vec<FileHashInfo>,
}

struct CachedIocs {
    at: Instant,
    data: EndpointIocs,
}

static CACHE: Mutex<Option<CachedIocs>> = Mutex::new(None);
const CACHE_TTL: Duration = Duration::from_secs(300);

fn is_public_ipv4(ip: Ipv4Addr) -> bool {
    !(ip.is_private()
        || ip.is_loopback()
        || ip.is_link_local()
        || ip.is_unspecified()
        || ip.is_multicast()
        || ip.is_broadcast()
        || ip.octets()[0] == 100 && (ip.octets()[1] & 0xC0) == 64)
}

#[cfg(target_os = "linux")]
fn collect_open_connections() -> Vec<ConnectionInfo> {
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    let Ok(txt) = std::fs::read_to_string("/proc/net/tcp") else {
        return out;
    };
    for line in txt.lines().skip(1) {
        let cols: Vec<&str> = line.split_whitespace().collect();
        if cols.len() < 4 || cols[3] != "01" {
            continue; // 01 = ESTABLISHED
        }
        if let Some((ip_hex, port_hex)) = cols[2].split_once(':') {
            if let (Ok(raw_ip), Ok(port)) = (u32::from_str_radix(ip_hex, 16), u16::from_str_radix(port_hex, 16)) {
                let ip = Ipv4Addr::from(raw_ip.to_le_bytes());
                if is_public_ipv4(ip) && port > 0 && seen.insert((ip, port)) {
                    out.push(ConnectionInfo { ip: ip.to_string(), port });
                    if out.len() >= 64 {
                        break;
                    }
                }
            }
        }
    }
    out
}

#[cfg(target_os = "windows")]
fn collect_open_connections() -> Vec<ConnectionInfo> {
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    let txt = super::run_capture("netstat", &["-ano", "-p", "TCP"]);
    for line in txt.lines() {
        let cols: Vec<&str> = line.split_whitespace().collect();
        if cols.len() < 4 || !cols[0].eq_ignore_ascii_case("TCP") {
            continue;
        }
        if let Some((ip_s, port_s)) = cols[2].rsplit_once(':') {
            if let (Ok(ip), Ok(port)) = (ip_s.parse::<Ipv4Addr>(), port_s.parse::<u16>()) {
                if is_public_ipv4(ip) && port > 0 && seen.insert((ip, port)) {
                    out.push(ConnectionInfo { ip: ip.to_string(), port });
                    if out.len() >= 64 {
                        break;
                    }
                }
            }
        }
    }
    out
}

#[cfg(target_os = "macos")]
fn collect_open_connections() -> Vec<ConnectionInfo> {
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    let txt = super::run_capture("netstat", &["-an", "-p", "tcp"]);
    for line in txt.lines() {
        let cols: Vec<&str> = line.split_whitespace().collect();
        if cols.len() < 6 || cols[5] != "ESTABLISHED" {
            continue;
        }
        if let Some((ip_s, port_s)) = cols[4].rsplit_once('.') {
            if let (Ok(ip), Ok(port)) = (ip_s.parse::<Ipv4Addr>(), port_s.parse::<u16>()) {
                if is_public_ipv4(ip) && port > 0 && seen.insert((ip, port)) {
                    out.push(ConnectionInfo { ip: ip.to_string(), port });
                    if out.len() >= 64 {
                        break;
                    }
                }
            }
        }
    }
    out
}

#[cfg(not(any(target_os = "linux", target_os = "windows", target_os = "macos")))]
fn collect_open_connections() -> Vec<ConnectionInfo> {
    Vec::new()
}

#[cfg(target_os = "windows")]
fn collect_dns_queries() -> Vec<String> {
    names_in_dns_cache(&super::run_capture("ipconfig", &["/displaydns"]))
}

/// The names in the answer of `ipconfig /displaydns`. The words in it depend on the language of Windows, but every entry
/// starts with the name on a line of its own and a line of dashes under it.
#[cfg(any(target_os = "windows", test))]
fn names_in_dns_cache(txt: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    let mut above = "";
    for line in txt.lines().map(str::trim) {
        if line.len() >= 10 && line.bytes().all(|b| b == b'-') {
            let dom = above.trim_end_matches('.').to_ascii_lowercase();
            let is_name = dom.contains('.') && !dom.contains(char::is_whitespace);
            if is_name && !dom.ends_with(".local") && !dom.ends_with(".arpa") && seen.insert(dom.clone()) {
                out.push(dom);
                if out.len() >= 64 {
                    break;
                }
            }
        }
        above = line;
    }
    out
}

/// Linux and macOS keep no list of the names that were looked up.
#[cfg(not(target_os = "windows"))]
fn collect_dns_queries() -> Vec<String> {
    Vec::new()
}

fn hash_file_sha256(path: &Path) -> Option<String> {
    let meta = std::fs::metadata(path).ok()?;
    if !meta.is_file() || meta.len() == 0 || meta.len() > 20 * 1024 * 1024 {
        return None;
    }
    let mut f = File::open(path).ok()?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 8192];
    loop {
        let n = f.read(&mut buf).ok()?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Some(hex::encode(hasher.finalize()))
}

fn is_candidate_exec(path: &Path) -> bool {
    let Some(ext) = path.extension().and_then(|e| e.to_str()) else {
        return false;
    };
    matches!(
        ext.to_ascii_lowercase().as_str(),
        "exe" | "dll" | "ps1" | "bat" | "cmd" | "vbs" | "sh" | "py" | "elf" | "dmg"
    )
}

fn collect_file_hashes() -> Vec<FileHashInfo> {
    let mut out = Vec::new();
    let tmp = std::env::temp_dir();
    let Ok(rd) = std::fs::read_dir(&tmp) else {
        return out;
    };
    for entry in rd.flatten().take(200) {
        let p = entry.path();
        if !is_candidate_exec(&p) {
            continue;
        }
        if let Some(sha256) = hash_file_sha256(&p) {
            out.push(FileHashInfo {
                path: p.to_string_lossy().chars().take(180).collect(),
                sha256,
            });
            if out.len() >= 25 {
                break;
            }
        }
    }
    out
}

pub fn collect_cached_iocs() -> EndpointIocs {
    if let Ok(guard) = CACHE.lock() {
        if let Some(ref c) = *guard {
            if c.at.elapsed() < CACHE_TTL {
                return c.data.clone();
            }
        }
    }
    let data = EndpointIocs {
        open_connections: collect_open_connections(),
        dns_queries: collect_dns_queries(),
        file_hashes: collect_file_hashes(),
    };
    if let Ok(mut guard) = CACHE.lock() {
        *guard = Some(CachedIocs { at: Instant::now(), data: data.clone() });
    }
    data
}

#[cfg(test)]
mod tests {
    use super::names_in_dns_cache;

    #[test]
    fn names_are_read_in_every_language_of_windows() {
        let txt = "Windows-IP-Konfiguration\r\n\r\n    www.example.com\r\n    ----------------------------------------\r\n    Eintragsname . . . : www.example.com\r\n\r\n    \
                   1.2.0.192.in-addr.arpa\r\n    ----------------------------------------\r\n    \r\n    www.example.com\r\n    ----------------------------------------\r\n\r\n    \
                   API.example.net\r\n    ----------------------------------------\r\n    Keine Eintr\u{e4}ge vom Typ AAAA.\r\n";
        assert_eq!(names_in_dns_cache(txt), ["www.example.com", "api.example.net"]);
    }
}
