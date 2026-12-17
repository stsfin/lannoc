//! Remote file manager helper (`lannoc-agent fs-helper`): long-polls LAN NOC for file requests and answers them.
//! Protocol and rules: lannoc_file_relay.py on the server. Only copying: list folders, read a file in chunks,
//! write a file in chunks (to "<path>.lannoc-part", renamed when the last chunk has arrived), make a folder.

use base64::Engine as _;
use serde_json::{json, Value};
use std::fs;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::Path;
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
            names.truncate(5000);
            Ok(json!({ "path": path_s, "entries": names.iter().map(|n| entry(path, n)).collect::<Vec<_>>() }))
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
            let part = format!("{path_s}.lannoc-part");
            let mut f = if off == 0 {
                fs::File::create(&part)
            } else {
                fs::OpenOptions::new().write(true).open(&part)
            }
            .map_err(|e| e.to_string())?;
            f.seek(SeekFrom::Start(off)).map_err(|e| e.to_string())?;
            f.write_all(&data).map_err(|e| e.to_string())?;
            drop(f);
            if req["final"].as_bool().unwrap_or(false) {
                // Windows cannot rename over an existing file.
                if path.exists() {
                    fs::remove_file(path).map_err(|e| e.to_string())?;
                }
                fs::rename(&part, path).map_err(|e| e.to_string())?;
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
                return;
            }
            std::thread::sleep(Duration::from_secs(2));
            continue; // the results are sent again with the next request
        };
        fails = 0;
        results.clear();
        if resp["stop"].as_bool().unwrap_or(false) {
            return;
        }
        for req in resp["requests"].as_array().cloned().unwrap_or_default() {
            last_req = Instant::now();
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
}
