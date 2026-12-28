//! Network scan of a server: finds the devices of the networks this computer is on and reports them to
//! `/api/v59/agent-probe/ingest`, where they are treated like the finds of a network probe.
//!
//! It scans only private IPv4 networks that one of its own network cards is on, whatever the server asks for. A device that is
//! on has to answer ARP, also when its firewall drops pings; then a few TCP ports and its DNS name are looked up.

use super::config::NetworkScanSpec;
use reqwest::blocking::Client;
use std::collections::{BTreeMap, HashMap};
use std::io::ErrorKind;
use std::net::{IpAddr, Ipv4Addr, SocketAddr, TcpStream};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};

const PORTS: [u16; 8] = [22, 80, 443, 445, 3389, 8080, 8443, 9100];
/// A larger network is scanned around this computer's own address: 1,024 addresses.
const WIDEST_PREFIX: u8 = 22;
/// The server takes this many devices from one report.
const MAX_HOSTS: usize = 512;
/// One MAC address for more addresses than this is a router that answers for others (proxy ARP).
const MAX_ADDRESSES_OF_ONE: usize = 16;

static RUNNING: AtomicBool = AtomicBool::new(false);
static LAST: Mutex<Option<(Instant, NetworkScanSpec)>> = Mutex::new(None);

/// A part of a network to scan, and this computer in it.
#[derive(Debug, Clone, PartialEq, Eq)]
struct Part {
    first: Ipv4Addr,
    prefix: u8,
    own: Ipv4Addr,
    own_mac: String,
}

/// Runs at every check-in: starts a scan in the background when it is time for one.
pub fn reconcile(want: Option<&NetworkScanSpec>, client: &Client, base: &str, token: &str) {
    let Ok(mut last) = LAST.lock() else { return };
    let Some(spec) = want else {
        *last = None;
        return;
    };
    let every = Duration::from_secs(u64::from(spec.every_min.max(5)) * 60);
    let due = last.as_ref().map_or(true, |(began, old)| old != spec || began.elapsed() >= every);
    if !due || RUNNING.swap(true, Ordering::SeqCst) {
        return;
    }
    *last = Some((Instant::now(), spec.clone()));
    let (client, url, token, spec) = (client.clone(), format!("{base}/api/v59/agent-probe/ingest"), token.to_string(), spec.clone());
    std::thread::spawn(move || {
        let mut report = scan(&spec);
        report["intervalSec"] = every.as_secs().into();
        report["agentVersion"] = env!("CARGO_PKG_VERSION").into();
        match client.post(&url).bearer_auth(&token).json(&report).send() {
            Ok(r) if r.status().is_success() => {}
            Ok(r) => eprintln!("[lannoc-agent] The server refused the network scan: {}", r.status()),
            Err(e) => eprintln!("[lannoc-agent] The network scan was not sent: {e}"),
        }
        RUNNING.store(false, Ordering::SeqCst);
    });
}

fn scan(spec: &NetworkScanSpec) -> serde_json::Value {
    let began = Instant::now();
    let parts = parts_to_scan(&spec.subnet);
    let names: Vec<String> = parts.iter().map(|p| format!("{}/{}", p.first, p.prefix)).collect();
    if parts.is_empty() {
        let fault = if spec.subnet.is_empty() { "no-network" } else { "not-on-network" };
        return serde_json::json!({ "hosts": [], "subnet": spec.subnet, "fault": fault });
    }
    let mut found: BTreeMap<Ipv4Addr, String> = BTreeMap::new();
    for p in &parts {
        found.extend(one_address_per_router(neighbours(p)));
    }
    let own_name = sysinfo::System::host_name().unwrap_or_default();
    let mut hosts: Vec<serde_json::Value> = Vec::new();
    for p in &parts {
        found.remove(&p.own);
        hosts.push(serde_json::json!({
            "ip": p.own.to_string(), "mac": p.own_mac, "hostname": short_name(&own_name), "online": true, "pingMs": 0.0, "openPorts": [],
        }));
    }
    let mut others: Vec<(Ipv4Addr, String)> = found.into_iter().collect();
    others.truncate(MAX_HOSTS.saturating_sub(hosts.len()));
    hosts.extend(in_parallel(&others, 16, |(ip, mac)| {
        let (open, ms) = ask_ports(*ip, &spec.skip);
        let name = dns_lookup::lookup_addr(&IpAddr::V4(*ip)).unwrap_or_default();
        serde_json::json!({
            "ip": ip.to_string(), "mac": mac, "hostname": short_name(&name), "online": true, "pingMs": ms, "openPorts": open,
        })
    }));
    serde_json::json!({ "hosts": hosts, "subnet": names.join(", "), "scanDurationMs": began.elapsed().as_millis() as u64 })
}

