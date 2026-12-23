//! Remote file manager helper (`lannoc-agent fs-helper`): long-polls LAN NOC for file requests and answers them.
//! Protocol and rules: lannoc_file_relay.py on the server. Only copying: list folders, read a file in chunks,
//! write a file in chunks (to "<path>.lannoc-part", renamed when the last chunk has arrived), make a folder.

use base64::Engine as _;
use serde_json::{json, Value};
use std::fs;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, UNIX_EPOCH};

const MAX_CHUNK: u64 = 1024 * 1024;
const IDLE: Duration = Duration::from_secs(900);

fn entry(dir: &Path, name: &str) -> Value {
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

fn roots() -> Value {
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
    json!({ "entries": out })
}

/// Opens "<path>.lannoc-part". Only the agent may read it: the file it will replace may be private.
fn create_part(part: &str) -> std::io::Result<fs::File> {
    let _ = fs::remove_file(part);
    let mut o = fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    o.open(part)
}

/// The finished copy takes the place of the old file, with the old file's owner and rights.
fn finish_part(part: &str, target: &Path) -> std::io::Result<()> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::{MetadataExt, PermissionsExt};
        match fs::metadata(target) {
            Ok(m) => {
                std::os::unix::fs::chown(part, Some(m.uid()), Some(m.gid()))?;
                fs::set_permissions(part, fs::Permissions::from_mode(m.mode() & 0o7777))?;
            }
            Err(_) => fs::set_permissions(part, fs::Permissions::from_mode(0o644))?,
        }
    }
    fs::rename(part, target) // replaces an existing file, on Windows too
}

/// The file a path leads to (through links), and the name its copy has until it is complete.
fn write_target(path: &Path) -> (PathBuf, String) {
    let target = fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    let part = format!("{}.lannoc-part", target.to_string_lossy());
    (target, part)
}

fn handle(req: &Value) -> Result<Value, String> {
    let op = req["op"].as_str().unwrap_or("");
    if op == "roots" {
        return Ok(roots());
    }
    let path_s = req["path"].as_str().unwrap_or("");
    let path = Path::new(path_s);
    if !path.is_absolute() {
        return Err("An absolute path is required".into());
    }
    match op {
        "list" => {
            let mut names: Vec<String> = fs::read_dir(path)
                .map_err(|e| e.to_string())?
                .filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().to_string()))
                .collect();
            names.sort_by_key(|n| n.to_lowercase());
            let total = names.len();
            names.truncate(5000);
            Ok(json!({ "path": path_s, "total": total, "entries": names.iter().map(|n| entry(path, n)).collect::<Vec<_>>() }))
        }
        "read" => {
            let off = req["offset"].as_u64().unwrap_or(0);
            let len = req["length"].as_u64().unwrap_or(512 * 1024).clamp(1, MAX_CHUNK);
            let mut f = fs::File::open(path).map_err(|e| e.to_string())?;
            let size = f.metadata().map_err(|e| e.to_string())?.len();
            f.seek(SeekFrom::Start(off)).map_err(|e| e.to_string())?;
            let mut buf = Vec::with_capacity(len as usize);
            f.take(len).read_to_end(&mut buf).map_err(|e| e.to_string())?;
            Ok(json!({
                "data_b64": base64::engine::general_purpose::STANDARD.encode(&buf),
                "size": size,
                "eof": off + buf.len() as u64 >= size,
            }))
        }
        "write" => {
            let data = base64::engine::general_purpose::STANDARD
                .decode(req["data_b64"].as_str().unwrap_or(""))
                .map_err(|e| e.to_string())?;
            let off = req["offset"].as_u64().unwrap_or(0);
            let (target, part) = write_target(path);
            let res = (|| -> std::io::Result<()> {
                let mut f = if off == 0 { create_part(&part)? } else { fs::OpenOptions::new().write(true).open(&part)? };
                f.seek(SeekFrom::Start(off))?;
                f.write_all(&data)?;
                drop(f);
                if req["final"].as_bool().unwrap_or(false) { finish_part(&part, &target) } else { Ok(()) }
            })();
            if let Err(e) = res {
                let _ = fs::remove_file(&part);
                return Err(e.to_string());
            }
            Ok(json!({ "written": data.len() }))
        }
        "mkdir" => {
            fs::create_dir_all(path).map_err(|e| e.to_string())?;
            Ok(json!({}))
        }
        _ => Err("Unknown operation".into()),
    }
}

