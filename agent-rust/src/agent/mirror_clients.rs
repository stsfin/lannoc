//! Points the package managers of this computer to the mirror of its site (package_mirror.rs), and back.
//!
//! dnf, yum, apt and pacman get two addresses, the mirror first and the internet second, so they go on when the mirror
//! is off. zypper asks a small script for the address each time, which looks whether the mirror answers.
//! Flatpak knows only one address and Homebrew waits long for a dead one, so for all of them the agent looks at every
//! check-in whether the mirror answers, and puts the old settings back when it does not.

use super::package_mirror::{is_allowed, PATH};

const BEGIN: &str = "# Z9 update cache: written by the agent, which also removes it";
const END: &str = "# Z9 update cache: end";
/// In front of a line that rests while the mirror is in use.
const REST: &str = "#z9-update-cache# ";

/// What a computer uses now.
pub(super) struct Mirror<'a> {
    pub(super) caches: &'a [String],
    pub(super) more: &'a [String],
}

impl Mirror<'_> {
    /// The address of `url` at each cache; None for a server that the mirror does not serve.
    pub(super) fn of(&self, url: &str) -> Option<Vec<String>> {
        let rest = url.strip_prefix("https://").or_else(|| url.strip_prefix("http://"))?;
        let plain = rest.bytes().all(|b| b.is_ascii_alphanumeric() || b"/._~+-$:{}".contains(&b));
        let host = rest.split('/').next()?;
        (plain && !self.caches.is_empty() && is_allowed(host, self.more)).then(|| self.caches.iter().map(|c| format!("http://{c}{PATH}{rest}")).collect())
    }
}

/// Takes out what `dnf_file` and `brew_file` have put in.
fn without_ours(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut ours = false;
    for line in text.split_inclusive('\n') {
        match line.trim_end() {
            BEGIN => ours = true,
            END => ours = false,
            _ if ours => {}
            _ => out.push_str(line.strip_prefix(REST).unwrap_or(line)),
        }
    }
    out
}

// ---- dnf and yum

/// One repository of a .repo file.
#[derive(Default)]
struct Repo {
    id: String,
    enabled: bool,
    urls: Vec<String>,
    /// A metalink or mirrorlist, which only names servers of the internet.
    listed: bool,
    /// The address in the comment that the distribution leaves there.
    hint: String,
}

fn repos(text: &str) -> Vec<Repo> {
    let mut all: Vec<Repo> = Vec::new();
    let mut in_urls = false;
    for line in text.lines() {
        let l = line.trim();
        if let Some(id) = l.strip_prefix('[').and_then(|l| l.split_once(']')).map(|(id, _)| id) {
            all.push(Repo { id: id.to_string(), enabled: true, ..Default::default() });
            in_urls = false;
            continue;
        }
        let Some(repo) = all.last_mut() else { continue };
        let (more, words) = (in_urls && line.starts_with([' ', '\t']), |v: &str| v.split([' ', '\t', ',']).filter(|u| !u.is_empty()).map(str::to_string).collect::<Vec<_>>());
        if more {
            repo.urls.extend(words(l));
            continue;
        }
        let comment = l.strip_prefix('#').map(str::trim);
        let Some((name, value)) = comment.unwrap_or(l).split_once('=').map(|(n, v)| (n.trim(), v.trim())) else {
            in_urls &= l.is_empty();
            continue;
        };
        in_urls = comment.is_none() && name == "baseurl";
        match (name, comment.is_some()) {
            ("baseurl", true) if repo.hint.is_empty() => repo.hint = value.to_string(),
            ("baseurl", false) => repo.urls = words(value),
            ("metalink" | "mirrorlist", false) => repo.listed |= !value.is_empty(),
            ("enabled", false) => repo.enabled = !matches!(value.to_ascii_lowercase().as_str(), "0" | "false" | "no" | "off"),
            _ => {}
        }
    }
    all
}

/// The addresses for a repository, the mirror first. None: it stays as it is.
fn dnf_addresses(repo: &Repo, mirror: &Mirror) -> Option<String> {
    if !repo.enabled {
        return None;
    }
    let internet: Vec<String> = if repo.listed {
        let hint = repo.hint.replacen("http://download.example/", "https://dl.fedoraproject.org/", 1).replacen("http://", "https://", 1);
        let stream = match repo.id.as_str() {
            "baseos" => "BaseOS",
            "appstream" => "AppStream",
            "crb" => "CRB",
            _ => "",
        };
        // CentOS Stream leaves no address in a comment.
        vec![if hint.is_empty() && !stream.is_empty() { format!("https://mirror.stream.centos.org/$stream/{stream}/$basearch/os/") } else { hint }]
    } else {
        repo.urls.clone()
    };
    let mut all = mirror.of(internet.first()?)?;
    all.extend(internet);
    Some(all.join(","))
}

