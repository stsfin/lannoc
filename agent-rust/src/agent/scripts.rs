//! Signed script execution with time limits, live chunk streaming, and background result reporting.

use crate::telemetry;
use reqwest::blocking::Client;
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, Instant};

/// Signed commands that are still running in the background (see `run_command_in_background`).
pub static RUNNING_COMMANDS: AtomicUsize = AtomicUsize::new(0);

/// Run a script, stopping it (with its child processes) once `timeout_sec` has passed.
/// When `stream` is provided, partial stdout/stderr chunks are streamed every ~2.5s to `/command-chunk`.
pub fn execute_signed_script(
    shell: &str,
    script: &str,
    timeout_sec: u64,
    stream: Option<(&Client, &str, &str, &str)>,
) -> (i32, String, String, u128) {
    use std::io::Read;
    use std::process::Stdio;
    use std::sync::{Arc, Mutex};
    let start = Instant::now();
    let ps_wrapped;
    let mut cmd = match shell {
        "powershell" => {
            ps_wrapped = format!("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;$OutputEncoding=[System.Text.Encoding]::UTF8;\n{script}");
            let mut c = Command::new("powershell");
            c.args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", &ps_wrapped]);
            c
        }
        _ => {
            let mut c = Command::new("bash");
            c.args(["-c", script]);
            c
        }
    };
    cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => return (-1, String::new(), format!("Execution failed: {e}"), start.elapsed().as_millis()),
    };
    // Read both pipes in chunks into shared buffers so long commands never block and can stream live output.
    let out_buf: Arc<Mutex<Vec<u8>>> = Arc::new(Mutex::new(Vec::new()));
    let err_buf: Arc<Mutex<Vec<u8>>> = Arc::new(Mutex::new(Vec::new()));
    let spawn_reader = |pipe: Option<Box<dyn Read + Send>>, dst: Arc<Mutex<Vec<u8>>>| {
        std::thread::spawn(move || {
            if let Some(mut r) = pipe {
                let mut tmp = [0u8; 4096];
                while let Ok(n) = r.read(&mut tmp) {
                    if n == 0 {
                        break;
                    }
                    if let Ok(mut g) = dst.lock() {
                        g.extend_from_slice(&tmp[..n]);
                    }
                }
            }
        })
    };
    let out_t = spawn_reader(child.stdout.take().map(|r| Box::new(r) as Box<dyn Read + Send>), out_buf.clone());
    let err_t = spawn_reader(child.stderr.take().map(|r| Box::new(r) as Box<dyn Read + Send>), err_buf.clone());
    let deadline = start + Duration::from_secs(timeout_sec.clamp(5, 4 * 3600));
    let mut timed_out = false;
    let mut last_flush = Instant::now();
    let mut out_sent: usize = 0;
    let mut err_sent: usize = 0;
    let code = loop {
        match child.try_wait() {
            Ok(Some(st)) => break st.code().unwrap_or(-1),
            Ok(None) if Instant::now() >= deadline => {
                timed_out = true;
                #[cfg(windows)]
                {
                    let _ = Command::new("taskkill").args(["/PID", &child.id().to_string(), "/T", "/F"]).output();
                }
                let _ = child.kill();
                let _ = child.wait();
                break -1;
            }
            Ok(None) => {
                if let Some((client, chunk_url, token, cmd_id)) = stream {
                    if last_flush.elapsed() >= Duration::from_millis(2500) {
                        last_flush = Instant::now();
                        let oc = out_buf.lock().ok().and_then(|g| {
                            if g.len() > out_sent {
                                let s = String::from_utf8_lossy(&g[out_sent..]).to_string();
                                out_sent = g.len();
                                Some(s)
                            } else {
                                None
                            }
                        }).unwrap_or_default();
                        let ec = err_buf.lock().ok().and_then(|g| {
                            if g.len() > err_sent {
                                let s = String::from_utf8_lossy(&g[err_sent..]).to_string();
                                err_sent = g.len();
                                Some(s)
                            } else {
                                None
                            }
                        }).unwrap_or_default();
                        if !oc.is_empty() || !ec.is_empty() {
                            let _ = client
                                .post(chunk_url)
                                .header("Authorization", format!("Bearer {token}"))
                                .json(&serde_json::json!({ "cmd_id": cmd_id, "stdout_chunk": oc, "stderr_chunk": ec }))
                                .send();
                        }
                    }
                }
                std::thread::sleep(Duration::from_millis(250));
            }
            Err(e) => {
                let _ = child.kill();
                return (-1, String::new(), format!("Execution failed: {e}"), start.elapsed().as_millis());
            }
        }
    };
    let _ = out_t.join();
    let _ = err_t.join();
    let stdout = out_buf.lock().map(|g| String::from_utf8_lossy(&g).to_string()).unwrap_or_default();
    let mut stderr = err_buf.lock().map(|g| String::from_utf8_lossy(&g).to_string()).unwrap_or_default();
    if timed_out {
        stderr.push_str(&format!("\n[lannoc-agent] Stopped after the {timeout_sec} s time limit."));
    }
    (code, stdout, stderr, start.elapsed().as_millis())
}

/// Run a verified command on its own thread and report the result when it finishes, so the agent keeps
/// checking in (and stays online) while a long job such as a Windows Update install runs.
pub fn run_command_in_background(client: &Client, res_url: &str, token: &str, cmd_id: String, shell: String, script: String, timeout_sec: u64) {
    RUNNING_COMMANDS.fetch_add(1, Ordering::SeqCst);
    let client = client.clone();
    let res_url = res_url.to_string();
    let chunk_url = res_url.replace("/command-result", "/command-chunk");
    let token = token.to_string();
    std::thread::spawn(move || {
        let (code, stdout, stderr, ms) = execute_signed_script(&shell, &script, timeout_sec, Some((&client, &chunk_url, &token, &cmd_id)));
        telemetry::rescan_updates();
        let body = serde_json::json!({
            "cmd_id": cmd_id,
            "exit_code": code,
            "stdout": stdout,
            "stderr": stderr,
            "duration_ms": ms,
        });
        // The server may be briefly unreachable after a long job: try a few times.
        for attempt in 0..5u64 {
            let sent = client.post(&res_url).bearer_auth(&token).json(&body).send();
            if matches!(&sent, Ok(r) if r.status().is_success()) {
                break;
            }
            std::thread::sleep(Duration::from_secs(5 * (attempt + 1)));
        }
        RUNNING_COMMANDS.fetch_sub(1, Ordering::SeqCst);
    });
}

#[cfg(all(test, unix))]
mod command_tests {
    use super::*;

    #[test]
    fn script_output_and_exit_code_are_returned() {
        let (code, out, err, _) = execute_signed_script("bash", "echo hi; echo oops >&2; exit 3", 30, None);
        assert_eq!(code, 3);
        assert_eq!(out.trim(), "hi");
        assert_eq!(err.trim(), "oops");
    }

    #[test]
    fn script_is_stopped_at_its_time_limit() {
        let t = Instant::now();
        let (code, _, err, _) = execute_signed_script("bash", "sleep 30", 5, None);
        assert_eq!(code, -1);
        assert!(err.contains("time limit"));
        assert!(t.elapsed() < Duration::from_secs(15));
    }
}
