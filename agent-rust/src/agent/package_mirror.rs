//! The part of the update cache that answers under its own address: `/z9-mirror/<real server>/<path>`.
//!
//! A proxy can't look into https, so computers whose sources use https ask this address instead, and the mirror asks the
//! real server over https. How a computer is pointed here, and how it finds the internet when this server is off, is
//! in mirror_clients.rs. The packages stay signed: apt, dnf and Flatpak check them as before.

use super::apt_cache;

pub(super) const PATH: &str = "/z9-mirror/";
/// Servers of packages that are known; an administrator can add more.
pub(super) const KNOWN: &[&str] = &[
    // dnf and yum
    "fedoraproject.org", "rockylinux.org", "almalinux.org", "stream.centos.org", "vault.centos.org",
    // apt and dnf
    "download.docker.com", "packages.microsoft.com", "apt.postgresql.org", "download.postgresql.org", "deb.nodesource.com",
    "rpm.nodesource.com", "pkgs.k8s.io", "packages.grafana.com", "apt.grafana.com", "rpm.grafana.com",
    "apt.releases.hashicorp.com", "rpm.releases.hashicorp.com",
    // zypper and pacman
    "cdn.opensuse.org", "geo.mirror.pkgbuild.com",
    // Flatpak and Homebrew
    "dl.flathub.org", "ghcr.io",
];
/// Homebrew's files are handed out by a second server, named in the answer of the first one.
const SECOND: &[(&str, &str)] = &[("ghcr.io", "pkg-containers.githubusercontent.com")];

pub(super) fn is_name(host: &str) -> bool {
    host.contains('.') && !host.starts_with('.') && host.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
        && host.bytes().any(|b| b.is_ascii_alphabetic()) && !host.rsplit('.').next().unwrap_or("").bytes().all(|b| b.is_ascii_digit())
}

fn belongs(host: &str, to: &str) -> bool {
    host == to || host.strip_suffix(to).is_some_and(|rest| rest.ends_with('.'))
}

/// Added servers count only as they are written, without the names below them.
pub(super) fn is_allowed(host: &str, more: &[String]) -> bool {
    is_name(host) && (apt_cache::is_package_host(host) || KNOWN.iter().any(|k| belongs(host, k)) || more.iter().any(|m| m == host))
}

/// (server, path with its query) of a request to the mirror.
pub(super) fn asked(target: &str) -> Option<(String, String)> {
    let rest = target.strip_prefix(PATH)?;
    let at = rest.find('/')?;
    let (host, path) = (rest[..at].to_ascii_lowercase(), &rest[at..]);
    let file = path.split('?').next().unwrap_or("").to_ascii_lowercase();
    // ghcr.io holds much more than Homebrew.
    let ours = host != "ghcr.io" || path.starts_with("/v2/homebrew/");
    let climbs = file.split('/').any(|p| p == ".." || p == ".") || file.contains("%2e") || file.contains("%2f") || file.contains('\\');
    (is_name(&host) && ours && !climbs).then(|| (host, path.to_string()))
}

fn is_hex(s: &str, len: usize) -> bool {
    s.len() == len && s.bytes().all(|b| b.is_ascii_hexdigit())
}

/// Files that are named after what is in them, or that get a new name when they change.
pub(super) fn never_changes(host: &str, path: &str) -> bool {
    let file = path.split('?').next().unwrap_or("");
    let name = file.rsplit('/').next().unwrap_or("");
    match host {
        "ghcr.io" => file.contains("/blobs/sha256:"),
        "dl.flathub.org" => ["/objects/", "/deltas/", "/summaries/"].iter().any(|d| file.contains(d)) && !name.is_empty(),
        _ => {
            apt_cache::never_changes(file)
                || name.ends_with(".rpm")
                || name.ends_with(".deb")
                || [".pkg.tar.zst", ".pkg.tar.xz"].iter().any(|e| name.strip_suffix(".sig").unwrap_or(name).ends_with(e))
                || (file.contains("/repodata/") && (is_hex(name.split('-').next().unwrap_or(""), 64) || is_hex(name.split('-').next().unwrap_or(""), 128)))
        }
    }
}

/// The name says what is in the file, so another date from another server means nothing.
pub(super) fn named_by_content(host: &str) -> bool {
    host == "ghcr.io" || host == "dl.flathub.org"
}

