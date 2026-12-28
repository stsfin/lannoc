//! Phase 25.6 — LAN NOC Tech Companion Helper (Non-Enrolled Technician Client).
//!
//! Binds strictly to `127.0.0.1:<port>` (default 17945) so the LAN NOC web UI can browse the
//! technician's full local `This PC` drive tree (`C:`, `D:`, `Desktop`, `Documents`, `Downloads`)
//! even over plain HTTP, without enrolling Tier-1 / AVD / VDI workstations into RMM Assets.
//!
//! Security:
//! - Runs only as the signed-in technician (`lannoc-agent companion`). It is never started inside the
//!   RMM agent service, and `privileged_account()` makes it refuse to start as root / LocalSystem:
//!   it reads and writes any path the account can, so a privileged copy would hand those rights to
//!   every local user and to any web page that may call it.
//! - Loopback-only (`127.0.0.1`), and the `Host` header must name the loopback address and port, so
//!   a DNS-rebinding page (whose requests carry its own host name) is refused.
//! - Every request must carry an `Origin` header, and it must be `localhost`, `127.0.0.1`, an
//!   RFC 1918 private LAN origin (`10.*`, `192.168.*`, `172.16-31.*`), or a `.local` / `.lan` /
//!   `.internal` origin. Requests without one (same-origin GETs after DNS rebinding, `<img>` /
//!   `<script>` loads) and public websites are rejected with HTTP 403.

use base64::Engine as _;
use serde_json::{json, Value};
use std::fs::{self, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::net::{Ipv4Addr, Ipv6Addr, TcpListener, TcpStream};
use std::path::Path;
use std::sync::OnceLock;
use std::time::{Duration, UNIX_EPOCH};

pub const DEFAULT_PORT: u16 = 17945;
const MAX_CHUNK: u64 = 1024 * 1024;
const MAX_BODY: usize = 4 * 1024 * 1024;

/// Origins given with `--allow-origin` (the installer passes the Control Center that served it). When any
/// are set, only those exact origins may call the companion; otherwise the private-LAN rule below applies.
static PINNED_ORIGINS: OnceLock<Vec<String>> = OnceLock::new();
static REQUIRED_SECRET: OnceLock<String> = OnceLock::new();

/// Require callers to present this shared secret in `X-Z9-Companion-Secret`. Call before serving.
pub fn set_secret(secret: &str) {
    let s = secret.trim();
    if !s.is_empty() {
        let _ = REQUIRED_SECRET.set(s.to_string());
    }
}

fn constant_time_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff: u8 = 0;
    for (&x, &y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

fn secret_ok(provided: &str) -> bool {
    match REQUIRED_SECRET.get().filter(|s| !s.is_empty()) {
        Some(expected) => constant_time_eq(provided.trim().as_bytes(), expected.as_bytes()),
        None => true,
    }
}

fn normalize_origin(o: &str) -> String {
    o.trim().trim_end_matches('/').to_ascii_lowercase()
}

/// Restrict the companion to these origins (e.g. `https://noc.example.lan:8765`). Call before serving.
pub fn pin_origins(origins: &[String]) {
    let list: Vec<String> = origins.iter().map(|o| normalize_origin(o)).filter(|o| !o.is_empty()).collect();
    let _ = PINNED_ORIGINS.set(list);
}

fn is_allowed_origin(origin: &str) -> bool {
    let o = origin.trim().to_ascii_lowercase();
    if o.is_empty() {
        // No Origin: not a CORS request from the File Manager. Same-origin GETs after DNS rebinding and
        // <img>/<script> loads look like this, so they are refused.
        return false;
    }
    if let Some(pinned) = PINNED_ORIGINS.get().filter(|p| !p.is_empty()) {
        return pinned.iter().any(|p| *p == normalize_origin(&o));
    }
    let rest = o
        .strip_prefix("http://")
        .or_else(|| o.strip_prefix("https://"))
        .unwrap_or("");
    let authority = rest.split('/').next().unwrap_or("");
    if authority.contains('@') {
        return false; // never a browser Origin
    }
    let host = if let Some(v6) = authority.strip_prefix('[') {
        v6.split(']').next().unwrap_or("")
    } else {
        authority.split(':').next().unwrap_or("")
    };
    if host.is_empty() {
        return false;
    }
    if host == "localhost" || host == "::1" {
        return true;
    }
    // A literal IPv4 address only: "10.attacker.example" is a public name that merely starts like one.
    if let Ok(ip) = host.parse::<Ipv4Addr>() {
        return ip.is_loopback() || ip.is_private();
    }
    // The same for IPv6: unique local (fc00::/7) and link-local (fe80::/10).
    if let Ok(ip) = host.parse::<Ipv6Addr>() {
        let first = ip.segments()[0];
        return ip.is_loopback() || first & 0xfe00 == 0xfc00 || first & 0xffc0 == 0xfe80;
    }
    // Reserved / non-public suffixes: no public registrar hands these out.
    host.ends_with(".local") || host.ends_with(".lan") || host.ends_with(".internal")
}

/// True when the `Host` header names this loopback listener (`127.0.0.1:<port>`, `localhost:<port>` or
/// `[::1]:<port>`). A DNS-rebinding page reaches 127.0.0.1 under its own host name, so it fails this.
fn is_loopback_host(host_header: &str, port: u16) -> bool {
    let h = host_header.trim().to_ascii_lowercase();
    let want = port.to_string();
    let (name, p) = if let Some(v6) = h.strip_prefix('[') {
        match v6.split_once("]:") {
            Some((n, p)) => (n, p),
            None => return false,
        }
    } else {
        match h.rsplit_once(':') {
            Some((n, p)) => (n, p),
            None => return false,
        }
    };
    p == want && matches!(name, "127.0.0.1" | "localhost" | "::1")
}

/// The name of the account when this process runs as root (Unix) or NT AUTHORITY\SYSTEM (Windows).
/// The companion refuses to start then. An elevated administrator on Windows is still allowed: that is
/// a person at the keyboard choosing to browse protected files on their own PC.
pub fn privileged_account() -> Option<String> {
    #[cfg(unix)]
    {
        let uid = std::process::Command::new("id")
            .arg("-u")
            .output()
            .ok()
            .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string());
        // If `id` cannot be run we cannot tell; err on the safe side only when we know it is root.
        if uid.as_deref() == Some("0") {
            return Some("root".into());
        }
        None
    }
    #[cfg(windows)]
    {
        let who = std::process::Command::new("whoami")
            .output()
            .ok()
            .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_ascii_lowercase())
            .unwrap_or_default();
        if who == "nt authority\\system" {
            return Some("NT AUTHORITY\\SYSTEM".into());
        }
        None
    }
    #[cfg(not(any(unix, windows)))]
    {
        None
    }
}