/// The first part of a DNS name; nothing when the answer is only the address again.
fn short_name(name: &str) -> &str {
    if name.parse::<IpAddr>().is_ok() { "" } else { name.split('.').next().unwrap_or("") }
}

/// The ports that are open, and how long the first answer took. A port that is closed is an answer too.
fn ask_ports(ip: Ipv4Addr, skip: &[String]) -> (Vec<u16>, Option<f64>) {
    let (mut open, mut ms) = (Vec::new(), None);
    for port in PORTS {
        // A decoy port of Z9 would take this for an intruder.
        if skip.iter().any(|s| *s == format!("{ip}:{port}")) {
            continue;
        }
        let began = Instant::now();
        let answer = TcpStream::connect_timeout(&SocketAddr::from((ip, port)), Duration::from_millis(350));
        let took = (began.elapsed().as_secs_f64() * 100_000.0).round() / 100.0;
        match answer {
            Ok(_) => {
                open.push(port);
                ms.get_or_insert(took);
            }
            Err(e) if e.kind() == ErrorKind::ConnectionRefused && !cfg!(windows) => {
                ms.get_or_insert(took); // Windows tries a refused port again for two seconds
            }
            Err(_) => {}
        }
    }
    (open, ms)
}

fn in_parallel<T: Sync, R: Send>(items: &[T], threads: usize, work: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let (next, out) = (AtomicUsize::new(0), Mutex::new(Vec::with_capacity(items.len())));
    std::thread::scope(|s| {
        for _ in 0..threads.min(items.len()) {
            s.spawn(|| {
                while let Some(item) = items.get(next.fetch_add(1, Ordering::SeqCst)) {
                    let one = work(item);
                    if let Ok(mut all) = out.lock() {
                        all.push(one);
                    }
                }
            });
        }
    });
    out.into_inner().unwrap_or_default()
}

fn start_of(ip: Ipv4Addr, prefix: u8) -> Ipv4Addr {
    Ipv4Addr::from(u32::from(ip) & u32::MAX.checked_shl(32 - u32::from(prefix)).unwrap_or(0))
}

/// The addresses of devices in a network: without its first and its last one.
fn addresses(first: Ipv4Addr, prefix: u8) -> Vec<Ipv4Addr> {
    let from = u32::from(first);
    (from + 1..from + (1u32 << (32 - u32::from(prefix))) - 1).map(Ipv4Addr::from).collect()
}

fn parse_network(text: &str) -> Option<(Ipv4Addr, u8)> {
    let (ip, prefix) = text.trim().split_once('/')?;
    let prefix: u8 = prefix.parse().ok().filter(|p| *p <= 32)?;
    Some((start_of(ip.parse().ok()?, prefix), prefix))
}

/// What to scan of a network this computer is on: the network, or the part of it that was asked for.
fn part_of(own: Ipv4Addr, prefix: u8, only: Option<(Ipv4Addr, u8)>) -> Option<(Ipv4Addr, u8)> {
    if !own.is_private() || !(8..=30).contains(&prefix) {
        return None;
    }
    let (first, prefix) = match only {
        Some((f, p)) if p >= prefix && start_of(f, prefix) == start_of(own, prefix) => (f, p),
        Some((f, p)) if p < prefix && start_of(own, p) == f => (start_of(own, prefix), prefix),
        Some(_) => return None,
        None => (start_of(own, prefix), prefix),
    };
    if prefix > 30 {
        return None;
    }
    if prefix >= WIDEST_PREFIX {
        return Some((first, prefix));
    }
    let near = if start_of(own, prefix) == first { own } else { first };
    Some((start_of(near, WIDEST_PREFIX), WIDEST_PREFIX))
}

/// Networks that exist only inside this computer (containers, virtual machines) and tunnels, where nobody answers ARP.
fn is_inside(card: &str) -> bool {
    let n = card.to_lowercase();
    ["docker", "virbr", "vmnet", "lxc", "lxdbr", "cni", "flannel", "cali", "podman", "tun", "utun", "tap", "wg", "ppp", "tailscale", "zt"]
        .iter()
        .any(|s| n.starts_with(s))
        || n.strip_prefix("br-").is_some_and(|id| id.len() == 12 && id.bytes().all(|b| b.is_ascii_hexdigit())) // of Docker; "br-lan" is a real one
        || n.starts_with("veth") && !n.starts_with("vethernet") // "vEthernet (…)" is the card of a Hyper-V switch, often the real network
        || n.contains("default switch")
        || n.contains("(wsl")
}