/// A .repo file with the mirror in it. yum of version 7 picks one of several addresses by chance unless it is told not to.
pub(super) fn dnf_file(text: &str, mirror: &Mirror, yum7: bool) -> String {
    let own = without_ours(text);
    let mut new = repos(&own).into_iter().map(|r| dnf_addresses(&r, mirror)).collect::<Vec<_>>().into_iter();
    let (mut out, mut change, mut resting) = (String::new(), false, false);
    for line in own.split_inclusive('\n') {
        let l = line.trim();
        if l.starts_with('[') && l.contains(']') {
            out.push_str(line);
            let urls = new.next().flatten();
            (change, resting) = (urls.is_some(), false);
            if let Some(urls) = urls {
                let nl = if line.ends_with('\n') { "" } else { "\n" };
                let first = if yum7 { "failovermethod=priority\n" } else { "" };
                out.push_str(&format!("{nl}{BEGIN}\nbaseurl={urls}\n{first}{END}\n"));
            }
            continue;
        }
        let name = l.split('=').next().unwrap_or("").trim();
        resting = change && l.contains('=') && ["baseurl", "metalink", "mirrorlist"].contains(&name) || resting && line.starts_with([' ', '\t']) && !l.is_empty();
        if resting {
            out.push_str(REST);
        }
        out.push_str(line);
    }
    out
}

/// dnf 5 reads changes from a folder of its own, so the files of the distribution stay as they are.
pub(super) fn dnf5_override(texts: &[String], mirror: &Mirror) -> String {
    let mut out = String::new();
    let mut seen = std::collections::HashSet::new();
    for repo in texts.iter().flat_map(|t| repos(t)) {
        if !seen.insert(repo.id.clone()) {
            continue;
        }
        if let Some(urls) = dnf_addresses(&repo, mirror) {
            out.push_str(&format!("\n[{}]\nmetalink=\nmirrorlist=\nbaseurl={urls}\n", repo.id));
        }
    }
    if out.is_empty() { out } else { format!("{BEGIN}\n{out}") }
}

// ---- apt

const APT_DIR: &str = "/etc/apt/z9-mirror";

/// The name of the list for an address: `<name>.list` holds where apt looks, `<name>.from` the address itself.
fn apt_name(url: &str) -> String {
    use sha2::{Digest, Sha256};
    hex::encode(&Sha256::digest(url.as_bytes())[..8])
}

/// Every address in a sources file that `change` knows another one for is replaced. Comments and options stay.
pub(super) fn apt_file(text: &str, deb822: bool, change: &mut dyn FnMut(&str) -> Option<String>) -> String {
    let mut out = String::with_capacity(text.len());
    let mut in_uris = false;
    for line in text.split_inclusive('\n') {
        if deb822 && !line.starts_with([' ', '\t', '#']) {
            in_uris = line.split(':').next().is_some_and(|n| n.eq_ignore_ascii_case("uris"));
        }
        if line.trim_start().starts_with('#') || deb822 && !in_uris {
            out.push_str(line);
            continue;
        }
        for word in line.split_inclusive([' ', '\t', '\r', '\n']) {
            let bare = word.trim_end();
            // "URIs:https://…" without a space is allowed too
            let (head, url) = match bare.split_once(':') {
                Some((n, rest)) if deb822 && n.eq_ignore_ascii_case("uris") => bare.split_at(bare.len() - rest.len()),
                _ => ("", bare),
            };
            match change(url) {
                Some(new) => out.push_str(&format!("{head}{new}{}", &word[bare.len()..])),
                None => out.push_str(word),
            }
        }
    }
    out
}

/// What apt reads for one address: the mirror first, then the internet.
pub(super) fn apt_list(url: &str, mirrors: &[String]) -> String {
    let end = if url.ends_with('/') { "" } else { "/" };
    let first: String = mirrors.iter().map(|m| format!("{m}{end}\tpriority:1\n")).collect();
    format!("{first}{url}{end}\tpriority:2\n")
}

// ---- Homebrew

/// Homebrew's settings for all users. None: somebody has set one of them already. The token is the one Homebrew itself
/// uses for everybody; with another address it leaves it out, and could then not go back to the internet.
pub(super) fn brew_file(text: &str, mirror: &Mirror) -> Option<String> {
    let mut own = without_ours(text);
    let Some(first) = mirror.of("https://ghcr.io").and_then(|m| m.into_iter().next()) else { return Some(own) };
    if own.lines().any(|l| ["HOMEBREW_ARTIFACT_DOMAIN", "HOMEBREW_BOTTLE_DOMAIN", "HOMEBREW_DOCKER_REGISTRY"].iter().any(|n| l.trim_start().starts_with(n))) {
        return None;
    }
    if !own.is_empty() && !own.ends_with('\n') {
        own.push('\n');
    }
    Some(format!("{own}{BEGIN}\nHOMEBREW_ARTIFACT_DOMAIN={first}\nHOMEBREW_DOCKER_REGISTRY_TOKEN=QQ==\n{END}\n"))
}

