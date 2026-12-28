//! Debian and Ubuntu packages in the update cache: what the cache passes on, and how apt on a computer learns of it.
//!
//! apt sends its whole request to a proxy (`GET http://host/path`). When the proxy is off it fails instead of going
//! around it, so it is told of the cache by a small script that first looks whether the cache answers.

use super::update_cache::Request;
use std::io::{Read, Write};
use std::time::Duration;

/// Only package servers that speak plain HTTP: this must not become a proxy to anything else.
const ORIGINS: &[&str] = &["ubuntu.com", "debian.org", "raspbian.org", "raspberrypi.org", "raspberrypi.com", "linuxmint.com", "kali.org"];
pub(super) const USER_AGENT: &str = "Z9-update-cache";
/// What apt asks along with a list that may have changed.
const ASKED: &[&str] = &["accept", "cache-control", "if-modified-since", "if-range", "range"];
const TOLD: &[&str] = &["content-range", "content-type", "docker-content-digest", "etag", "last-modified", "location"];

pub(super) fn is_package_host(host: &str) -> bool {
    host.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
        && ORIGINS.iter().any(|o| host == *o || host.strip_suffix(o).is_some_and(|rest| rest.ends_with('.')))
}

/// A package never changes under the same name, and a list "by-hash" is named after what is in it.
pub(super) fn never_changes(file: &str) -> bool {
    (file.contains("/pool/") || file.contains("/by-hash/")) && !file.ends_with('/')
}

/// Asks the internet and hands the answer on without keeping it. Returns the number of bytes of the file.
pub(super) fn pass_on(client: &reqwest::blocking::Client, url: &str, req: &Request, out: &mut dyn Write) -> std::io::Result<u64> {
    let ask = if req.head_only { client.head(url) } else { client.get(url) };
    let mut ask = ask.header("User-Agent", USER_AGENT).timeout(Duration::from_secs(1800));
    if let Some(known) = url.strip_prefix("https://").and_then(|u| u.split('/').next()).and_then(super::package_mirror::sign_in) {
        ask = ask.header("Authorization", known);
    }
    for (name, value) in req.headers.iter().filter(|(n, _)| ASKED.contains(&n.as_str())) {
        ask = ask.header(name, value);
    }
    let resp = match ask.send() {
        Ok(r) => r,
        Err(e) => {
            eprintln!("[lannoc-agent] update cache: {url}: {}", e.without_url());
            write!(out, "HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")?;
            return Ok(0);
        }
    };
    let said = |name: &str| resp.headers().get(name).and_then(|v| v.to_str().ok()).map(str::to_string);
    let status = resp.status();
    let bodyless = req.head_only || status.as_u16() == 304 || status.as_u16() == 204;
    let length = said("content-length").and_then(|l| l.parse::<u64>().ok());
    write!(out, "HTTP/1.1 {} {}\r\n", status.as_u16(), status.canonical_reason().unwrap_or(""))?;
    for name in TOLD {
        if let Some(value) = said(name) {
            write!(out, "{name}: {value}\r\n")?;
        }
    }
    match length {
        Some(l) => write!(out, "Content-Length: {l}\r\n\r\n")?,
        None if bodyless => write!(out, "\r\n")?,
        None => write!(out, "Connection: close\r\n\r\n")?,
    }
    if bodyless {
        out.flush()?;
        return Ok(0);
    }
    let sent = std::io::copy(&mut resp.take(length.unwrap_or(u64::MAX)), out)?;
    out.flush()?;
    // Closing the connection is the only way left to say that the file is not whole, or that it ends here.
    if length != Some(sent) {
        return Err(std::io::Error::other("the length was not known or not reached"));
    }
    Ok(sent)
}