fn parts_to_scan(subnet: &str) -> Vec<Part> {
    let only = parse_network(subnet);
    if only.is_none() && !subnet.trim().is_empty() {
        return Vec::new();
    }
    let mut out: Vec<Part> = Vec::new();
    for (card, data) in &sysinfo::Networks::new_with_refreshed_list() {
        if is_inside(card) {
            continue;
        }
        for net in data.ip_networks() {
            let IpAddr::V4(own) = net.addr else { continue };
            let Some((first, prefix)) = part_of(own, net.prefix, only) else { continue };
            if !out.iter().any(|p| p.first == first && p.prefix == prefix) {
                out.push(Part { first, prefix, own, own_mac: data.mac_address().to_string() });
            }
        }
    }
    out.sort_by_key(|p| p.first);
    out
}

/// Of a router that answers for a whole network only its first address stays.
fn one_address_per_router(found: BTreeMap<Ipv4Addr, String>) -> BTreeMap<Ipv4Addr, String> {
    let mut count: HashMap<String, usize> = HashMap::new();
    for mac in found.values() {
        *count.entry(mac.clone()).or_default() += 1;
    }
    let mut kept: Vec<String> = Vec::new();
    found
        .into_iter()
        .filter(|(_, mac)| {
            if count[mac] <= MAX_ADDRESSES_OF_ONE {
                return true;
            }
            let first = !kept.contains(mac);
            kept.push(mac.clone());
            first
        })
        .collect()
}

#[cfg(windows)]
#[link(name = "iphlpapi")]
extern "system" {
    fn SendARP(dest_ip: u32, src_ip: u32, mac: *mut u32, mac_len: *mut u32) -> u32;
}

/// Who answers ARP. Windows asks one address at a time and waits about three seconds for each that is not there.
#[cfg(windows)]
fn neighbours(p: &Part) -> BTreeMap<Ipv4Addr, String> {
    let all = addresses(p.first, p.prefix);
    in_parallel(&all, 64, |ip| {
        let (mut mac, mut len) = ([0u32; 2], 6u32);
        // SAFETY: the buffer holds eight bytes, and `len` says six.
        let code = unsafe { SendARP(u32::from_ne_bytes(ip.octets()), u32::from_ne_bytes(p.own.octets()), mac.as_mut_ptr(), &mut len) };
        let mut b = [0u8; 6];
        b[..4].copy_from_slice(&mac[0].to_ne_bytes());
        b[4..].copy_from_slice(&mac[1].to_ne_bytes()[..2]);
        (code == 0 && len == 6).then(|| (*ip, b.map(|x| format!("{x:02x}")).join(":")))
    })
    .into_iter()
    .flatten()
    .filter(|(_, mac)| is_device(mac))
    .collect()
}

/// Who answers ARP: a small UDP packet to every address makes the system ask, and its table has the answers.
#[cfg(unix)]
fn neighbours(p: &Part) -> BTreeMap<Ipv4Addr, String> {
    let Ok(sock) = std::net::UdpSocket::bind((p.own, 0)) else { return BTreeMap::new() };
    let _ = sock.set_nonblocking(true);
    let mut found = BTreeMap::new();
    // In steps: the table of Linux holds 1,024 addresses.
    for some in addresses(p.first, p.prefix).chunks(256) {
        for ip in some {
            let _ = sock.send_to(&[0], (*ip, 9));
            std::thread::sleep(Duration::from_millis(2));
        }
        // Linux needs up to eight seconds to find out that a device it knows is gone.
        std::thread::sleep(Duration::from_secs(if cfg!(target_os = "linux") { 9 } else { 3 }));
        let table = if cfg!(target_os = "linux") {
            let t = parse_table(&crate::telemetry::run_capture("ip", &["-4", "neigh", "show"]), true);
            if t.is_empty() { parse_table(&std::fs::read_to_string("/proc/net/arp").unwrap_or_default(), false) } else { t }
        } else {
            parse_table(&crate::telemetry::run_capture("/usr/sbin/arp", &["-an"]), false)
        };
        found.extend(table.into_iter().filter(|(ip, _)| some.contains(ip)));
    }
    found
}

/// Not a group address, and not "nobody".
fn is_device(mac: &str) -> bool {
    mac != "00:00:00:00:00:00" && u8::from_str_radix(mac.get(..2).unwrap_or("ff"), 16).map_or(false, |b| b & 1 == 0)
}

