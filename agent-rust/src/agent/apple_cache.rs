//! Updates of Apple devices on a Mac server: macOS has a cache of its own ("Content Caching"), which other Macs, iPhones
//! and iPads find by themselves through Apple. Only a Mac can be one, so the agent switches that one on.

use serde_json::Value;

/// The value of `name` anywhere in the JSON that AssetCacheManagerUtil prints.
fn find<'a>(v: &'a Value, name: &str) -> Option<&'a Value> {
    match v {
        Value::Object(o) => o.iter().find(|(k, _)| k.eq_ignore_ascii_case(name)).map(|(_, v)| v).or_else(|| o.values().find_map(|v| find(v, name))),
        Value::Array(a) => a.iter().find_map(|v| find(v, name)),
        _ => None,
    }
}

/// The tool prints one JSON object for each event, or one alone.
fn said(printed: &str, name: &str) -> Option<Value> {
    serde_json::Deserializer::from_str(printed).into_iter::<Value>().map_while(Result::ok).filter_map(|v| find(&v, name).cloned()).last()
}

fn yes(v: Option<Value>) -> bool {
    match v {
        Some(Value::Bool(b)) => b,
        Some(Value::String(s)) => s.eq_ignore_ascii_case("true") || s.eq_ignore_ascii_case("yes"),
        _ => false,
    }
}

fn number(v: Option<Value>) -> u64 {
    match v {
        Some(Value::Number(n)) => n.as_u64().unwrap_or(0),
        Some(Value::String(s)) => s.trim().parse().unwrap_or(0),
        _ => 0,
    }
}

/// What `AssetCacheManagerUtil status` says, for the report to the server.
fn state(printed: &str) -> Value {
    serde_json::json!({
        "running": yes(said(printed, "Active")),
        "used_bytes": number(said(printed, "CacheUsed")),
        "to_clients_bytes": number(said(printed, "TotalBytesReturnedToClients")),
        "from_internet_bytes": number(said(printed, "TotalBytesStoredFromOrigin")),
    })
}

#[cfg(target_os = "macos")]
mod mac {
    use super::*;
    use std::path::Path;
    use std::process::Command;
    use std::sync::Mutex;
    use std::time::{Duration, Instant};

    const SETTINGS: &str = "/Library/Preferences/com.apple.AssetCache";
    /// Lies there while the cache is on because of Z9. One that somebody else switched on is left alone.
    const OURS: &str = "/Library/Application Support/LAN-NOC/apple-cache-is-ours";
    const AGAIN: Duration = Duration::from_secs(3600);

    /// (what was wanted, when it was tried, the problem)
    static LAST: Mutex<Option<(Option<u64>, Instant, String)>> = Mutex::new(None);

    pub(super) fn run(program: &str, args: &[&str]) -> Result<String, String> {
        let out = Command::new(program).args(args).output().map_err(|e| format!("{program}: {e}"))?;
        let text = String::from_utf8_lossy(&out.stdout).into_owned();
        if out.status.success() {
            return Ok(text);
        }
        let why = String::from_utf8_lossy(&out.stderr).trim().to_string();
        Err(if why.is_empty() { text.trim().chars().take(180).collect() } else { why.chars().take(180).collect() })
    }

    fn tool(args: &[&str]) -> Result<String, String> {
        run("/usr/bin/AssetCacheManagerUtil", args)
    }

    fn is_on() -> bool {
        // It also ends with an error when the cache is off, so only the words count.
        Command::new("/usr/bin/AssetCacheManagerUtil").args(["--json", "isActivated"]).output().is_ok_and(|o| yes(said(&String::from_utf8_lossy(&o.stdout), "activated")))
    }

    fn change(want: Option<u64>) -> Result<(), String> {
        let ours = Path::new(OURS).exists();
        match want {
            Some(_) if !ours && is_on() => Ok(()),
            Some(max) => {
                std::fs::write(OURS, "").map_err(|e| e.to_string())?;
                run("/usr/bin/defaults", &["write", SETTINGS, "CacheLimit", "-int", &max.to_string()])?;
                let done = tool(&["reloadSettings"]).and_then(|_| tool(&["activate"]));
                if done.is_err() && !is_on() {
                    let _ = std::fs::remove_file(OURS);
                }
                done.map(|_| ())
            }
            None if ours => {
                let _ = tool(&["flushCache"]);
                tool(&["deactivate"])?;
                let _ = run("/usr/bin/defaults", &["delete", SETTINGS, "CacheLimit"]);
                std::fs::remove_file(OURS).map_err(|e| e.to_string())
            }
            None => Ok(()),
        }
    }

    pub fn reconcile(want: Option<u64>) {
        let Ok(mut last) = LAST.lock() else { return };
        if last.as_ref().is_some_and(|(w, at, e)| *w == want && (e.is_empty() || at.elapsed() < AGAIN)) {
            return;
        }
        let problem = change(want).err().unwrap_or_default();
        if !problem.is_empty() {
            eprintln!("[lannoc-agent] content caching of macOS: {problem}");
        }
        *last = Some((want, Instant::now(), problem));
    }

    pub fn status() -> Option<Value> {
        let problem = match LAST.lock().ok()?.as_ref()? {
            (None, _, _) => return None,
            (Some(_), _, e) => e.clone(),
        };
        if !problem.is_empty() {
            return Some(serde_json::json!({ "running": false, "error": problem }));
        }
        Some(match tool(&["--json", "status"]) {
            Ok(text) => state(&text),
            Err(e) => serde_json::json!({ "running": false, "error": e }),
        })
    }
}

#[cfg(target_os = "macos")]
pub use mac::{reconcile, status};

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_words_of_the_tool() {
        let text = r#"{"name":"status","result":{"Activated":true,"Active":true,"CacheUsed":2048,"TotalBytesReturnedToClients":"4096","TotalBytesStoredFromOrigin":1024}}"#;
        assert_eq!(state(text), serde_json::json!({"running": true, "used_bytes": 2048, "to_clients_bytes": 4096, "from_internet_bytes": 1024}));
        assert_eq!(state("no JSON"), serde_json::json!({"running": false, "used_bytes": 0, "to_clients_bytes": 0, "from_internet_bytes": 0}));
        assert!(!yes(said("{\"name\":\"isActivated\",\"result\":{\"activated\":false}}", "activated")));
        assert!(yes(said("{\"a\":1}\n{\"result\":{\"activated\":true}}", "activated")));
    }
}