fn user_home() -> String {
    std::env::var("USERPROFILE")
        .or_else(|_| std::env::var("HOME"))
        .unwrap_or_default()
}

fn entry_json(dir: &Path, name: &str) -> Value {
    let p = dir.join(name);
    match fs::metadata(&p) {
        Ok(m) => json!({
            "name": name,
            "dir": m.is_dir(),
            "size": if m.is_dir() { 0 } else { m.len() },
            "mtime": m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs()).unwrap_or(0),
        }),
        Err(_) => json!({ "name": name, "dir": false, "size": 0, "mtime": 0 }),
    }
}

fn roots_json() -> Value {
    let mut out = Vec::new();
    #[cfg(windows)]
    for letter in b'A'..=b'Z' {
        let d = format!("{}:\\", letter as char);
        if Path::new(&d).exists() {
            out.push(json!({ "name": d, "dir": true, "size": 0, "mtime": 0 }));
        }
    }
    #[cfg(not(windows))]
    out.push(json!({ "name": "/", "dir": true, "size": 0, "mtime": 0 }));
    json!({ "ok": true, "entries": out, "home": user_home() })
}

fn list_json(path_str: &str) -> Value {
    if path_str.is_empty() {
        return roots_json();
    }
    let dir = Path::new(path_str);
    let rd = match fs::read_dir(dir) {
        Ok(r) => r,
        Err(e) => return json!({ "ok": false, "error": format!("Cannot open folder: {e}") }),
    };
    let mut entries = Vec::new();
    for item in rd.flatten() {
        if let Some(name) = item.file_name().to_str() {
            entries.push(entry_json(dir, name));
        }
    }
    json!({ "ok": true, "entries": entries })
}

fn read_json(req: &Value) -> Value {
    let p = req["path"].as_str().unwrap_or("");
    let offset = req["offset"].as_u64().unwrap_or(0);
    let length = req["length"].as_u64().unwrap_or(524_288).clamp(1, MAX_CHUNK) as usize;
    let mut f = match fs::File::open(p) {
        Ok(f) => f,
        Err(e) => return json!({ "ok": false, "error": format!("Cannot open file: {e}") }),
    };
    let size = f.metadata().map(|m| m.len()).unwrap_or(0);
    if let Err(e) = f.seek(SeekFrom::Start(offset)) {
        return json!({ "ok": false, "error": format!("Seek failed: {e}") });
    }
    let mut buf = vec![0u8; length];
    let n = match f.read(&mut buf) {
        Ok(n) => n,
        Err(e) => return json!({ "ok": false, "error": format!("Read failed: {e}") }),
    };
    buf.truncate(n);
    let eof = offset.saturating_add(n as u64) >= size || n == 0;
    json!({
        "ok": true,
        "data_b64": base64::engine::general_purpose::STANDARD.encode(&buf),
        "size": size,
        "eof": eof,
    })
}