// ---- pacman

/// Where the packages come from. The computers of a site have to ask for the same server to share what is kept.
const ARCH: &str = "https://geo.mirror.pkgbuild.com/$repo/os/$arch";

/// The list of servers with the mirror in front, as a "cache server": pacman asks it for packages only, never for the
/// list of packages, and goes on with the next server when it does not answer.
pub(super) fn pacman_file(text: &str, mirror: &Mirror) -> String {
    let own = without_ours(text);
    let mut servers = own.lines().filter_map(|l| l.trim().strip_prefix("Server")).filter_map(|l| l.trim_start().strip_prefix('=')).map(|u| u.trim().trim_end_matches('/')).peekable();
    // Other distributions keep other packages under the same names, in other folders.
    if servers.peek().is_none() || !servers.all(|u| u.ends_with("/$repo/os/$arch")) {
        return own;
    }
    let Some(all) = mirror.of(ARCH) else { return own };
    let first: String = all.iter().map(|u| format!("CacheServer = {u}\n")).collect();
    format!("{BEGIN}\n{first}{END}\n{own}")
}

/// `CacheServer` exists from pacman 6.1 on.
pub(super) fn pacman_can(version: &str) -> bool {
    let Some(v) = version.split("Pacman v").nth(1) else { return false };
    let mut n = v.split(|c: char| !c.is_ascii_digit()).map(|n| n.parse::<u32>().unwrap_or(0));
    (n.next(), n.next()) >= (Some(6), Some(1))
}

// ---- zypper

/// In front of an address: zypper then asks the script of this name for the real one.
const ASK: &str = "plugin:/z9-update-cache?url=";
const SUSE: &[&str] = &["http://cdn.opensuse.org/", "https://cdn.opensuse.org/", "http://download.opensuse.org/", "https://download.opensuse.org/"];
/// The parts that cdn.opensuse.org has under the same path as download.opensuse.org.
const SUSE_PARTS: &[&str] = &["tumbleweed/", "slowroll/", "distribution/", "update/", "ports/"];

/// An address without our script in front, also after zypper has written it down in its own way.
fn zypp_own(url: &str) -> Option<String> {
    let (head, rest) = url.split_once("z9-update-cache?url=")?;
    head.starts_with("plugin:").then(|| rest.replace("%3A", ":").replace("%3a", ":").replace("%2F", "/").replace("%2f", "/").replace("%3F", "?").replace("%3f", "?").replace("%3D", "=").replace("%3d", "="))
}

/// A .repo file of zypper whose openSUSE addresses go through the script, or `use_it` false: as it was.
pub(super) fn zypp_file(text: &str, use_it: bool) -> String {
    let mut out = String::with_capacity(text.len());
    for line in text.split_inclusive('\n') {
        let bare = line.trim_end();
        let Some(url) = bare.strip_prefix("baseurl=").map(str::trim) else {
            out.push_str(line);
            continue;
        };
        let own = zypp_own(url).unwrap_or_else(|| url.to_string());
        let ours = SUSE.iter().filter_map(|s| own.strip_prefix(s)).any(|rest| SUSE_PARTS.iter().any(|p| rest.starts_with(p)));
        let ask = if use_it && ours { ASK } else { "" };
        out.push_str(&format!("baseurl={ask}{own}{}", &line[bare.len()..]));
    }
    out
}

/// The list from which openSUSE writes its .repo files again and again. The addresses of the keys stay.
pub(super) fn zypp_index(text: &str, use_it: bool) -> String {
    let own = text.replace(&format!("url=\"{ASK}"), "url=\"");
    if use_it && own.contains("disturl=\"http://cdn.opensuse.org\"") { own.replace("<repo url=\"%{disturl}/", &format!("<repo url=\"{ASK}%{{disturl}}/")) } else { own }
}

/// Answers zypper with the address at the cache, or with the usual one when no cache answers.
pub(super) fn zypp_script(caches: &[String]) -> String {
    r##"#!/bin/bash
# Written by the Z9 agent, which also removes it: packages come from the update cache of this site while it answers.
url=
while IFS= read -r line && [ -n "$line" ]; do
  case "$line" in url:*) url="${line#url:}"; url="${url# }" ;; esac
done
new="$url"
for c in CACHES; do
  h="${c%%:*}"; p="${c#"$h"}"; p="${p#:}"
  if timeout 3 bash -c 'exec 3<>"/dev/tcp/$1/$2" && printf "GET HELLO HTTP/1.0\r\n\r\n" >&3 && grep -q "Z9 update cache" <&3' _ "$h" "${p:-80}" 2>/dev/null; then
    rest="${url#*://}"
    new="http://$cMIRRORcdn.opensuse.org/${rest#*/}"
    break
  fi