pub fn run_fs_helper(server: &str, token: &str, session_id: &str) {
    let client = match crate::tls_pin::server_client_builder()
        .timeout(Duration::from_secs(45))
        .user_agent(concat!("LAN-NOC-Rust-Agent/", env!("CARGO_PKG_VERSION")))
        .build()
    {
        Ok(c) => c,
        Err(_) => return,
    };
    let url = format!("{}/api/v56/rmm-agent/fs/agent-sync", server.trim_end_matches('/'));
    let auth = format!("Bearer {token}");
    let started = Instant::now();
    let mut last_req = Instant::now();
    let mut results: Vec<Value> = Vec::new();
    let mut fails = 0;
    let mut unfinished: Option<String> = None; // files are copied one after the other
    while last_req.elapsed() < IDLE && started.elapsed() < Duration::from_secs(4 * 3600) {
        let body = json!({ "session_id": session_id, "wait": 20, "results": results });
        let resp = client
            .post(&url)
            .header("Authorization", &auth)
            .json(&body)
            .send()
            .ok()
            .and_then(|r| r.json::<Value>().ok());
        let Some(resp) = resp else {
            fails += 1;
            if fails > 30 {
                break;
            }
            std::thread::sleep(Duration::from_secs(2));
            continue; // the results are sent again with the next request
        };
        fails = 0;
        results.clear();
        if resp["stop"].as_bool().unwrap_or(false) {
            break;
        }
        for req in resp["requests"].as_array().cloned().unwrap_or_default() {
            last_req = Instant::now();
            if req["op"] == "write" {
                let part = write_target(Path::new(req["path"].as_str().unwrap_or(""))).1;
                unfinished = if req["final"].as_bool().unwrap_or(false) { None } else { Some(part) };
            }
            let mut out = match handle(&req) {
                Ok(v) => v,
                Err(e) => json!({ "ok": false, "error": e.chars().take(300).collect::<String>() }),
            };
            if out.get("ok").is_none() {
                out["ok"] = json!(true);
            }
            out["id"] = req["id"].clone();
            results.push(out);
        }
    }
    if let Some(part) = unfinished {
        let _ = fs::remove_file(part); // the window was closed in the middle of a copy
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn write_then_read_back_in_chunks() {
        let dir = std::env::temp_dir().join(format!("lannoc-fs-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let p = dir.join("a.bin");
        let ps = p.to_string_lossy().to_string();
        let enc = |b: &[u8]| base64::engine::general_purpose::STANDARD.encode(b);
        handle(&json!({"op": "write", "path": ps, "offset": 0, "data_b64": enc(b"hello "), "final": false})).unwrap();
        assert!(!p.exists(), "not visible before the last chunk");
        handle(&json!({"op": "write", "path": ps, "offset": 6, "data_b64": enc(b"world"), "final": true})).unwrap();
        assert_eq!(fs::read(&p).unwrap(), b"hello world");
        let r = handle(&json!({"op": "read", "path": ps, "offset": 6, "length": 100})).unwrap();
        assert_eq!(r["size"], 11);
        assert_eq!(r["eof"], true);
        assert_eq!(base64::engine::general_purpose::STANDARD.decode(r["data_b64"].as_str().unwrap()).unwrap(), b"world");
        let l = handle(&json!({"op": "list", "path": dir.to_string_lossy()})).unwrap();
        assert_eq!(l["entries"][0]["name"], "a.bin");
        assert!(handle(&json!({"op": "list", "path": "relative/path"})).is_err());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn a_replaced_file_keeps_its_rights_and_its_link() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("lannoc-fs-link-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let (real, link) = (dir.join("real.conf"), dir.join("link.conf"));
        fs::write(&real, b"old").unwrap();
        fs::set_permissions(&real, fs::Permissions::from_mode(0o640)).unwrap();
        std::os::unix::fs::symlink(&real, &link).unwrap();
        let data = base64::engine::general_purpose::STANDARD.encode(b"new");
        handle(&json!({"op": "write", "path": link.to_string_lossy(), "offset": 0, "data_b64": data, "final": true})).unwrap();
        assert!(fs::symlink_metadata(&link).unwrap().file_type().is_symlink());
        assert_eq!(fs::read(&real).unwrap(), b"new");
        assert_eq!(fs::metadata(&real).unwrap().permissions().mode() & 0o777, 0o640);
        fs::remove_dir_all(&dir).unwrap();
    }
}