fn write_json(req: &Value) -> Value {
    let p = req["path"].as_str().unwrap_or("");
    if p.is_empty() {
        return json!({ "ok": false, "error": "path is required" });
    }
    let offset = req["offset"].as_u64().unwrap_or(0);
    let is_final = req["final"].as_bool().unwrap_or(true);
    let raw = match base64::engine::general_purpose::STANDARD.decode(req["data_b64"].as_str().unwrap_or("")) {
        Ok(b) => b,
        Err(e) => return json!({ "ok": false, "error": format!("Bad base64: {e}") }),
    };
    let part = format!("{p}.lannoc-part");
    let mut opts = OpenOptions::new();
    opts.create(true).write(true);
    if offset == 0 {
        opts.truncate(true);
    }
    let mut f = match opts.open(&part) {
        Ok(f) => f,
        Err(e) => return json!({ "ok": false, "error": format!("Cannot write file: {e}") }),
    };
    if offset > 0 {
        if let Err(e) = f.seek(SeekFrom::Start(offset)) {
            return json!({ "ok": false, "error": format!("Seek failed: {e}") });
        }
    }
    if let Err(e) = f.write_all(&raw) {
        return json!({ "ok": false, "error": format!("Write failed: {e}") });
    }
    drop(f);
    if is_final {
        // Replaces the old file in one step: when that fails, for example because it is open, the old one is still there.
        if let Err(e) = fs::rename(&part, p) {
            let _ = fs::remove_file(&part);
            return json!({ "ok": false, "error": format!("Finalize failed: {e}") });
        }
    }
    json!({ "ok": true, "written": raw.len() })
}