/// Where the answer of `host` may lead to: no other server is asked.
pub(super) fn may_lead_to(host: &str, location: &str) -> bool {
    let Some(to) = location.strip_prefix("https://").and_then(|r| r.split('/').next()) else { return false };
    to == host || SECOND.iter().any(|(from, second)| *from == host && *second == to)
}

/// Homebrew's store wants a sign-in from everybody, and this one is for everybody.
pub(super) fn sign_in(host: &str) -> Option<&'static str> {
    (host == "ghcr.io").then_some("Bearer QQ==")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_servers_and_added_ones() {
        let more = vec!["repo.example.com".to_string()];
        for good in ["dl.fedoraproject.org", "dl.rockylinux.org", "deb.debian.org", "repo.example.com", "ghcr.io"] {
            assert!(is_allowed(good, &more), "{good}");
        }
        for bad in ["example.com", "a.repo.example.com", "evilrockylinux.org", "192.168.1.1", "10.1", "localhost", "x@ghcr.io", "ghcr.io:81", ".ghcr.io", ""] {
            assert!(!is_allowed(bad, &more), "{bad}");
        }
    }

    #[test]
    fn the_server_and_the_path() {
        assert_eq!(asked("/z9-mirror/Dl.FedoraProject.org/pub/a.rpm?x=1"), Some(("dl.fedoraproject.org".into(), "/pub/a.rpm?x=1".into())));
        assert!(asked("/z9-mirror/ghcr.io/v2/homebrew/core/jq/blobs/sha256:00").is_some());
        for bad in ["/other/ghcr.io/x", "/z9-mirror/dl.fedoraproject.org", "/z9-mirror/ghcr.io/v2/someone/else", "/z9-mirror/ghcr.io/v2/homebrew/../someone/x",
            "/z9-mirror/ghcr.io/v2/homebrew/%2E%2e/someone/x", "/z9-mirror//x", "/z9-mirror/127.0.0.1/x"] {
            assert_eq!(asked(bad), None, "{bad}");
        }
    }

    #[test]
    fn lists_are_asked_for_each_time() {
        let sum = "a".repeat(64);
        for (host, path, never) in [
            ("dl.fedoraproject.org", format!("/x/repodata/{sum}-primary.xml.zst"), true),
            ("dl.fedoraproject.org", "/x/repodata/repomd.xml".into(), false),
            ("dl.fedoraproject.org", "/x/Packages/h/hello-1-1.x86_64.rpm".into(), true),
            ("download.docker.com", "/linux/debian/dists/trixie/InRelease".into(), false),
            ("download.docker.com", "/linux/debian/dists/trixie/pool/stable/amd64/a.deb".into(), true),
            ("cdn.opensuse.org", format!("/tumbleweed/repo/oss/repodata/{sum}{sum}-primary.xml.zst"), true),
            ("geo.mirror.pkgbuild.com", "/core/os/x86_64/tree-2.2.1-1-x86_64.pkg.tar.zst".into(), true),
            ("geo.mirror.pkgbuild.com", "/core/os/x86_64/tree-2.2.1-1-x86_64.pkg.tar.zst.sig".into(), true),
            ("geo.mirror.pkgbuild.com", "/core/os/x86_64/core.db".into(), false),
            ("dl.flathub.org", "/repo/objects/00/11.filez".into(), true),
            ("dl.flathub.org", "/repo/summary.idx".into(), false),
            ("dl.flathub.org", "/repo/delta-indexes/aa/bb.index".into(), false),
            ("ghcr.io", format!("/v2/homebrew/core/jq/blobs/sha256:{sum}"), true),
            ("ghcr.io", "/v2/homebrew/core/jq/manifests/1.8".into(), false),
        ] {
            assert_eq!(never_changes(host, &path), never, "{host}{path}");
        }
        assert!(may_lead_to("ghcr.io", "https://pkg-containers.githubusercontent.com/ghcr1/x?sig=1") && !may_lead_to("ghcr.io", "https://example.com/x"));
        assert!(!may_lead_to("dl.fedoraproject.org", "https://pkg-containers.githubusercontent.com/x") && !may_lead_to("ghcr.io", "http://ghcr.io/x"));
    }
}
