//! Decoy TCP port listeners (server-role agents) that report knocks to `/api/v63/honeypot/sensor-report`.

use super::config::DecoyPortSpec;
use reqwest::blocking::Client;
use std::net::TcpListener;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

/// The open decoy ports, each with the switch that ends its thread.
static DECOYS: std::sync::Mutex<Vec<(DecoyPortSpec, std::sync::Arc<AtomicBool>)>> = std::sync::Mutex::new(Vec::new());
/// What the server knows: the open ports, and those in use by another program.
static DECOYS_TOLD: std::sync::Mutex<(Vec<u16>, Vec<u16>, bool)> = std::sync::Mutex::new((Vec::new(), Vec::new(), false));

/// The rule that lets the local network reach the decoy ports, for this program and these ports only. Returns whether
/// the ports are left closed. `may_change`: this computer allows Z9 to change it.
#[cfg(windows)]
fn firewall_left_closed(ports: &[u16], may_change: bool) -> bool {
    /// What the rule was last set to: nothing yet, so a rule of an earlier run is renewed or removed at the start.
    static SET: std::sync::Mutex<Option<(Vec<u16>, bool)>> = std::sync::Mutex::new(None);
    const RULE: &str = "name=Z9 decoy ports";
    let Ok(mut set) = SET.lock() else { return false };
    let want: &[u16] = if may_change { ports } else { &[] };
    if let Some((_, open)) = set.as_ref().filter(|(had, _)| had == want) {
        return !ports.is_empty() && !open;
    }
    let run = |args: &[&str]| std::process::Command::new("netsh").args(["advfirewall", "firewall"]).args(args).output();
    let _ = run(&["delete", "rule", RULE]);
    let mut open = false;
    if !want.is_empty() {
        let list = want.iter().map(u16::to_string).collect::<Vec<_>>().join(",");
        let program = std::env::current_exe().map(|p| format!("program={}", p.display())).unwrap_or_default();
        open = !program.is_empty()
            && run(&["add", "rule", RULE, "dir=in", "action=allow", "protocol=TCP", &format!("localport={list}"), &program,
                "remoteip=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,169.254.0.0/16,fe80::/10,fc00::/7"])
                .map_or(false, |o| o.status.success());
        if !open {
            eprintln!("[lannoc-agent] decoy ports: the Windows firewall could not be opened for {list}");
        }
    }
    *set = Some((want.to_vec(), open));
    !ports.is_empty() && !open
}

#[cfg(not(windows))]
fn firewall_left_closed(_ports: &[u16], _may_change: bool) -> bool {
    false
}

/// The sockets of one decoy port. On Linux and macOS "[::]" hears IPv4 too, so the second one may be refused; Windows needs both.
pub(super) fn open_listeners(port: u16, ipv6: bool) -> std::io::Result<Vec<TcpListener>> {
    let v6 = if ipv6 { TcpListener::bind(("::", port)).ok() } else { None };
    let mut all = match (TcpListener::bind(("0.0.0.0", port)), &v6) {
        (Ok(l), _) => vec![l],
        (Err(_), Some(_)) if !cfg!(windows) => Vec::new(),
        (Err(e), _) => return Err(e),
    };
    all.extend(v6);
    for l in &all {
        l.set_nonblocking(true)?;
    }
    Ok(all)
}

/// Runs at every check-in: a port that stays keeps listening, and one that was in use is tried again.
pub fn reconcile_decoy_ports(client: &Client, base: &str, token: &str, want: &[DecoyPortSpec], may_change: bool) {
    let (Ok(mut open), Ok(mut told)) = (DECOYS.lock(), DECOYS_TOLD.lock()) else {
        return;
    };
    let before = open.len();
    open.retain(|(spec, stop)| {
        let stays = want.contains(spec);
        if !stays {
            stop.store(true, Ordering::SeqCst);
        }
        stays
    });
    if open.len() < before {
        std::thread::sleep(Duration::from_millis(300)); // the old thread gives its port back
    }
    let report_url = format!("{}/api/v63/honeypot/sensor-report", base);
    let mut failed: Vec<(u16, String)> = Vec::new();
    for spec in want.iter().take(12) {
        if open.iter().any(|(s, _)| s == spec) {
            continue;
        }
        let listeners = match open_listeners(spec.port, spec.ipv6) {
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
                let mut nobody = true;
                for (stream, addr) in listeners.iter().filter_map(|l| l.accept().ok()) {
                    nobody = false;
                    drop(stream);
                    let _ = cl
                        .post(&url)
                        .bearer_auth(&tok)
                        .json(&serde_json::json!({
                            "hit": { "src_ip": addr.ip().to_canonical().to_string(), "dst_port": port, "service": svc }
                        }))
                        .send();
                }
                if nobody {
                    std::thread::sleep(Duration::from_millis(120));
                }
            }
        });
    }
    let mut bound: Vec<u16> = open.iter().map(|(s, _)| s.port).collect();
    bound.sort_unstable();
    let closed = firewall_left_closed(&bound, may_change);
    let now = (bound, failed.iter().map(|(p, _)| *p).collect::<Vec<u16>>(), closed);
    if now == *told {
        return;
    }
    let in_use: Vec<serde_json::Value> = failed.iter().map(|(p, why)| serde_json::json!({ "port": p, "reason": why })).collect();
    let sent = client
        .post(&report_url)
        .bearer_auth(token)
        .json(&serde_json::json!({ "bound_ports": now.0, "failed_ports": in_use, "firewall_closed": now.2 }))
        .send();
    if sent.map(|r| r.status().is_success()).unwrap_or(false) {
        *told = now;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpStream;

    fn free_port() -> u16 {
        TcpListener::bind(("0.0.0.0", 0)).unwrap().local_addr().unwrap().port()
    }

    fn heard(all: &[TcpListener]) -> Option<String> {
        for _ in 0..50 {
            if let Some((_, addr)) = all.iter().find_map(|l| l.accept().ok()) {
                return Some(addr.ip().to_canonical().to_string());
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        None
    }

    #[test]
    fn a_decoy_port_hears_ipv4_and_ipv6() {
        let port = free_port();
        let all = open_listeners(port, true).unwrap();
        let _a = TcpStream::connect(("127.0.0.1", port)).unwrap();
        assert_eq!(heard(&all).as_deref(), Some("127.0.0.1"));
        if TcpListener::bind(("::1", 0)).is_ok() {
            let _b = TcpStream::connect(("::1", port)).unwrap();
            assert_eq!(heard(&all).as_deref(), Some("::1"));
        }
    }

    #[test]
    fn without_ipv6_only_ipv4_is_open_and_a_port_in_use_is_told() {
        let port = free_port();
        let all = open_listeners(port, false).unwrap();
        assert_eq!(all.len(), 1);
        assert!(TcpStream::connect(("::1", port)).is_err());
        assert!(open_listeners(port, false).is_err());
    }
}