/// apt runs this once for each server it asks. Without an answer from it, apt goes on as it would without the file.
#[cfg(any(target_os = "linux", test))]
fn script(hosts: &str) -> String {
    let servers: Vec<String> = ORIGINS.iter().map(|o| format!("{o}|*.{o}")).collect();
    r##"#!/bin/sh
# Written by the Z9 agent, which also removes it: packages come from the update cache of this site while it answers.
[ -n "$http_proxy" ] && exit 0
eval "$(apt-config shell P Acquire::http::Proxy)"
[ -n "$P" ] && exit 0
h=${1#http://}
case "${h%%/*}" in
  SERVERS) ;;
  *) exit 0 ;;
esac
for c in CACHES; do
  if perl -MIO::Socket::INET -e 'alarm 4; my $s = IO::Socket::INET->new(PeerAddr => $ARGV[0], PeerPort => 80, Timeout => 2) or exit 1; print $s "GET HELLO HTTP/1.0\r\n\r\n"; local $/; exit(<$s> =~ /Z9 update cache/ ? 0 : 1)' "$c" 2>/dev/null; then
    echo "http://$c:80"
    exit 0
  fi
done
exit 0
"##
    .replace("SERVERS", &servers.join("|"))
    .replace("CACHES", &hosts.replace(',', " "))
    .replace("HELLO", super::update_cache::HELLO)
}

/// In what `apt-config dump` prints: another program already looks for a proxy.
#[cfg(any(target_os = "linux", test))]
fn somebody_else_looks(dump: &str) -> bool {
    dump.lines().filter_map(|l| l.split_once(' ')).any(|(name, value)| {
        let name = name.to_ascii_lowercase();
        (name == "acquire::http::proxy-auto-detect" || name == "acquire::http::proxyautodetect") && !value.contains(SCRIPT) && !value.trim_matches(['"', ';']).is_empty()
    })
}

#[cfg(any(target_os = "linux", test))]
const SCRIPT: &str = "/usr/local/lib/z9-update-cache";

