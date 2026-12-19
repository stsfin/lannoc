//! Phase 25.6 — LAN NOC Tech Companion Helper (Non-Enrolled Technician Client & Dual-Mode Agent Bridge).
//!
//! Binds strictly to `127.0.0.1:<port>` (default 17945) so the LAN NOC web UI can browse the
//! technician's full local `This PC` drive tree (`C:`, `D:`, `Desktop`, `Documents`, `Downloads`)
//! even over plain HTTP, without enrolling Tier-1 / AVD / VDI workstations into RMM Assets.
//!
//! Security:
//! - Loopback-only (`127.0.0.1`).
//! - CORS `Access-Control-Allow-Origin` is ONLY echoed for `localhost`, `127.0.0.1`, RFC 1918
//!   private LAN origins (`10.*`, `192.168.*`, `172.16-31.*`), and `.local` / `.lan` origins.
//!   Public websites are rejected with HTTP 403.

use base64::Engine as _;
use serde_json::{json, Value};
use std::fs::{self, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::time::{Duration, UNIX_EPOCH};

pub const DEFAULT_PORT: u16 = 17945;
const MAX_CHUNK: u64 = 1024 * 1024;
const MAX_BODY: usize = 4 * 1024 * 1024;

fn is_allowed_origin(origin: &str) -> bool {
    let o = origin.trim().to_ascii_lowercase();
    if o.is_empty() {
        return true; // direct curl / non-browser loopback check
    }
    let rest = o
        .strip_prefix("http://")
        .or_else(|| o.strip_prefix("https://"))
        .unwrap_or("");
    let host = rest.split('/').next().unwrap_or("").split(':').next().unwrap_or("");
    if host == "localhost"
        || host == "127.0.0.1"
        || host == "::1"
        || host.ends_with(".local")
        || host.ends_with(".lan")
        || host.ends_with(".internal")
        || host.starts_with("10.")
        || host.starts_with("192.168.")
    {
        return true;
    }
    if let Some(after) = host.strip_prefix("172.") {
        if let Some(second) = after.split('.').next().and_then(|s| s.parse::<u8>().ok()) {
            if (16..=31).contains(&second) {
                return true;
            }
        }
    }
    false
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
        let _ = fs::remove_file(p);
        if let Err(e) = fs::rename(&part, p) {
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
            "Access-Control-Allow-Origin: {origin}\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\nVary: Origin\r\n"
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

fn handle_client(mut stream: TcpStream, mode: &str) {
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
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            if k.eq_ignore_ascii_case("origin") {
                origin = v.trim().to_string();
            }
        }
    }
    if !is_allowed_origin(&origin) {
        send_http(&mut stream, "403 Forbidden", "", r#"{"ok":false,"error":"Origin not allowed"}"#);
        return;
    }
    if method == "OPTIONS" {
        send_http(&mut stream, "204 No Content", &origin, "");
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
        std::thread::spawn(move || handle_client(stream, mode));
    }
}

/// Spawn the companion server in a background thread inside the normal RMM Agent (dual-mode).
pub fn spawn_background_companion(port: u16) {
    std::thread::spawn(move || run_companion_server(port, "agent"));
}