done
printf 'RESOLVEDURL\n\n%s\0' "$new"
"##
    .replace("$cMIRROR", &format!("$c{PATH}"))
    .replace("CACHES", &caches.join(" "))
    .replace("HELLO", super::update_cache::HELLO)
}

// ---- this computer

#[cfg(unix)]
pub use system::use_mirror;

#[cfg(unix)]
mod system {
    use super::*;
    use crate::agent::config::PackageMirrorSpec;
    use std::fs;
    use std::io::{ErrorKind, Read, Write};
    use std::net::{IpAddr, SocketAddr, TcpStream};
    use std::os::unix::fs::PermissionsExt;
    use std::path::{Path, PathBuf};
    use std::process::Command;
    use std::time::Duration;

    fn answers(cache: &str) -> bool {
        let Ok(ip) = cache.parse::<IpAddr>() else { return false };
        let Ok(mut s) = TcpStream::connect_timeout(&SocketAddr::new(ip, 80), Duration::from_secs(2)) else { return false };
        let _ = s.set_read_timeout(Some(Duration::from_secs(3)));
        let mut got = String::new();
        s.write_all(format!("GET {} HTTP/1.0\r\n\r\n", crate::agent::update_cache::HELLO).as_bytes()).is_ok()
            && s.take(500).read_to_string(&mut got).is_ok()
            && got.contains("Z9 update cache")
    }

    fn told<T>(what: &Path, r: std::io::Result<T>) -> Option<T> {
        r.map_err(|e| eprintln!("[lannoc-agent] update cache: {}: {e}", what.display())).ok()
    }

    fn read(path: &Path) -> std::io::Result<String> {
        match fs::read_to_string(path) {
            Err(e) if e.kind() == ErrorKind::NotFound => Ok(String::new()),
            other => other,
        }
    }

    /// Written beside it and moved into place: a package manager may be reading it just now.
    fn write(path: &Path, text: &str) -> std::io::Result<()> {
        if fs::read_to_string(path).is_ok_and(|old| old == text) {
            return Ok(());
        }
        let mode = fs::metadata(path).map(|m| m.permissions().mode()).unwrap_or(0o644);
        let new = path.with_file_name(format!(".{}.z9-new", path.file_name().unwrap_or_default().to_string_lossy()));
        fs::write(&new, text)?;
        fs::set_permissions(&new, fs::Permissions::from_mode(mode))?;
        fs::rename(&new, path)
    }

    fn change(path: &Path, old: &str, new: &str) {
        if old != new {
            told(path, write(path, new));
        }
    }

    /// Plain files of a folder with this ending; a link may lead to a file that belongs to somebody else.
    fn files(dir: &str, ending: &str) -> Vec<PathBuf> {
        let mut all: Vec<PathBuf> = fs::read_dir(dir).into_iter().flatten().flatten().filter(|e| e.file_type().is_ok_and(|t| t.is_file())).map(|e| e.path()).collect();
        all.retain(|p| p.extension().is_some_and(|x| x == ending));
        all.sort();
        all
    }

    fn dnf(mirror: &Mirror) {
        const OVERRIDE: &str = "/etc/dnf/repos.override.d/90-z9-update-cache.repo";
        if Path::new("/usr/bin/dnf5").exists() {
            // Newer Fedora keeps its own in /usr/share. What stands in /etc counts first.
            let all = ["/etc/yum.repos.d", "/etc/distro.repos.d", "/usr/share/dnf5/repos.d"].iter().flat_map(|d| files(d, "repo"));
            let texts: Vec<String> = all.collect::<Vec<_>>().iter().filter_map(|p| told(p, read(p))).collect();
            let (path, new) = (Path::new(OVERRIDE), dnf5_override(&texts, mirror));
            if new.is_empty() {
                if path.exists() {
                    told(path, fs::remove_file(path));
                }
            } else if told(path, fs::create_dir_all("/etc/dnf/repos.override.d")).is_some() {
                change(path, &fs::read_to_string(path).unwrap_or_default(), &new);
            }
            return;
        }
        let yum7 = !Path::new("/usr/bin/dnf").exists();
        for path in files("/etc/yum.repos.d", "repo") {
            if let Some(old) = told(&path, read(&path)) {
                change(&path, &old, &dnf_file(&old, mirror, yum7));
            }
        }
    }