/// Points apt of this computer to the caches of its site, or back to the internet when `hosts` is empty.
#[cfg(target_os = "linux")]
pub fn use_cache(hosts: &str) {
    use std::os::unix::fs::PermissionsExt;
    const SETTING: &str = "/etc/apt/apt.conf.d/90z9-update-cache";
    static LAST: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);
    if !hosts.bytes().all(|b| b.is_ascii_digit() || b == b'.' || b == b',') {
        return;
    }
    let Ok(mut last) = LAST.lock() else { return };
    if last.as_deref() == Some(hosts) {
        return;
    }
    let gone = |path: &str| match std::fs::remove_file(path) {
        Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(e),
        _ => Ok(()),
    };
    // Written beside it and moved into place: apt may be reading it just now.
    let write = |path: &str, text: &str, mode: u32| -> std::io::Result<()> {
        let new = if path == SETTING { "/etc/apt/.z9-update-cache.new".to_string() } else { format!("{path}.new") };
        std::fs::write(&new, text)?;
        std::fs::set_permissions(&new, std::fs::Permissions::from_mode(mode))?;
        std::fs::rename(&new, path)
    };
    let done = if hosts.is_empty() {
        gone(SETTING).and_then(|()| gone(SCRIPT))
    } else {
        let Ok(dump) = std::process::Command::new("apt-config").arg("dump").output() else { return }; // no apt here
        if somebody_else_looks(&String::from_utf8_lossy(&dump.stdout)) {
            return;
        }
        std::fs::create_dir_all("/usr/local/lib")
            .and_then(|()| write(SCRIPT, &script(hosts), 0o755))
            .and_then(|()| write(SETTING, &format!("// Written by the Z9 agent, which also removes it.\nAcquire::http::Proxy-Auto-Detect \"{SCRIPT}\";\n"), 0o644))
    };
    match done {
        Ok(()) => *last = Some(hosts.to_string()),
        Err(e) => eprintln!("[lannoc-agent] update cache: the setting of apt could not be changed: {e}"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_package_servers_and_what_never_changes() {
        for good in ["archive.ubuntu.com", "fi.archive.ubuntu.com", "deb.debian.org", "security.debian.org", "archive.raspberrypi.com"] {
            assert!(is_package_host(good), "{good}");
        }
        for bad in ["", "evilubuntu.com", "ubuntu.com.example", "192.168.1.1", "x@ubuntu.com", "ubuntu.com:81"] {
            assert!(!is_package_host(bad), "{bad}");
        }
        for (file, never) in [("/ubuntu/pool/main/a/a_1_amd64.deb", true), ("/ubuntu/dists/x/main/by-hash/SHA256/00", true), ("/ubuntu/dists/x/InRelease", false), ("/pool/", false)] {
            assert_eq!(never_changes(file), never, "{file}");
        }
    }

    #[test]
    fn a_company_setting_stays() {
        assert!(!somebody_else_looks("Acquire \"\";\nAcquire::http \"\";\nAcquire::http::Proxy-Auto-Detect \"\";\n"));
        assert!(!somebody_else_looks("Acquire::http::Proxy-Auto-Detect \"/usr/local/lib/z9-update-cache\";\n"));
        assert!(somebody_else_looks("Acquire::http::Proxy-Auto-Detect \"/usr/bin/auto-apt-proxy\";\n"));
        assert!(somebody_else_looks("Acquire::http::ProxyAutoDetect \"/opt/x\";\n"));
        let text = script("192.0.2.10,192.0.2.11");
        assert!(text.contains("for c in 192.0.2.10 192.0.2.11; do") && text.contains("ubuntu.com|*.ubuntu.com|debian.org|") && text.contains("GET /z9-update-cache HTTP"));
    }

    #[test]
    fn a_list_is_handed_on_as_it_is() {
        let origin = std::net::TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let at = origin.local_addr().unwrap();
        let t = std::thread::spawn(move || {
            let mut heads = Vec::new();
            for answer in ["HTTP/1.1 200 OK\r\nLast-Modified: Mon, 28 Dec 2026 09:45:13 GMT\r\nContent-Length: 4\r\n\r\nlist", "HTTP/1.1 304 Not Modified\r\nETag: \"a\"\r\n\r\n", "HTTP/1.1 404 Not Found\r\nContent-Length: 2\r\n\r\nno"] {
                let (mut s, _) = origin.accept().unwrap();
                let (mut head, mut buf) = (Vec::new(), [0u8; 1024]);
                while !head.ends_with(b"\r\n\r\n") {
                    let n = s.read(&mut buf).unwrap();
                    head.extend_from_slice(&buf[..n]);
                }
                heads.push(String::from_utf8(head).unwrap().to_ascii_lowercase());
                s.write_all(answer.replace("\r\n\r\n", "\r\nConnection: close\r\n\r\n").as_bytes()).unwrap();
            }
            heads
        });
        let client = reqwest::blocking::Client::builder().no_proxy().build().unwrap();
        let raw = b"GET http://archive.ubuntu.com/InRelease HTTP/1.1\r\nHost: archive.ubuntu.com\r\nIf-Modified-Since: Mon, 28 Dec 2026 09:45:13 GMT\r\nCookie: x\r\n\r\n";
        let req = Request::read(&mut &raw[..], &mut Vec::new()).unwrap();
        let mut answers = Vec::new();
        for want in [4, 0, 2] {
            let mut out = Vec::new();
            assert_eq!(pass_on(&client, &format!("http://{at}/InRelease"), &req, &mut out).unwrap(), want);
            answers.push(String::from_utf8(out).unwrap());
        }
        assert!(answers[0].starts_with("HTTP/1.1 200 OK\r\n") && answers[0].contains("last-modified: Mon, 28") && answers[0].ends_with("Content-Length: 4\r\n\r\nlist"), "{}", answers[0]);
        assert!(answers[1].starts_with("HTTP/1.1 304 ") && answers[1].ends_with("\r\n\r\n"), "{}", answers[1]);
        assert!(answers[2].starts_with("HTTP/1.1 404 ") && answers[2].ends_with("no"), "{}", answers[2]);
        let heads = t.join().unwrap();
        assert!(heads.iter().all(|h| h.contains("if-modified-since: mon, 28 dec 2026 09:45:13 gmt") && !h.contains("cookie")));
    }
}