/// Address and MAC address of each line of `ip neigh`, `/proc/net/arp` or `arp -an`.
#[cfg(any(unix, test))]
fn parse_table(text: &str, only_reachable: bool) -> BTreeMap<Ipv4Addr, String> {
    let mac_of = |w: &str| {
        let b: Vec<u8> = w.split(':').filter_map(|x| u8::from_str_radix(x, 16).ok()).collect();
        (b.len() == 6 && w.matches(':').count() == 5).then(|| b.iter().map(|x| format!("{x:02x}")).collect::<Vec<_>>().join(":"))
    };
    text.lines()
        .filter(|l| !only_reachable || l.trim_end().ends_with("REACHABLE"))
        .filter_map(|l| {
            let ip = l.split_whitespace().find_map(|w| w.trim_matches(|c: char| c == '(' || c == ')').parse::<Ipv4Addr>().ok())?;
            let mac = l.split_whitespace().find_map(mac_of).filter(|m| is_device(m))?;
            Some((ip, mac))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ip(s: &str) -> Ipv4Addr {
        s.parse().unwrap()
    }

    #[test]
    fn only_networks_of_this_computer_are_scanned() {
        let own = ip("192.168.7.20");
        assert_eq!(part_of(own, 24, None), Some((ip("192.168.7.0"), 24)));
        assert_eq!(part_of(own, 24, parse_network("192.168.7.128/25")), Some((ip("192.168.7.128"), 25)));
        assert_eq!(part_of(own, 24, parse_network("192.168.0.0/16")), Some((ip("192.168.7.0"), 24)));
        assert_eq!(part_of(own, 24, parse_network("192.168.8.0/24")), None);
        assert_eq!(part_of(ip("203.0.113.5"), 24, None), None); // public
        assert_eq!(part_of(own, 32, None), None);
        assert_eq!(part_of(own, 24, parse_network("192.168.7.9/32")), None);
    }

    #[test]
    fn a_large_network_is_scanned_around_this_computer() {
        assert_eq!(part_of(ip("10.1.6.9"), 8, None), Some((ip("10.1.4.0"), 22)));
        assert_eq!(part_of(ip("10.1.6.9"), 8, parse_network("10.200.0.0/16")), Some((ip("10.200.0.0"), 22)));
        assert_eq!(addresses(ip("10.1.4.0"), 22).len(), 1022);
        assert_eq!(addresses(ip("192.168.7.0"), 30), [ip("192.168.7.1"), ip("192.168.7.2")]);
        assert_eq!(parse_network("0.0.0.0/0"), Some((ip("0.0.0.0"), 0)));
        assert_eq!(parse_network("192.168.7.0/33"), None);
    }

    #[test]
    fn networks_inside_the_computer_are_left_out() {
        for name in ["docker0", "br-1a2b3c4d5e6f", "veth12", "vEthernet (Default Switch)", "vEthernet (WSL (Hyper-V firewall))", "wg0", "utun3"] {
            assert!(is_inside(name), "{name}");
        }
        for name in ["eth0", "en0", "enp3s0", "bond0", "br0", "br-lan", "Ethernet 2", "vEthernet (External)", "Wi-Fi"] {
            assert!(!is_inside(name), "{name}");
        }
    }

    #[test]
    fn the_tables_of_each_system_are_understood() {
        let linux = "192.168.7.5 dev eth0 lladdr 02:00:00:00:00:05 REACHABLE\n192.168.7.6 dev eth0 lladdr 02:00:00:00:00:06 STALE\n192.168.7.7 dev eth0  FAILED\n";
        assert_eq!(parse_table(linux, true).into_iter().collect::<Vec<_>>(), [(ip("192.168.7.5"), "02:00:00:00:00:05".to_string())]);
        let proc = "IP address HW type Flags HW address Mask Device\n192.168.7.5 0x1 0x2 02:00:00:00:00:05 * eth0\n192.168.7.7 0x1 0x0 00:00:00:00:00:00 * eth0\n";
        assert_eq!(parse_table(proc, false).len(), 1);
        let mac = "? (192.168.7.5) at 2:0:0:0:0:5 on en0 ifscope [ethernet]\n? (192.168.7.7) at (incomplete) on en0 ifscope [ethernet]\n? (192.168.7.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]\n";
        assert_eq!(parse_table(mac, false).into_iter().collect::<Vec<_>>(), [(ip("192.168.7.5"), "02:00:00:00:00:05".to_string())]);
    }

    #[test]
    fn a_router_that_answers_for_everybody_is_one_device() {
        let mut found: BTreeMap<Ipv4Addr, String> = addresses(ip("192.168.7.0"), 24).into_iter().map(|a| (a, "02:00:00:00:00:01".to_string())).collect();
        found.insert(ip("192.168.7.9"), "02:00:00:00:00:09".into());
        let left = one_address_per_router(found);
        assert_eq!(left.keys().copied().collect::<Vec<_>>(), [ip("192.168.7.1"), ip("192.168.7.9")]);
    }

    #[test]
    fn a_decoy_port_is_not_touched_and_work_is_shared() {
        let skip: Vec<String> = PORTS.iter().map(|p| format!("127.0.0.1:{p}")).collect();
        assert_eq!(ask_ports(ip("127.0.0.1"), &skip), (vec![], None));
        let mut all = in_parallel(&(0..100).collect::<Vec<u32>>(), 8, |n| n * 2);
        all.sort_unstable();
        assert_eq!(all, (0..100).map(|n| n * 2).collect::<Vec<u32>>());
        assert_eq!((short_name("nas.example.com"), short_name("192.0.2.1")), ("nas", ""));
    }
}