    fn apt(mirror: &Mirror) {
        let dir = Path::new(APT_DIR);
        // From apt 1.6 on. Without it only an old state is taken back.
        let can = Path::new("/usr/lib/apt/methods/mirror+file").exists();
        if !Path::new("/etc/apt").is_dir() || !can && !dir.is_dir() {
            return;
        }
        // Rules that name a server ("Pin: origin …") would no longer find it.
        let mut rules = fs::read_to_string("/etc/apt/preferences").unwrap_or_default();
        for path in fs::read_dir("/etc/apt/preferences.d").into_iter().flatten().chain(fs::read_dir("/etc/apt/apt.conf.d").into_iter().flatten()).flatten() {
            rules.push_str(&fs::read_to_string(path.path()).unwrap_or_default());
        }
        let known: std::collections::HashMap<String, String> = files(APT_DIR, "from")
            .iter()
            .filter_map(|p| Some((format!("mirror+file:{}", p.with_extension("list").display()), fs::read_to_string(p).ok()?.trim().to_string())))
            .collect();
        let mut used: Vec<String> = Vec::new();
        let mut sources: Vec<(PathBuf, bool)> = vec![("/etc/apt/sources.list".into(), false)];
        sources.extend(files("/etc/apt/sources.list.d", "list").into_iter().map(|p| (p, false)));
        sources.extend(files("/etc/apt/sources.list.d", "sources").into_iter().map(|p| (p, true)));
        let mut whole = true;
        for (path, deb822) in sources {
            let Some(old) = told(&path, read(&path)) else {
                whole = false;
                continue;
            };
            let own = apt_file(&old, deb822, &mut |word| known.get(word).cloned());
            let new = apt_file(&own, deb822, &mut |url| {
                let host = url.strip_prefix("https://")?.split('/').next()?;
                let mirrors = mirror.of(url).filter(|_| can && !rules.contains(host))?;
                let name = apt_name(url);
                let (list, from) = (dir.join(format!("{name}.list")), dir.join(format!("{name}.from")));
                told(dir, fs::create_dir_all(dir))?;
                told(&from, write(&from, &format!("{url}\n")))?;
                told(&list, write(&list, &apt_list(url, &mirrors)))?;
                used.push(name.clone());
                Some(format!("mirror+file:{}", list.display()))
            });
            if old != new && told(&path, write(&path, &new)).is_none() {
                whole = false;
            }
        }
        // Lists that nobody names any more. After an error all stay: a source may still point to one.
        if whole {
            for path in files(APT_DIR, "list").into_iter().chain(files(APT_DIR, "from")) {
                if !path.file_stem().is_some_and(|n| used.iter().any(|u| n == u.as_str())) {
                    told(&path, fs::remove_file(&path));
                }
            }
            if used.is_empty() && dir.is_dir() {
                told(dir, fs::remove_dir(dir));
            }
        }
    }

    /// Flatpak notes that the address was set by hand, so it keeps it.
    fn flatpak(mirror: &Mirror) {
        const NOTE: &str = "/var/lib/z9-update-cache-flatpak";
        let note = Path::new(NOTE);
        if mirror.caches.is_empty() && !note.exists() {
            return;
        }
        let Ok(out) = Command::new("flatpak").args(["remotes", "--system", "--columns=name,url"]).output() else { return };
        if !out.status.success() {
            return;
        }
        let mut kept: Vec<(String, String)> = fs::read_to_string(note).unwrap_or_default().lines().filter_map(|l| l.split_once('\t')).map(|(n, u)| (n.into(), u.into())).collect();
        let before = kept.clone();
        for (name, now) in String::from_utf8_lossy(&out.stdout).lines().filter_map(|l| l.split_once('\t')).map(|(n, u)| (n.trim(), u.trim())) {
            let ours = now.contains(PATH);
            let own = if ours { kept.iter().find(|(n, _)| n == name).map(|(_, u)| u.clone()) } else { Some(now.to_string()) };
            let Some(own) = own else { continue };
            let want = mirror.of(&own).and_then(|m| m.into_iter().next()).unwrap_or_else(|| own.clone());
            if want == now {
                continue;
            }
            if want != own && !kept.iter().any(|(n, u)| n == name && *u == own) {
                // Noted first: without it nobody could put the old address back.
                kept.retain(|(n, _)| n != name);
                kept.push((name.to_string(), own.clone()));
                if told(note, write(note, &kept.iter().map(|(n, u)| format!("{n}\t{u}\n")).collect::<String>())).is_none() {
                    return;
                }
            }
            match Command::new("flatpak").args(["remote-modify", "--system", &format!("--url={want}"), name]).output() {
                Ok(o) if o.status.success() => {
                    if want == own {
                        kept.retain(|(n, _)| n != name);
                    }
                }
                Ok(o) => eprintln!("[lannoc-agent] update cache: flatpak: {}", String::from_utf8_lossy(&o.stderr).trim()),
                Err(e) => eprintln!("[lannoc-agent] update cache: flatpak: {e}"),
            }
        }
        if kept.is_empty() && note.exists() {
            told(note, fs::remove_file(note));
        } else if kept != before {
            told(note, write(note, &kept.iter().map(|(n, u)| format!("{n}\t{u}\n")).collect::<String>()));
        }
    }