fn urldecode(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(h) = std::str::from_utf8(&bytes[i + 1..i + 3]) {
                if let Ok(v) = u8::from_str_radix(h, 16) {
                    out.push(v);
                    i += 3;
                    continue;
                }
            }
        } else if bytes[i] == b'+' {
            out.push(b' ');
            i += 1;
            continue;
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn send_http(stream: &mut TcpStream, status: &str, origin: &str, body: &str) {
    let cors = if !origin.is_empty() && is_allowed_origin(origin) {
        format!(
            "Access-Control-Allow-Origin: {origin}\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type, X-Z9-Companion-Secret\r\nVary: Origin\r\n"
        )
    } else {
        String::new()
    };
    let resp = format!(
        "HTTP/1.1 {status}\r\nContent-Type: application/json; charset=utf-8\r\n{cors}Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let _ = stream.write_all(resp.as_bytes());
}

fn handle_client(mut stream: TcpStream, mode: &str, port: u16) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(10)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(10)));
    let mut buf = Vec::with_capacity(4096);
    let mut tmp = [0u8; 4096];
    let mut hdr_end = None;
    let mut content_len: usize = 0;
    while buf.len() < MAX_BODY {
        let n = match stream.read(&mut tmp) {
            Ok(0) | Err(_) => break,
            Ok(n) => n,
        };
        buf.extend_from_slice(&tmp[..n]);
        if hdr_end.is_none() {
            if let Some(pos) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                hdr_end = Some(pos + 4);
                let hdr_str = String::from_utf8_lossy(&buf[..pos]);
                for line in hdr_str.lines() {
                    if let Some(v) = line.to_ascii_lowercase().strip_prefix("content-length:") {
                        content_len = v.trim().parse().unwrap_or(0);
                    }
                }
            }
        }
        if let Some(he) = hdr_end {
            if buf.len() >= he + content_len {
                break;
            }
        }
    }
    let Some(he) = hdr_end else { return };
    let hdr_str = String::from_utf8_lossy(&buf[..he - 4]).into_owned();
    let mut lines = hdr_str.lines();
    let req_line = lines.next().unwrap_or("");
    let mut parts = req_line.split_whitespace();
    let method = parts.next().unwrap_or("GET");
    let target = parts.next().unwrap_or("/");
    let mut origin = String::new();
    let mut host = String::new();
    let mut secret_hdr = String::new();
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            if k.eq_ignore_ascii_case("origin") {
                origin = v.trim().to_string();
            } else if k.eq_ignore_ascii_case("host") {
                host = v.trim().to_string();
            } else if k.eq_ignore_ascii_case("x-z9-companion-secret") {
                secret_hdr = v.trim().to_string();
            }
        }
    }
    if !is_loopback_host(&host, port) {
        send_http(&mut stream, "403 Forbidden", "", r#"{"ok":false,"error":"Host not allowed"}"#);
        return;
    }
    if !is_allowed_origin(&origin) {
        send_http(&mut stream, "403 Forbidden", "", r#"{"ok":false,"error":"Origin not allowed"}"#);
        return;
    }
    if method == "OPTIONS" {
        send_http(&mut stream, "204 No Content", &origin, "");
        return;
    }
    if !secret_ok(&secret_hdr) {
        send_http(&mut stream, "401 Unauthorized", &origin, r#"{"ok":false,"error":"Companion secret required or invalid"}"#);
        return;
    }
    let (path, query) = target.split_once('?').unwrap_or((target, ""));
    let body_bytes = &buf[he..buf.len().min(he + content_len)];
    let res: Value = match (method, path) {
        ("GET", "/ping") => json!({
            "ok": true,
            "mode": mode,
            "version": env!("CARGO_PKG_VERSION"),
            "os": std::env::consts::OS,
            "home": user_home(),
        }),
        ("GET", "/roots") => roots_json(),
        ("GET", "/list") => {
            let mut p = String::new();
            for kv in query.split('&') {
                if let Some((k, v)) = kv.split_once('=') {
                    if k == "path" {
                        p = urldecode(v);
                    }
                }
            }
            list_json(&p)
        }
        ("POST", "/read") => {
            let v: Value = serde_json::from_slice(body_bytes).unwrap_or(Value::Null);
            read_json(&v)
        }
        ("POST", "/write") => {
            let v: Value = serde_json::from_slice(body_bytes).unwrap_or(Value::Null);
            write_json(&v)
        }
        _ => json!({ "ok": false, "error": "Not found" }),
    };
    send_http(&mut stream, "200 OK", &origin, &res.to_string());
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn origin_needs_a_real_private_address_or_local_name() {
        for ok in [
            "http://localhost:8765",
            "http://127.0.0.1:8765",
            "http://10.0.0.5:8765",
            "https://192.168.1.10",
            "http://172.20.3.4:8765",
            "http://noc.lan",
            "https://noc.office.internal",
            "http://[::1]:8765",
            "https://[fd12:3456::5]:8765",
            "http://[fe80::1]",
        ] {
            assert!(is_allowed_origin(ok), "{ok}");
        }
        for bad in [
            "",
            "null",
            "http://10.attacker.example",
            "http://192.168.evil.com",
            "http://172.16.evil.com",
            "http://172.32.0.1",
            "https://8.8.8.8",
            "https://[2001:db8::1]",
            "https://example.com",
            "http://user@10.0.0.5",
            "file://",
        ] {
            assert!(!is_allowed_origin(bad), "{bad}");
        }
    }

    #[test]
    fn host_header_must_name_the_loopback_listener() {
        assert!(is_loopback_host("127.0.0.1:17945", 17945));
        assert!(is_loopback_host("localhost:17945", 17945));
        assert!(is_loopback_host("[::1]:17945", 17945));
        assert!(!is_loopback_host("", 17945));
        assert!(!is_loopback_host("127.0.0.1", 17945));
        assert!(!is_loopback_host("127.0.0.1:80", 17945));
        assert!(!is_loopback_host("rebind.attacker.example:17945", 17945));
    }

    #[test]
    fn constant_time_secret_compare() {
        assert!(constant_time_eq(b"z9c_abc123", b"z9c_abc123"));
        assert!(!constant_time_eq(b"z9c_abc123", b"z9c_abc124"));
        assert!(!constant_time_eq(b"z9c_abc123", b"z9c_abc"));
        assert!(!constant_time_eq(b"", b"x"));
    }
}

/// Run the loopback Tech Companion server forever (blocking) on `127.0.0.1:<port>`.
pub fn run_companion_server(port: u16, mode: &'static str) {
    let addr = format!("127.0.0.1:{port}");
    let listener = match TcpListener::bind(&addr) {
        Ok(l) => l,
        Err(e) => {
            eprintln!("[lannoc-companion] could not bind {addr}: {e}");
            return;
        }
    };
    eprintln!("[lannoc-companion] listening on http://{addr} (mode={mode})");
    for stream in listener.incoming().flatten() {
        std::thread::spawn(move || handle_client(stream, mode, port));
    }
}
