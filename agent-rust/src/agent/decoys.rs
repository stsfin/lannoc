//! Decoy TCP port listeners (server-role agents) that report knocks to `/api/v63/honeypot/sensor-report`.

use super::config::DecoyPortSpec;
use reqwest::blocking::Client;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

/// The open decoy ports, each with the switch that ends its thread.
static DECOYS: std::sync::Mutex<Vec<(DecoyPortSpec, std::sync::Arc<AtomicBool>)>> = std::sync::Mutex::new(Vec::new());
/// What the server knows: the open ports, and those in use by another program.
static DECOYS_TOLD: std::sync::Mutex<(Vec<u16>, Vec<u16>)> = std::sync::Mutex::new((Vec::new(), Vec::new()));

/// Runs at every check-in: a port that stays keeps listening, and one that was in use is tried again.
pub fn reconcile_decoy_ports(client: &Client, base: &str, token: &str, want: &[DecoyPortSpec]) {
    let (Ok(mut open), Ok(mut told)) = (DECOYS.lock(), DECOYS_TOLD.lock()) else {
        return;
    };
    open.retain(|(spec, stop)| {
        let stays = want.contains(spec);
        if !stays {
            stop.store(true, Ordering::SeqCst);
        }
        stays
    });
    let report_url = format!("{}/api/v63/honeypot/sensor-report", base);
    let mut failed: Vec<(u16, String)> = Vec::new();
    for spec in want.iter().take(12) {
        if open.iter().any(|(s, _)| s == spec) {
            continue;
        }
        let listener = match std::net::TcpListener::bind(("0.0.0.0", spec.port)).and_then(|l| l.set_nonblocking(true).map(|_| l)) {
            Ok(l) => l,
            Err(e) => {
                failed.push((spec.port, format!("Port already in use ({e})")));
                continue;
            }
        };
        let stop = std::sync::Arc::new(AtomicBool::new(false));
        open.push((spec.clone(), stop.clone()));
        let (cl, url, tok, port) = (client.clone(), report_url.clone(), token.to_string(), spec.port);
        let svc = if spec.service.is_empty() { port.to_string() } else { spec.service.clone() };
        std::thread::spawn(move || {
            while !stop.load(Ordering::SeqCst) {
                match listener.accept() {
                    Ok((stream, addr)) => {
                        drop(stream);
                        let _ = cl
                            .post(&url)
                            .bearer_auth(&tok)
                            .json(&serde_json::json!({
                                "hit": { "src_ip": addr.ip().to_string(), "dst_port": port, "service": svc }
                            }))
                            .send();
                    }
                    // Nobody there, or a visitor that was gone at once.
                    Err(_) => std::thread::sleep(Duration::from_millis(120)),
                }
            }
        });
    }
    let mut bound: Vec<u16> = open.iter().map(|(s, _)| s.port).collect();
    bound.sort_unstable();
    let now = (bound, failed.iter().map(|(p, _)| *p).collect::<Vec<u16>>());
    if now == *told {
        return;
    }
    let in_use: Vec<serde_json::Value> = failed.iter().map(|(p, why)| serde_json::json!({ "port": p, "reason": why })).collect();
    let sent = client
        .post(&report_url)
        .bearer_auth(token)
        .json(&serde_json::json!({ "bound_ports": now.0, "failed_ports": in_use }))
        .send();
    if sent.map(|r| r.status().is_success()).unwrap_or(false) {
        *told = now;
    }
}