    fn pacman(mirror: &Mirror) {
        let path = Path::new("/etc/pacman.d/mirrorlist");
        let Ok(old) = fs::read_to_string(path) else { return };
        let system = fs::read_to_string("/etc/os-release").unwrap_or_default();
        let arch = system.lines().any(|l| matches!(l.trim(), "ID=arch" | "ID=endeavouros" | "ID=\"arch\"" | "ID=\"endeavouros\"")) && cfg!(target_arch = "x86_64");
        let can = arch && !mirror.caches.is_empty() && Command::new("pacman").arg("--version").output().is_ok_and(|o| pacman_can(&String::from_utf8_lossy(&o.stdout)));
        change(path, &old, &pacman_file(&old, if can { mirror } else { &Mirror { caches: &[], more: &[] } }));
    }

    fn zypper(mirror: &Mirror) {
        const FOLDER: &str = "/usr/lib/zypp/plugins/urlresolver";
        let script = Path::new(FOLDER).join("z9-update-cache");
        if !Path::new("/etc/zypp/repos.d").is_dir() {
            return;
        }
        let use_it = !mirror.caches.is_empty();
        // The script comes before the first address that needs it, and goes after the last one.
        if use_it {
            let done = fs::create_dir_all(FOLDER).and_then(|()| write(&script, &zypp_script(mirror.caches))).and_then(|()| fs::set_permissions(&script, fs::Permissions::from_mode(0o755)));
            if told(&script, done).is_none() {
                return;
            }
        }
        let mut whole = true;
        let mut each = |path: &Path, new: &dyn Fn(&str) -> String| {
            let done = read(path).and_then(|old| if new(&old) == old { Ok(()) } else { write(path, &new(&old)) });
            whole &= told(path, done).is_some();
        };
        let index = Path::new("/usr/share/zypp/local/service/openSUSE/repo/repoindex.xml");
        // Usually a link to the list of this version of openSUSE.
        if let Ok(index) = fs::canonicalize(index) {
            each(&index, &|t| zypp_index(t, use_it));
        }
        for path in files("/etc/zypp/repos.d", "repo") {
            each(&path, &|t| zypp_file(t, use_it));
        }
        if !use_it && whole && script.exists() {
            told(&script, fs::remove_file(&script));
        }
    }

    fn brew(mirror: &Mirror) {
        let path = Path::new("/etc/homebrew/brew.env");
        let here = ["/opt/homebrew/bin/brew", "/usr/local/bin/brew", "/home/linuxbrew/.linuxbrew/bin/brew"].iter().any(|b| Path::new(b).exists());
        if !here && !path.exists() {
            return;
        }
        let Some(old) = told(path, read(path)) else { return };
        let Some(new) = brew_file(&old, mirror) else { return };
        if new.is_empty() {
            if !old.is_empty() {
                told(path, fs::remove_file(path)); // there was nothing in it but ours
            }
        } else if new != old && told(path, fs::create_dir_all("/etc/homebrew")).is_some() {
            change(path, &old, &new);
        }
    }

    /// Runs at every check-in, and with nothing in it before the agent is removed.
    pub fn use_mirror(spec: &PackageMirrorSpec) {
        let caches: Vec<String> = spec.caches.iter().filter(|c| answers(c)).cloned().collect();
        let mirror = Mirror { caches: &caches, more: &spec.hosts };
        if cfg!(target_os = "linux") {
            dnf(&mirror);
            apt(&mirror);
            zypper(&mirror);
            pacman(&mirror);
            flatpak(&mirror);
        }
        brew(&mirror);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn with<T>(caches: &[&str], f: impl Fn(&Mirror) -> T) -> T {
        let (caches, more): (Vec<String>, _) = (caches.iter().map(|c| c.to_string()).collect(), vec!["repo.example.com".to_string()]);
        f(&Mirror { caches: &caches, more: &more })
    }

    const ROCKY: &str = "[baseos]\nname=Rocky Linux $releasever - BaseOS\nmirrorlist=https://mirrors.rockylinux.org/mirrorlist?arch=$basearch&repo=BaseOS-$releasever$rltype\n#baseurl=http://dl.rockylinux.org/$contentdir/$releasever/BaseOS/$basearch/os/\ngpgcheck=1\nenabled=1\n\n[baseos-source]\nmirrorlist=https://mirrors.rockylinux.org/x\n#baseurl=http://dl.rockylinux.org/y\nenabled=0\n";

    #[test]
    fn a_repo_file_gets_the_mirror_first_and_its_own_text_back() {
        let new = with(&["192.0.2.10"], |m| dnf_file(ROCKY, m, false));
        assert!(new.contains("[baseos]\n# Z9 update cache: written by the agent, which also removes it\nbaseurl=http://192.0.2.10/z9-mirror/dl.rockylinux.org/$contentdir/$releasever/BaseOS/$basearch/os/,https://dl.rockylinux.org/$contentdir/$releasever/BaseOS/$basearch/os/\n# Z9 update cache: end\n"), "{new}");
        assert!(new.contains("\n#z9-update-cache# mirrorlist=https://mirrors.rockylinux.org/mirrorlist?") && new.contains("[baseos-source]\nmirrorlist="), "{new}");
        assert_eq!(with(&["192.0.2.10"], |m| dnf_file(&new, m, false)), new, "a second time changes nothing");
        assert_eq!(with(&[], |m| dnf_file(&new, m, false)), ROCKY);
        let several = "[own]\nbaseurl=https://repo.example.com/a\n  https://other.example.com/a\ngpgcheck=1\n[no]\nbaseurl=https://unknown.example.com/b";
        let new = with(&["192.0.2.10", "192.0.2.11"], |m| dnf_file(several, m, true));
        assert!(new.contains("\nbaseurl=http://192.0.2.10/z9-mirror/repo.example.com/a,http://192.0.2.11/z9-mirror/repo.example.com/a,https://repo.example.com/a,https://other.example.com/a\nfailovermethod=priority\n"), "{new}");
        assert!(new.contains("\n#z9-update-cache#   https://other") && new.ends_with("[no]\nbaseurl=https://unknown.example.com/b"), "{new}");
        assert_eq!(with(&[], |m| dnf_file(&new, m, true)), several);
    }

    #[test]
    fn dnf5_keeps_the_files_of_the_distribution() {
        let fedora = "[fedora]\nname=Fedora\n#baseurl=http://download.example/pub/fedora/linux/releases/$releasever/Everything/$basearch/os/\nmetalink=https://mirrors.fedoraproject.org/metalink?repo=fedora-$releasever&arch=$basearch\nenabled=1\n".to_string();
        let stream = "[baseos]\nmetalink=https://mirrors.centos.org/metalink?repo=centos-baseos-$stream&arch=$basearch&protocol=https,http\nenabled=1\n[extras-common]\nmetalink=https://mirrors.centos.org/x\n".to_string();
        let new = with(&["192.0.2.10"], |m| dnf5_override(&[fedora.clone(), stream.clone()], m));
        assert!(new.contains("[fedora]\nmetalink=\nmirrorlist=\nbaseurl=http://192.0.2.10/z9-mirror/dl.fedoraproject.org/pub/fedora/linux/releases/$releasever/Everything/$basearch/os/,https://dl.fedoraproject.org/pub/"), "{new}");
        assert!(new.contains("https://mirror.stream.centos.org/$stream/BaseOS/$basearch/os/") && !new.contains("extras"), "{new}");
        let own = "[fedora]\nbaseurl=https://repo.example.com/f\n".to_string();
        let new = with(&["192.0.2.10"], |m| dnf5_override(&[own.clone(), fedora.clone()], m));
        assert!(new.matches("[fedora]").count() == 1 && new.contains("z9-mirror/repo.example.com/f"), "the first one counts: {new}");
        assert_eq!(with(&[], |m| dnf5_override(&[fedora.clone()], m)), "");
    }

    #[test]
    fn apt_sources_change_only_their_address() {
        let one = "# https://download.docker.com/x\ndeb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable\ndeb http://archive.ubuntu.com/ubuntu noble main\n";
        let two = "Types: deb\nURIs: https://download.docker.com/linux/ubuntu\n https://repo.example.com/x/\nSuites: noble\nHomepage: https://download.docker.com/linux/ubuntu\n";
        let mut change = |u: &str| with(&["192.0.2.10"], |m| u.starts_with("https://").then(|| m.of(u)).flatten().map(|_| format!("mirror+file:{APT_DIR}/{}.list", apt_name(u))));
        let docker = format!("mirror+file:{APT_DIR}/{}.list", apt_name("https://download.docker.com/linux/ubuntu"));
        assert_eq!(apt_file(one, false, &mut change), one.replace("docker.asc] https://download.docker.com/linux/ubuntu", &format!("docker.asc] {docker}")));
        let new = apt_file(two, true, &mut change);
        assert!(new.contains(&format!("URIs: {docker}\n mirror+file:")) && new.contains("Homepage: https://download.docker.com/"), "{new}");
        let mut back = |w: &str| ["https://download.docker.com/linux/ubuntu", "https://repo.example.com/x/"].iter().find(|u| w == format!("mirror+file:{APT_DIR}/{}.list", apt_name(u))).map(|u| u.to_string());
        assert_eq!(apt_file(&new, true, &mut back), two);
        assert_eq!(apt_list("https://download.docker.com/linux/ubuntu", &["http://192.0.2.10/z9-mirror/download.docker.com/linux/ubuntu".into()]),
            "http://192.0.2.10/z9-mirror/download.docker.com/linux/ubuntu/\tpriority:1\nhttps://download.docker.com/linux/ubuntu/\tpriority:2\n");
    }

    #[test]
    fn pacman_gets_a_cache_server_and_other_distributions_do_not() {
        let own = "# Worldwide\nServer = https://geo.mirror.pkgbuild.com/$repo/os/$arch\n#Server = https://x.example.com/a\nServer=http://mirror.example.com/arch/$repo/os/$arch\n";
        let new = with(&["192.0.2.10", "192.0.2.11"], |m| pacman_file(own, m));
        assert_eq!(new, format!("{BEGIN}\nCacheServer = http://192.0.2.10/z9-mirror/geo.mirror.pkgbuild.com/$repo/os/$arch\nCacheServer = http://192.0.2.11/z9-mirror/geo.mirror.pkgbuild.com/$repo/os/$arch\n{END}\n{own}"));
        assert_eq!(with(&["192.0.2.10", "192.0.2.11"], |m| pacman_file(&new, m)), new);
        assert_eq!(with(&[], |m| pacman_file(&new, m)), own);
        for other in ["Server = https://manjaro.example.com/stable/$repo/$arch\n", "", "#Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch\n"] {
            assert_eq!(with(&["192.0.2.10"], |m| pacman_file(other, m)), other);
        }
        for (version, can) in [(" .--.  Pacman v7.0.0 - libalpm v15.0.0", true), ("Pacman v6.1.0 - x", true), ("Pacman v6.0.2 - x", false), ("", false)] {
            assert_eq!(pacman_can(version), can, "{version}");
        }
    }

    #[test]
    fn zypper_asks_the_script_only_for_opensuse() {
        let own = "[repo-oss]\nname=openSUSE\nbaseurl=http://download.opensuse.org/tumbleweed/repo/oss/\nservice=x\n[home]\nbaseurl=https://download.opensuse.org/repositories/home:/x/\n[docker]\nbaseurl=https://download.docker.com/linux/sles/$releasever\n[leap]\nbaseurl=http://cdn.opensuse.org/update/leap/16.0/oss?mediahandler=curl2";
        let new = zypp_file(own, true);
        assert!(new.contains("\nbaseurl=plugin:/z9-update-cache?url=http://download.opensuse.org/tumbleweed/repo/oss/\n") && new.ends_with("baseurl=plugin:/z9-update-cache?url=http://cdn.opensuse.org/update/leap/16.0/oss?mediahandler=curl2"), "{new}");
        assert_eq!(new.matches("plugin:").count(), 2, "{new}");
        assert_eq!(zypp_file(&new, true), new);
        assert_eq!(zypp_file(&new, false), own);
        assert_eq!(zypp_file("baseurl=plugin:/z9-update-cache?url=http%3A%2F%2Fcdn.opensuse.org%2Fupdate/x\n", false), "baseurl=http://cdn.opensuse.org/update/x\n");
        let index = "<repoindex ttl=\"0\"\n    disturl=\"http://cdn.opensuse.org\"\n    distsub=\"tumbleweed\">\n<repo url=\"%{disturl}/%{distsub}/repo/oss\"\n    gpgkey=\"%{disturl}/%{distsub}/x.key\"/>\n<repo url=\"https://codecs.opensuse.org/x\"/>";
        let new = zypp_index(index, true);
        assert!(new.contains("<repo url=\"plugin:/z9-update-cache?url=%{disturl}/%{distsub}/repo/oss\"\n    gpgkey=\"%{disturl}/") && new.matches("plugin:").count() == 1, "{new}");
        assert_eq!((zypp_index(&new, true), zypp_index(&new, false)), (new.clone(), index.to_string()));
        let script = zypp_script(&["192.0.2.10".to_string(), "192.0.2.11".to_string()]);
        assert!(script.contains("for c in 192.0.2.10 192.0.2.11; do") && script.contains("GET /z9-update-cache HTTP") && script.contains("new=\"http://$c/z9-mirror/cdn.opensuse.org/${rest#*/}\""), "{script}");
    }

    #[test]
    fn homebrew_settings_of_somebody_else_stay() {
        let new = with(&["192.0.2.10"], |m| brew_file("HOMEBREW_NO_ANALYTICS=1", m)).unwrap();
        assert!(new.starts_with("HOMEBREW_NO_ANALYTICS=1\n#") && new.contains("\nHOMEBREW_ARTIFACT_DOMAIN=http://192.0.2.10/z9-mirror/ghcr.io\nHOMEBREW_DOCKER_REGISTRY_TOKEN=QQ==\n"), "{new}");
        assert_eq!(with(&[], |m| brew_file(&new, m)).unwrap(), "HOMEBREW_NO_ANALYTICS=1\n");
        assert_eq!(with(&["192.0.2.10"], |m| brew_file("HOMEBREW_BOTTLE_DOMAIN=https://example.com\n", m)), None);
    }
}
