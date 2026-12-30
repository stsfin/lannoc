//! Update cache on a server: keeps the Windows updates its site downloads, so they come from the internet only once.
//!
//! Windows asks the computer named in the policy `DOCacheHost` over plain HTTP on port 80, with the path of the file
//! and `cacheHostOrigin=<the real host>` (seen on Server 2025; another port is not asked). Windows checks what it gets
//! against the hashes in the signed update, and goes to the internet by itself when the cache does not answer.
//! Packages of Debian and Ubuntu over http: apt_cache.rs. Everything over https: package_mirror.rs. Updates of Apple devices: apple_cache.rs.

use super::apt_cache::{is_package_host, never_changes, pass_on, USER_AGENT};
use super::config::UpdateCacheSpec;
use super::decoys::open_listeners;
use super::package_mirror as mirror;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::{Read, Write};
use std::net::{IpAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, OnceLock};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const PORT: u16 = 80;
/// Answered by a cache that runs; apt's script asks for it.
pub(super) const HELLO: &str = "/z9-update-cache";
/// Files are kept in pieces of this size: Windows asks for ranges, and several computers at once.
const PIECE: u64 = 2 * 1024 * 1024;
/// After this the first piece is fetched again, to see whether the file has changed.
const FRESH_SEC: u64 = 2 * 24 * 3600;
/// Always left free on the drive, whatever the setting says.
const KEEP_FREE: u64 = 5 * 1024 * 1024 * 1024;
const MAX_CLIENTS: usize = 48;
/// Only what Microsoft serves its updates from (the list of Lancache without its services that hold no files): this must
/// not become a proxy to anything else.
const ORIGINS: &[&str] = &[
    "windowsupdate.com", "dl.delivery.mp.microsoft.com", "officecdn.microsoft.com", "amupdatedl.microsoft.com",
    "amupdatedl2.microsoft.com", "amupdatedl3.microsoft.com", "amupdatedl4.microsoft.com", "amupdatedl5.microsoft.com",
];
/// Lists of trusted certificates that change under the same address: never from a cache.
const NEVER: &[&str] = &["authrootstl.cab", "pinrulesstl.cab", "disallowedcertstl.cab"];

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
struct FileInfo {
    total: u64,
    etag: String,
    checked: u64,
}

struct Fetched {
    total: u64,
    etag: String,
    body: Vec<u8>,
}

/// (host, path with its query, first byte, last byte) -> what the internet answers
type Fetch = Box<dyn Fn(&str, &str, u64, u64) -> Result<Fetched, String> + Send + Sync>;
type Free = Box<dyn Fn() -> u64 + Send + Sync>;

#[derive(Default)]
struct Index {
    files: HashMap<String, FileInfo>,
    pieces: HashMap<(String, u64), (u64, u64)>, // size, last use
    used: u64,
    uses: u64,
    busy: HashSet<(String, u64)>,
}

struct Cache {
    dir: PathBuf,
    max: AtomicU64,
    /// Servers that an administrator added for the mirror.
    more: Mutex<Vec<String>>,
    index: Mutex<Index>,
    ready: Condvar,
    fetch: Fetch,
    free: Free,
    from_cache: AtomicU64,
    from_internet: AtomicU64,
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn is_key(name: &str) -> bool {
    name.len() == 64 && name.bytes().all(|b| b.is_ascii_hexdigit())
}

impl Cache {
    /// Goes on with what an earlier run of the agent kept in `dir`.
    fn open(dir: &Path, max: u64, fetch: Fetch, free: Free) -> std::io::Result<Cache> {
        fs::create_dir_all(dir)?;
        let mut index = Index::default();
        let mut found: Vec<(SystemTime, String, u64, u64)> = Vec::new();
        for folder in fs::read_dir(dir)?.flatten() {
            let key = folder.file_name().to_string_lossy().into_owned();
            let info = fs::read(folder.path().join("info.json")).ok().and_then(|b| serde_json::from_slice::<FileInfo>(&b).ok());
            let (true, Some(info)) = (is_key(&key), info) else { continue };
            for piece in fs::read_dir(folder.path())?.flatten() {
                let name = piece.file_name().to_string_lossy().into_owned();
                if let (Some(n), Ok(meta)) = (name.strip_suffix(".piece").and_then(|n| n.parse::<u64>().ok()), piece.metadata()) {
                    found.push((meta.modified().unwrap_or(UNIX_EPOCH), key.clone(), n, meta.len()));
                }
            }
            index.files.insert(key, info);
        }
        found.sort();
        for (_, key, n, size) in found {
            index.uses += 1;
            index.used += size;
            index.pieces.insert((key, n), (size, index.uses));
        }
        Ok(Cache {
            dir: dir.to_path_buf(),
            max: AtomicU64::new(max),
            more: Mutex::new(Vec::new()),
            index: Mutex::new(index),
            ready: Condvar::new(),
            fetch,
            free,
            from_cache: AtomicU64::new(0),
            from_internet: AtomicU64::new(0),
        })
    }

    fn allow(&self, hosts: &[String]) {
        *self.more.lock().unwrap_or_else(|e| e.into_inner()) = hosts.to_vec();
    }

    fn lock(&self) -> MutexGuard<'_, Index> {
        self.index.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn piece_path(&self, key: &str, n: u64) -> PathBuf {
        self.dir.join(key).join(format!("{n}.piece"))
    }

    fn drop_piece(&self, ix: &mut Index, id: &(String, u64)) {
        if let Some((size, _)) = ix.pieces.remove(id) {
            ix.used -= size;
            let _ = fs::remove_file(self.piece_path(&id.0, id.1));
        }
        if !ix.pieces.keys().any(|(k, _)| *k == id.0) {
            ix.files.remove(&id.0);
            let _ = fs::remove_file(self.dir.join(&id.0).join("info.json"));
            let _ = fs::remove_dir(self.dir.join(&id.0));
        }
    }

    /// Removes what was not used for the longest time until `more` bytes fit. False when they never do.
    fn make_room(&self, ix: &mut Index, more: u64) -> bool {
        let limit = self.max.load(Ordering::Relaxed).min((ix.used + (self.free)()).saturating_sub(KEEP_FREE));
        if ix.used + more > limit {
            let mut oldest: Vec<(u64, (String, u64))> = ix.pieces.iter().map(|(id, (_, last))| (*last, id.clone())).collect();
            oldest.sort();
            for (_, id) in oldest {
                if ix.used + more <= limit {
                    break;
                }
                self.drop_piece(ix, &id);
            }
        }
        ix.used + more <= limit
    }

    fn store(&self, ix: &mut Index, id: &(String, u64), got: &Fetched) -> std::io::Result<()> {
        let info = FileInfo { total: got.total, etag: got.etag.clone(), checked: now() };
        if ix.files.get(&id.0).map_or(false, |old| (old.total, &old.etag) != (info.total, &info.etag)) {
            let old: Vec<(String, u64)> = ix.pieces.keys().filter(|(k, _)| *k == id.0).cloned().collect();
            for piece in &old {
                self.drop_piece(ix, piece); // the file has changed: none of the old pieces fits the new ones
            }
        }
        self.drop_piece(ix, id);
        let size = got.body.len() as u64;
        if !self.make_room(ix, size) {
            return Ok(());
        }
        let folder = self.dir.join(&id.0);
        fs::create_dir_all(&folder)?;
        fs::write(folder.join("info.json"), serde_json::to_vec(&info)?)?;
        let part = folder.join(format!("{}.part", id.1));
        fs::write(&part, &got.body)?;
        fs::rename(&part, self.piece_path(&id.0, id.1))?;
        ix.uses += 1;
        ix.used += size;
        ix.files.insert(id.0.clone(), info);
        ix.pieces.insert(id.clone(), (size, ix.uses));
        Ok(())
    }

    /// One piece of a file, from the disk or the internet. Who asks for a piece that is on its way waits for it.
    fn piece(&self, host: &str, path: &str, key: &str, n: u64) -> Result<(FileInfo, Vec<u8>), String> {
        let id = (key.to_string(), n);
        let mut ix = self.lock();
        loop {
            let info = ix.files.get(key).cloned().filter(|i| n > 0 || now().saturating_sub(i.checked) < FRESH_SEC);
            if let (Some(info), true) = (info, ix.pieces.contains_key(&id)) {
                match fs::read(self.piece_path(key, n)) {
                    Ok(body) => {
                        ix.uses += 1;
                        let last = ix.uses;
                        if let Some(p) = ix.pieces.get_mut(&id) {
                            p.1 = last;
                        }
                        self.from_cache.fetch_add(body.len() as u64, Ordering::Relaxed);
                        return Ok((info, body));
                    }
                    Err(_) => self.drop_piece(&mut ix, &id), // somebody removed the file
                }
            }
            if ix.busy.insert(id.clone()) {
                break;
            }
            ix = self.ready.wait(ix).unwrap_or_else(|e| e.into_inner());
        }
        drop(ix);
        let got = (self.fetch)(host, path, n * PIECE, (n + 1) * PIECE - 1);
        let mut ix = self.lock();
        ix.busy.remove(&id);
        self.ready.notify_all();
        let got = got?;
        self.from_internet.fetch_add(got.body.len() as u64, Ordering::Relaxed);
        if let Err(e) = self.store(&mut ix, &id, &got) {
            eprintln!("[lannoc-agent] update cache: a file could not be kept: {e}");
        }
        Ok((FileInfo { total: got.total, etag: got.etag, checked: now() }, got.body))
    }

    /// A request of apt, which names the server it wants.
    fn answer_apt(&self, out: &mut impl Write, req: &Request, host: &str) -> std::io::Result<()> {
        let file = req.target.split('?').next().unwrap_or("");
        if never_changes(file) {
            let key = hex::encode(Sha256::digest(format!("{host}{file}").as_bytes()));
            if let (false, Ok(range)) = (req.head_only, req.range()) {
                // An error here is told by the server itself, which is asked again below.
                if let Ok(begin) = self.piece(host, &req.target, &key, range.0 / PIECE) {
                    return self.answer_file(out, req, (host, &req.target, &key), range, begin);
                }
            }
        }
        match client() {
            Ok(c) => {
                let sent = pass_on(c, &format!("http://{host}{}", req.target), req, out)?;
                self.from_internet.fetch_add(sent, Ordering::Relaxed);
                Ok(())
            }
            Err(_) => refuse(out, "502 Bad Gateway"),
        }
    }

    /// A request for `/z9-mirror/<server>/<path>`. After an error the computer goes on with its next address, the internet.
    fn answer_mirror(&self, out: &mut impl Write, req: &Request) -> std::io::Result<()> {
        let known = |host: &str| mirror::is_allowed(host, &self.more.lock().unwrap_or_else(|e| e.into_inner()));
        let Some((host, path)) = mirror::asked(&req.target).filter(|(h, _)| known(h)) else { return refuse(out, "403 Forbidden") };
        let origin = format!("https://{host}");
        if mirror::never_changes(&host, &path) {
            let file = path.split('?').next().unwrap_or("");
            let key = hex::encode(Sha256::digest(format!("{host}{file}").as_bytes()));
            if let Ok(range) = req.range() {
                // An error here is told by the server itself, which is asked again below.
                if let Ok(begin) = self.piece(&origin, &path, &key, range.0 / PIECE) {
                    return self.answer_file(out, req, (&origin, &path, &key), range, begin);
                }
            }
            if let Some(url) = client().ok().and_then(|c| mirror::mirror_with(c, &host, &path)) {
                write!(out, "HTTP/1.1 302 Found\r\nLocation: {url}\r\nContent-Length: 0\r\n\r\n")?;
                return out.flush();
            }
        }
        match client() {
            Ok(c) => {
                let sent = pass_on(c, &format!("{origin}{path}"), req, out)?;
                self.from_internet.fetch_add(sent, Ordering::Relaxed);
                Ok(())
            }
            Err(_) => refuse(out, "502 Bad Gateway"),
        }
    }

    /// Answers one request. An error before the first byte becomes a 502, and Windows then asks the internet itself.
    fn answer(&self, out: &mut impl Write, req: &Request) -> std::io::Result<()> {
        if req.target == HELLO {
            return write!(out, "HTTP/1.1 200 OK\r\nContent-Length: 16\r\nConnection: close\r\n\r\nZ9 update cache\n");
        }
        if req.for_mirror() {
            return self.answer_mirror(out, req);
        }
        if let Some(host) = &req.host {
            return if is_package_host(host) { self.answer_apt(out, req, host) } else { refuse(out, "403 Forbidden") };
        }
        let Some(host) = req.origin().filter(|h| is_update_host(h)) else { return refuse(out, "404 Not Found") };
        let file = req.target.split('?').next().unwrap_or("");
        if NEVER.iter().any(|n| file.to_ascii_lowercase().ends_with(n)) {
            return refuse(out, "404 Not Found");
        }
        let key = hex::encode(Sha256::digest(format!("{host}{file}").as_bytes()));
        let Ok(range) = req.range() else { return refuse(out, "416 Range Not Satisfiable") };
        match self.piece(&host, &req.target, &key, range.0 / PIECE) {
            Ok(begin) => self.answer_file(out, req, (&host, &req.target, &key), range, begin),
            Err(e) => {
                eprintln!("[lannoc-agent] update cache: {host}{file}: {e}");
                refuse(out, "502 Bad Gateway")
            }
        }
    }

    /// Sends the bytes `first` to `last`; `begin` is the piece with the first one.
    fn answer_file(&self, out: &mut impl Write, req: &Request, (host, path, key): (&str, &str, &str), (first, last): (u64, Option<u64>), begin: (FileInfo, Vec<u8>)) -> std::io::Result<()> {
        let (info, mut body) = begin;
        if first >= info.total {
            return refuse(out, "416 Range Not Satisfiable");
        }
        let end = last.unwrap_or(u64::MAX).min(info.total - 1);
        let status = if req.range.is_some() { format!("206 Partial Content\r\nContent-Range: bytes {first}-{end}/{}", info.total) } else { "200 OK".into() };
        // Package managers send their next requests over the same connection, and their servers are told apart by the date of a file.
        let (tag, close) = if req.host.is_some() || req.for_mirror() { ("Last-Modified", "") } else { ("ETag", "Connection: close\r\n") };
        let etag = if info.etag.is_empty() { String::new() } else { format!("{tag}: {}\r\n", info.etag) };
        write!(
            out,
            "HTTP/1.1 {status}\r\nContent-Length: {}\r\n{etag}Accept-Ranges: bytes\r\nContent-Type: application/octet-stream\r\n{close}\r\n",
            end - first + 1
        )?;
        if req.head_only {
            return Ok(());
        }
        let broken = |why: String| std::io::Error::new(std::io::ErrorKind::Other, why);
        let mut n = first / PIECE;
        let mut at = first;
        loop {
            let from = (at - n * PIECE) as usize;
            let to = ((end - n * PIECE + 1).min(PIECE)) as usize;
            out.write_all(body.get(from..to).ok_or_else(|| broken("a piece is too short".into()))?)?;
            n += 1;
            at = n * PIECE;
            if at > end {
                return out.flush();
            }
            // The answer has begun: all that is left when something goes wrong is to close the connection.
            let (next, bytes) = self.piece(host, path, key, n).map_err(broken)?;
            if (next.total, &next.etag) != (info.total, &info.etag) {
                return Err(broken("the file changed meanwhile".into()));
            }
            body = bytes;
        }
    }
}

fn refuse(out: &mut dyn Write, status: &str) -> std::io::Result<()> {
    write!(out, "HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
}

#[derive(Default)]
pub(super) struct Request {
    pub(super) head_only: bool,
    target: String,
    range: Option<String>,
    /// The server that a proxy is asked for; None: a path of this server.
    host: Option<String>,
    /// Their names in small letters.
    pub(super) headers: Vec<(String, String)>,
}

impl Request {
    /// `rest` holds what has already arrived of the requests behind it: apt sends several at once.
    pub(super) fn read(from: &mut impl Read, rest: &mut Vec<u8>) -> Option<Request> {
        let mut raw = std::mem::take(rest);
        let mut buf = [0u8; 2048];
        let end = loop {
            if let Some(at) = raw.windows(4).position(|w| w == b"\r\n\r\n") {
                break at + 4;
            }
            let n = from.read(&mut buf).ok()?;
            if n == 0 || raw.len() > 16 * 1024 {
                return None;
            }
            raw.extend_from_slice(&buf[..n]);
        };
        *rest = raw.split_off(end);
        let text = String::from_utf8_lossy(&raw);
        let mut lines = text.split("\r\n");
        let mut start = lines.next()?.split(' ');
        let head_only = match start.next()? {
            "GET" => false,
            "HEAD" => true,
            _ => return None,
        };
        let asked = start.next().filter(|t| t.bytes().all(|b| b.is_ascii_graphic()))?;
        let (host, target) = match asked.strip_prefix("http://") {
            Some(url) => {
                let at = url.find('/')?;
                (Some(url[..at].trim_end_matches(":80").to_ascii_lowercase()), &url[at..])
            }
            None => (None, asked),
        };
        let target = Some(target).filter(|t| t.starts_with('/'))?.to_string();
        let headers: Vec<(String, String)> = lines
            .take_while(|l| !l.is_empty())
            .filter_map(|l| l.split_once(':'))
            .map(|(name, v)| (name.to_ascii_lowercase(), v.trim().to_string()))
            .collect();
        let range = headers.iter().find(|(name, _)| name == "range").map(|(_, v)| v.clone());
        Some(Request { head_only, target, range, host, headers })
    }

    fn for_mirror(&self) -> bool {
        self.host.is_none() && self.target.starts_with(mirror::PATH)
    }

    fn origin(&self) -> Option<String> {
        let query = self.target.split_once('?')?.1;
        query.split('&').filter_map(|p| p.split_once('=')).find(|(k, _)| k.eq_ignore_ascii_case("cacheHostOrigin")).map(|(_, v)| v.to_ascii_lowercase())
    }

    /// (first byte, last byte when named). Windows asks for one range with a beginning.
    fn range(&self) -> Result<(u64, Option<u64>), ()> {
        let Some(r) = self.range.as_deref() else { return Ok((0, None)) };
        let (a, b) = r.strip_prefix("bytes=").and_then(|r| r.split_once('-')).ok_or(())?;
        let first: u64 = a.trim().parse().map_err(|_| ())?;
        let last = if b.trim().is_empty() { None } else { Some(b.trim().parse::<u64>().map_err(|_| ())?) };
        if last.map_or(false, |l| l < first) {
            return Err(());
        }
        Ok((first, last))
    }
}

fn is_update_host(host: &str) -> bool {
    host.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
        && ORIGINS.iter().any(|o| host == *o || host.strip_suffix(o).map_or(false, |rest| rest.ends_with('.')))
}

/// Only computers of the own network are answered.
fn is_local(ip: IpAddr) -> bool {
    match ip.to_canonical() {
        IpAddr::V4(a) => a.is_private() || a.is_loopback() || a.is_link_local(),
        IpAddr::V6(a) => a.is_loopback() || a.segments()[0] & 0xfe00 == 0xfc00 || a.segments()[0] & 0xffc0 == 0xfe80,
    }
}

fn client() -> Result<&'static reqwest::blocking::Client, String> {
    static CLIENT: OnceLock<Result<reqwest::blocking::Client, String>> = OnceLock::new();
    CLIENT
        .get_or_init(|| {
            reqwest::blocking::Client::builder()
                .connect_timeout(Duration::from_secs(10))
                .timeout(Duration::from_secs(120))
                .redirect(reqwest::redirect::Policy::none()) // it could lead away from the servers that are allowed
                .user_agent("Microsoft-Delivery-Optimization/10.1")
                .build()
                .map_err(|e| e.to_string())
        })
        .as_ref()
        .map_err(Clone::clone)
}

fn from_origin(host: &str, path: &str, first: u64, last: u64) -> Result<Fetched, String> {
    let mirrored = host.strip_prefix("https://");
    let package = mirrored.is_some() || is_package_host(host);
    let range = format!("bytes={first}-{last}");
    let url = if mirrored.is_some() { format!("{host}{path}") } else { format!("http://{host}{path}") };
    let mut ask = client()?.get(url).header("Range", &range);
    if package {
        ask = ask.header("User-Agent", USER_AGENT);
    }
    if let Some(known) = mirrored.and_then(mirror::sign_in) {
        ask = ask.header("Authorization", known);
    }
    let send = |ask: reqwest::blocking::RequestBuilder| ask.send().map_err(|e| e.without_url().to_string());
    let mut resp = send(ask)?;
    if let (Some(name), true) = (mirrored, resp.status().is_redirection()) {
        let to = resp.headers().get("location").and_then(|v| v.to_str().ok()).unwrap_or("").to_string();
        if !mirror::may_lead_to(name, &to) {
            return Err("the answer leads to another server".into());
        }
        resp = send(client()?.get(to).header("Range", &range).header("User-Agent", USER_AGENT))?;
    }
    let head = |name: &str| resp.headers().get(name).and_then(|v| v.to_str().ok()).unwrap_or("").to_string();
    let (status, etag, range, length) = (resp.status().as_u16(), head(if package { "last-modified" } else { "etag" }), head("content-range"), resp.content_length());
    let etag = if mirrored.is_some_and(mirror::named_by_content) { String::new() } else { etag };
    let total = match status {
        206 => range.rsplit('/').next().and_then(|t| t.parse().ok()).ok_or("no size in the answer")?,
        200 if first == 0 && length.map_or(false, |l| l <= PIECE) => length.unwrap_or(0),
        _ => return Err(format!("HTTP {status}")),
    };
    let want = total.min(last + 1).saturating_sub(first);
    let mut body = Vec::with_capacity(want as usize);
    resp.take(PIECE + 1).read_to_end(&mut body).map_err(|e| e.to_string())?;
    if body.len() as u64 != want {
        return Err(format!("{} of {want} bytes arrived", body.len()));
    }
    Ok(Fetched { total, etag, body })
}

fn free_on_drive_of(dir: &Path) -> u64 {
    let disks = sysinfo::Disks::new_with_refreshed_list();
    disks
        .iter()
        .filter(|d| dir.starts_with(d.mount_point()))
        .max_by_key(|d| d.mount_point().as_os_str().len())
        .map_or(0, |d| d.available_space())
}

/// Asked for every piece, so the drives are looked at only once in ten seconds.
fn free_space_of(dir: PathBuf) -> Free {
    let seen: Mutex<Option<(Instant, u64)>> = Mutex::new(None);
    Box::new(move || {
        let mut seen = seen.lock().unwrap_or_else(|e| e.into_inner());
        match *seen {
            Some((at, free)) if at.elapsed() < Duration::from_secs(10) => free,
            _ => {
                let free = free_on_drive_of(&dir);
                *seen = Some((Instant::now(), free));
                free
            }
        }
    })
}

fn cache_dir() -> PathBuf {
    PathBuf::from(if cfg!(windows) {
        r"C:\ProgramData\LAN-NOC-Agent\update-cache"
    } else if cfg!(target_os = "macos") {
        "/Library/Caches/z9-update-cache"
    } else {
        "/var/cache/z9-update-cache"
    })
}

fn serve(cache: Arc<Cache>, listeners: Vec<std::net::TcpListener>, stop: Arc<AtomicBool>) {
    let clients = Arc::new(AtomicUsize::new(0));
    while !stop.load(Ordering::SeqCst) {
        let mut nobody = true;
        for (stream, addr) in listeners.iter().filter_map(|l| l.accept().ok()) {
            nobody = false;
            if !is_local(addr.ip()) || clients.load(Ordering::SeqCst) >= MAX_CLIENTS {
                continue; // closed: Windows goes to the internet
            }
            clients.fetch_add(1, Ordering::SeqCst);
            let (cache, clients) = (cache.clone(), clients.clone());
            std::thread::spawn(move || {
                let _ = talk(&cache, stream);
                clients.fetch_sub(1, Ordering::SeqCst);
            });
        }
        if nobody {
            std::thread::sleep(Duration::from_millis(20));
        }
    }
}

fn talk(cache: &Cache, mut stream: TcpStream) -> std::io::Result<()> {
    stream.set_nonblocking(false)?; // on Windows it takes this from the listener
    stream.set_read_timeout(Some(Duration::from_secs(20)))?;
    stream.set_write_timeout(Some(Duration::from_secs(60)))?;
    let mut rest = Vec::new();
    let mut before = false;
    loop {
        match Request::read(&mut stream, &mut rest) {
            Some(req) => {
                cache.answer(&mut stream, &req)?;
                before = req.for_mirror() || req.host.as_deref().is_some_and(is_package_host);
                if !before {
                    return Ok(());
                }
            }
            None if before => return Ok(()), // the package manager has all it wanted
            None => return refuse(&mut stream, "400 Bad Request"),
        }
    }
}

struct Running {
    cache: Arc<Cache>,
    stop: Arc<AtomicBool>,
}

static RUNNING: Mutex<Option<Running>> = Mutex::new(None);
static PROBLEM: Mutex<String> = Mutex::new(String::new());

fn start(spec: &UpdateCacheSpec) -> Result<Running, String> {
    let dir = cache_dir();
    let listeners = open_listeners(PORT, false).map_err(|e| format!("port {PORT}: {e}"))?;
    let fetch: Fetch = Box::new(from_origin);
    let cache = Arc::new(Cache::open(&dir, own_share(spec), fetch, free_space_of(dir.clone())).map_err(|e| format!("{}: {e}", dir.display()))?);
    cache.allow(&spec.hosts);
    let stop = Arc::new(AtomicBool::new(false));
    let (c, s) = (cache.clone(), stop.clone());
    std::thread::spawn(move || serve(c, listeners, s));
    #[cfg(windows)]
    firewall(true);
    Ok(Running { cache, stop })
}

/// On a Mac, half of the space is for the cache of macOS itself.
fn own_share(spec: &UpdateCacheSpec) -> u64 {
    spec.max_bytes() / if cfg!(target_os = "macos") { 2 } else { 1 }
}

/// Runs at every check-in. None: the cache is switched off, and what it kept is removed.
pub fn reconcile(want: Option<&UpdateCacheSpec>) {
    #[cfg(target_os = "macos")]
    super::apple_cache::reconcile(want.map(own_share));
    let (Ok(mut running), Ok(mut problem)) = (RUNNING.lock(), PROBLEM.lock()) else { return };
    match (want, running.as_ref()) {
        (Some(spec), Some(r)) => {
            r.cache.allow(&spec.hosts);
            if r.cache.max.swap(own_share(spec), Ordering::Relaxed) > own_share(spec) {
                r.cache.make_room(&mut r.cache.lock(), 0);
            }
        }
        (Some(spec), None) => match start(spec) {
            Ok(r) => {
                *running = Some(r);
                problem.clear();
            }
            Err(e) => *problem = e, // tried again at the next check-in
        },
        (None, _) => {
            problem.clear();
            if let Some(r) = running.take() {
                r.stop.store(true, Ordering::SeqCst);
            }
            if cache_dir().is_dir() {
                #[cfg(windows)]
                firewall(false);
                let _ = fs::remove_dir_all(cache_dir());
            }
        }
    }
}

/// For the report to the server; None while there is no cache.
pub fn status() -> Option<serde_json::Value> {
    #[cfg_attr(not(target_os = "macos"), allow(unused_mut))]
    let mut all = own_status()?;
    #[cfg(target_os = "macos")]
    if let Some(apple) = super::apple_cache::status() {
        all["apple"] = apple;
    }
    Some(all)
}

fn own_status() -> Option<serde_json::Value> {
    let problem = PROBLEM.lock().ok()?.clone();
    if !problem.is_empty() {
        return Some(serde_json::json!({ "running": false, "error": problem }));
    }
    let running = RUNNING.lock().ok()?;
    let cache = &running.as_ref()?.cache;
    let used = cache.lock().used;
    Some(serde_json::json!({
        "running": true,
        "used_bytes": used,
        "from_cache_bytes": cache.from_cache.load(Ordering::Relaxed),
        "from_internet_bytes": cache.from_internet.load(Ordering::Relaxed),
    }))
}

#[cfg(windows)]
fn firewall(open: bool) {
    const RULE: &str = "name=Z9 update cache";
    let run = |args: &[&str]| std::process::Command::new("netsh").args(["advfirewall", "firewall"]).args(args).output();
    let _ = run(&["delete", "rule", RULE]);
    if open {
        let ok = run(&["add", "rule", RULE, "dir=in", "action=allow", "protocol=TCP", "localport=80",
            "remoteip=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,169.254.0.0/16"]);
        if !ok.map_or(false, |o| o.status.success()) {
            eprintln!("[lannoc-agent] update cache: the Windows firewall could not be opened for port {PORT}");
        }
    }
}

/// Points this computer to the caches of its site, or back to the internet when `hosts` is empty. A cache that the
/// company set by its own policy stays.
#[cfg(windows)]
pub fn use_cache(hosts: &str) {
    const POLICY: &str = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization";
    const OWN: &str = r"HKLM\SOFTWARE\LAN-NOC\Agent";
    static LAST: Mutex<Option<String>> = Mutex::new(None);
    if !hosts.bytes().all(|b| b.is_ascii_digit() || b == b'.' || b == b',') {
        return;
    }
    let Ok(mut last) = LAST.lock() else { return };
    if last.as_deref() == Some(hosts) {
        return;
    }
    let reg = |args: &[&str]| std::process::Command::new("reg").args(args).output().ok().filter(|o| o.status.success());
    let read = |key: &str, name: &str| reg(&["query", key, "/v", name]).and_then(|o| reg_value(&String::from_utf8_lossy(&o.stdout), name));
    let (set, ours) = (read(POLICY, "DOCacheHost"), read(OWN, "UpdateCacheHost"));
    if set.is_some() && set != ours {
        return;
    }
    let done = if hosts.is_empty() {
        (set.is_none() || reg(&["delete", POLICY, "/v", "DOCacheHost", "/f"]).is_some())
            && (ours.is_none() || reg(&["delete", OWN, "/v", "UpdateCacheHost", "/f"]).is_some())
    } else {
        // Ours is noted first: if the second one fails, nothing foreign is taken for ours.
        (set.is_none() || reg(&["delete", POLICY, "/v", "DOCacheHost", "/f"]).is_some())
            && reg(&["add", OWN, "/v", "UpdateCacheHost", "/t", "REG_SZ", "/d", hosts, "/f"]).is_some()
            && reg(&["add", POLICY, "/v", "DOCacheHost", "/t", "REG_SZ", "/d", hosts, "/f"]).is_some()
    };
    if done {
        *last = Some(hosts.to_string());
    } else {
        eprintln!("[lannoc-agent] update cache: the setting of Windows could not be changed");
    }
}

/// The value in what `reg query` prints.
#[cfg(any(windows, test))]
fn reg_value(printed: &str, name: &str) -> Option<String> {
    printed.lines().find_map(|l| {
        let rest = l.trim().strip_prefix(name)?.trim_start().strip_prefix("REG_SZ")?;
        Some(rest.trim().to_string())
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const GB: u64 = 1024 * 1024 * 1024;

    fn folder(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("z9-update-cache-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }

    fn byte(i: u64) -> u8 {
        (i % 251) as u8
    }

    /// A made-up internet: every file has `total` bytes. Counts what is asked.
    fn internet(total: u64, asked: Arc<AtomicUsize>) -> Fetch {
        Box::new(move |_, path, first, last| {
            asked.fetch_add(1, Ordering::SeqCst);
            std::thread::sleep(Duration::from_millis(30));
            if path.contains("missing") {
                return Err("HTTP 404".into());
            }
            Ok(Fetched { total, etag: "\"one\"".into(), body: (first..total.min(last + 1)).map(byte).collect() })
        })
    }

    fn cache(name: &str, max: u64, free: u64, total: u64) -> (Arc<Cache>, Arc<AtomicUsize>) {
        let asked = Arc::new(AtomicUsize::new(0));
        (Arc::new(Cache::open(&folder(name), max, internet(total, asked.clone()), Box::new(move || free)).unwrap()), asked)
    }

    fn get(c: &Cache, path: &str, range: Option<&str>) -> (String, Vec<u8>) {
        let mut raw = format!("GET {path}?P1=1&cacheHostOrigin=au.download.windowsupdate.com HTTP/1.1\r\nHost: 192.0.2.10\r\n");
        if let Some(r) = range {
            raw.push_str(&format!("Range: bytes={r}\r\n"));
        }
        raw.push_str("\r\n");
        let req = Request::read(&mut raw.as_bytes(), &mut Vec::new()).unwrap();
        let mut out = Vec::new();
        let _ = c.answer(&mut out, &req);
        let at = out.windows(4).position(|w| w == b"\r\n\r\n").unwrap();
        (String::from_utf8_lossy(&out[..at]).into_owned(), out[at + 4..].to_vec())
    }

    #[test]
    fn the_second_computer_gets_it_from_the_cache() {
        let total = 2 * PIECE + 100;
        let (c, asked) = cache("second", GB, 100 * GB, total);
        let (head, body) = get(&c, "/a.cab", None);
        assert!(head.starts_with("HTTP/1.1 200 OK") && head.contains(&format!("Content-Length: {total}")));
        assert!(body.len() as u64 == total && body.iter().enumerate().all(|(i, b)| *b == byte(i as u64)));
        assert_eq!(asked.load(Ordering::SeqCst), 3);
        // A range over the border of two pieces, as Windows asks for it.
        let (a, b) = (PIECE - 5, PIECE + 4);
        let (head, body) = get(&c, "/a.cab", Some(&format!("{a}-{b}")));
        assert!(head.starts_with("HTTP/1.1 206") && head.contains(&format!("Content-Range: bytes {a}-{b}/{total}")), "{head}");
        assert_eq!(body, (a..=b).map(byte).collect::<Vec<u8>>());
        let (head, body) = get(&c, "/a.cab", Some(&format!("{}-", total - 3)));
        assert!(head.contains(&format!("bytes {}-{}/{total}", total - 3, total - 1)) && body.len() == 3);
        assert_eq!(asked.load(Ordering::SeqCst), 3);
        assert!(get(&c, "/a.cab", Some(&format!("{total}-"))).0.starts_with("HTTP/1.1 416"));
        let _ = fs::remove_dir_all(&c.dir);
    }

    #[test]
    fn many_at_once_cost_one_download() {
        let (c, asked) = cache("many", GB, 100 * GB, 1000);
        let all: Vec<_> = (0..12).map(|_| { let c = c.clone(); std::thread::spawn(move || get(&c, "/b.cab", Some("0-999")).1.len()) }).collect();
        assert!(all.into_iter().all(|t| t.join().unwrap() == 1000));
        assert_eq!(asked.load(Ordering::SeqCst), 1);
        let _ = fs::remove_dir_all(&c.dir);
    }

    #[test]
    fn it_never_uses_more_space_than_allowed() {
        let (c, asked) = cache("space", 2500, 100 * GB, 1000);
        for path in ["/1", "/2"] {
            get(&c, path, None);
        }
        get(&c, "/1", None); // used again: the other one goes first
        get(&c, "/3", None);
        assert_eq!((c.lock().used, asked.load(Ordering::SeqCst)), (2000, 3));
        get(&c, "/1", None);
        assert_eq!(asked.load(Ordering::SeqCst), 3);
        get(&c, "/2", None);
        assert_eq!(asked.load(Ordering::SeqCst), 4);
        let on_disk: u64 = fs::read_dir(&c.dir).unwrap().flatten().flat_map(|d| fs::read_dir(d.path()).unwrap().flatten())
            .filter(|f| f.path().extension().map_or(false, |e| e == "piece")).map(|f| f.metadata().unwrap().len()).sum();
        assert_eq!(on_disk, 2000);
        let _ = fs::remove_dir_all(&c.dir);
        // A drive that is nearly full: everybody still gets the file, and nothing is kept.
        let (c, _) = cache("full", GB, KEEP_FREE - 1, 1000);
        assert_eq!((get(&c, "/1", None).1.len(), c.lock().used), (1000, 0));
        let _ = fs::remove_dir_all(&c.dir);
    }

    #[test]
    fn it_goes_on_after_a_restart_and_notices_a_changed_file() {
        let (c, _) = cache("again", GB, 100 * GB, 1000);
        get(&c, "/a", None);
        let dir = c.dir.clone();
        drop(c);
        let asked = Arc::new(AtomicUsize::new(0));
        let n = asked.clone();
        let changed: Fetch = Box::new(move |_, _, _, _| {
            n.fetch_add(1, Ordering::SeqCst);
            Ok(Fetched { total: 4, etag: "\"two\"".into(), body: b"new!".to_vec() })
        });
        let c = Cache::open(&dir, GB, changed, Box::new(|| 100 * GB)).unwrap();
        assert_eq!(c.lock().used, 1000); // on its own: the lock is held to the end of the statement, and get() needs it too
        assert_eq!((get(&c, "/a", None).1.len(), asked.load(Ordering::SeqCst)), (1000, 0));
        c.lock().files.values_mut().for_each(|i| i.checked = 0); // long ago
        assert_eq!(get(&c, "/a", None).1, b"new!");
        assert_eq!(c.lock().used, 4);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn only_microsoft_and_only_the_own_network() {
        for good in ["au.download.windowsupdate.com", "windowsupdate.com", "7.tlu.dl.delivery.mp.microsoft.com"] {
            assert!(is_update_host(good), "{good}");
        }
        for bad in ["", "192.0.2.1", "evilwindowsupdate.com", "windowsupdate.com.example", "x@windowsupdate.com", "windowsupdate.com:81", "a/windowsupdate.com"] {
            assert!(!is_update_host(bad), "{bad}");
        }
        for (ip, local) in [("192.168.1.5", true), ("10.0.0.1", true), ("::ffff:10.0.0.1", true), ("fe80::1", true), ("203.0.113.5", false), ("2001:db8::1", false)] {
            assert_eq!(is_local(ip.parse().unwrap()), local, "{ip}");
        }
        let (c, asked) = cache("hosts", GB, 100 * GB, 10);
        for target in ["/x?cacheHostOrigin=example.com", "/x"] {
            let mut out = Vec::new();
            c.answer(&mut out, &Request { target: target.into(), ..Default::default() }).unwrap();
            assert!(out.starts_with(b"HTTP/1.1 404"));
        }
        assert!(get(&c, "/msdownload/authrootstl.cab", None).0.starts_with("HTTP/1.1 404"));
        assert_eq!(asked.load(Ordering::SeqCst), 0);
        assert!(get(&c, "/missing", None).0.starts_with("HTTP/1.1 502"));
        assert!(Request::read(&mut &b"POST / HTTP/1.1\r\n\r\n"[..], &mut Vec::new()).is_none());
        let _ = fs::remove_dir_all(&c.dir);
    }

    #[test]
    fn over_a_real_connection() {
        let (c, _) = cache("wire", GB, 100 * GB, 1000);
        let l = std::net::TcpListener::bind(("127.0.0.1", 0)).unwrap();
        l.set_nonblocking(true).unwrap();
        let (at, stop, dir) = (l.local_addr().unwrap(), Arc::new(AtomicBool::new(false)), c.dir.clone());
        let s = stop.clone();
        let t = std::thread::spawn(move || serve(c, vec![l], s));
        let mut stream = TcpStream::connect(at).unwrap();
        stream.write_all(b"GET /f?cacheHostOrigin=dl.delivery.mp.microsoft.com HTTP/1.1\r\nRange: bytes=10-19\r\n\r\n").unwrap();
        let mut got = Vec::new();
        stream.read_to_end(&mut got).unwrap();
        stop.store(true, Ordering::SeqCst);
        t.join().unwrap();
        assert!(got.starts_with(b"HTTP/1.1 206") && got.ends_with(&(10..20).map(byte).collect::<Vec<u8>>()));
        let _ = fs::remove_dir_all(&dir);
    }

    /// Sends `text` to a cache on this computer and returns all it answers until it closes the connection.
    fn talk_to(c: &Arc<Cache>, text: &str) -> String {
        let l = std::net::TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let mut stream = TcpStream::connect(l.local_addr().unwrap()).unwrap();
        let (c, theirs) = (c.clone(), l.accept().unwrap().0);
        let t = std::thread::spawn(move || talk(&c, theirs));
        stream.write_all(text.as_bytes()).unwrap();
        stream.shutdown(std::net::Shutdown::Write).unwrap();
        let mut got = Vec::new();
        stream.read_to_end(&mut got).unwrap();
        let _ = t.join().unwrap();
        String::from_utf8_lossy(&got).into_owned()
    }

    #[test]
    fn apt_gets_several_packages_over_one_connection() {
        let (c, asked) = cache("apt", GB, 100 * GB, 50);
        let one = |n: u32| format!("GET http://archive.ubuntu.com/ubuntu/pool/main/a/a{n}_1_amd64.deb HTTP/1.1\r\nHost: archive.ubuntu.com\r\n\r\n");
        let got = talk_to(&c, &(one(1) + &one(2) + &one(1)));
        assert_eq!(got.matches("HTTP/1.1 200 OK").count(), 3, "{got}");
        assert!(got.contains("Last-Modified: \"one\"") && !got.contains("Connection: close"));
        assert_eq!(asked.load(Ordering::SeqCst), 2);
        assert!(talk_to(&c, "GET http://192.168.1.1/pool/x HTTP/1.1\r\n\r\n").starts_with("HTTP/1.1 403"));
        assert!(talk_to(&c, "GET http://archive.ubuntu.com HTTP/1.1\r\n\r\n").starts_with("HTTP/1.1 400"));
        assert!(talk_to(&c, "GET /z9-update-cache HTTP/1.0\r\n\r\n").ends_with("\r\n\r\nZ9 update cache\n"));
        let _ = fs::remove_dir_all(&c.dir);
    }

    /// Needs the internet and apt, so only GitHub's Linux check runs it (`cargo test real_apt -- --ignored`).
    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_apt_takes_its_packages_from_the_cache() {
        let dir = folder("real-apt");
        let c = Arc::new(Cache::open(&dir.join("cache"), GB, Box::new(from_origin), Box::new(|| 100 * GB)).unwrap());
        let l = std::net::TcpListener::bind(("127.0.0.1", 0)).unwrap();
        l.set_nonblocking(true).unwrap();
        let (at, stop) = (l.local_addr().unwrap(), Arc::new(AtomicBool::new(false)));
        let (served, s) = (c.clone(), stop.clone());
        let t = std::thread::spawn(move || serve(served, vec![l], s));
        let run = |n: u32| {
            let own = dir.join(format!("pc{n}"));
            for sub in ["lists/partial", "cache/archives/partial", "got"] {
                fs::create_dir_all(own.join(sub)).unwrap();
            }
            fs::write(own.join("list"), "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] http://archive.ubuntu.com/ubuntu noble main\n").unwrap();
            fs::write(own.join("status"), "").unwrap(); // as if nothing was installed: the versions of this computer don't matter
            for what in [vec!["update"], vec!["download", "hello", "bash", "coreutils", "perl-base", "libc6"]] {
                let out = std::process::Command::new("apt-get")
                    .current_dir(own.join("got"))
                    .args(["-o", &format!("Dir::Etc::sourcelist={}", own.join("list").display()), "-o", "Dir::Etc::sourceparts=/nonexistent"])
                    .args(["-o", &format!("Dir::State::lists={}", own.join("lists").display()), "-o", &format!("Dir::Cache={}", own.join("cache").display())])
                    .args(["-o", "Debug::NoLocking=1", "-o", &format!("Acquire::http::Proxy=http://{at}"), "-o", &format!("Dir::State::status={}", own.join("status").display()), "-o", "Acquire::Retries=0", "-o", "APT::Update::Error-Mode=any"])
                    .args(what)
                    .output()
                    .unwrap();
                assert!(out.status.success(), "{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
            }
            fs::read_dir(own.join("got")).unwrap().count()
        };
        assert_eq!(run(1), 5);
        let first = c.from_internet.load(Ordering::SeqCst);
        let mut before = first;
        // When the internet fails for a moment, a package goes past the cache and is kept for the computer after that one.
        let enough = (2..=3).any(|n| {
            assert_eq!(run(n), 5);
            let more = c.from_internet.load(Ordering::SeqCst) - before;
            before += more;
            eprintln!("from the internet: {first} bytes for the first computer, {more} for computer {n}; {} from the cache", c.from_cache.load(Ordering::SeqCst));
            more < first / 10
        });
        assert!(enough);
        stop.store(true, Ordering::SeqCst);
        t.join().unwrap();
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn the_mirror_keeps_packages_and_asks_for_lists() {
        let (c, asked) = cache("mirror", GB, 100 * GB, 50);
        let one = |path: &str| format!("GET /z9-mirror/{path} HTTP/1.1\r\nHost: 192.0.2.10\r\n\r\n");
        let rpm = one("dl.rockylinux.org/pub/a-1.rpm");
        let got = talk_to(&c, &(rpm.clone() + &one("dl.rockylinux.org/pub/b-1.rpm") + &rpm));
        assert_eq!(got.matches("HTTP/1.1 200 OK").count(), 3, "{got}");
        assert_eq!(asked.load(Ordering::SeqCst), 2);
        for bad in ["repo.example.com/a.rpm", "192.168.1.1/a.rpm", "ghcr.io/v2/other/x/blobs/sha256:00"] {
            assert!(talk_to(&c, &one(bad)).starts_with("HTTP/1.1 403"), "{bad}");
        }
        c.allow(&["repo.example.com".to_string()]);
        assert!(talk_to(&c, &one("repo.example.com/a.rpm")).starts_with("HTTP/1.1 200"));
        let _ = fs::remove_dir_all(&c.dir);
    }

    /// The mirror with the real internet behind it, for real package managers on this computer. These tests need the
    /// internet and Docker, so only GitHub's Linux check runs them (`cargo test real_ -- --ignored`).
    #[cfg(target_os = "linux")]
    struct Real {
        c: Arc<Cache>,
        dir: PathBuf,
        at: Vec<String>,
        stop: Arc<AtomicBool>,
        thread: Option<std::thread::JoinHandle<()>>,
    }

    #[cfg(target_os = "linux")]
    impl Real {
        fn new(name: &str) -> Real {
            let dir = folder(name);
            let c = Arc::new(Cache::open(&dir.join("cache"), 4 * GB, Box::new(from_origin), Box::new(|| 100 * GB)).unwrap());
            let l = std::net::TcpListener::bind(("127.0.0.1", 0)).unwrap();
            l.set_nonblocking(true).unwrap();
            let (at, stop) = (vec![l.local_addr().unwrap().to_string()], Arc::new(AtomicBool::new(false)));
            let (served, s) = (c.clone(), stop.clone());
            Real { c, dir, at, stop, thread: Some(std::thread::spawn(move || serve(served, vec![l], s))) }
        }

        /// Runs `go` for two computers with the mirror and one after it is switched off.
        fn try_all(mut self, name: &str, go: impl Fn(&Real, u32)) {
            go(&self, 1);
            let first = self.c.from_internet.load(Ordering::SeqCst);
            go(&self, 2);
            let second = self.c.from_internet.load(Ordering::SeqCst) - first;
            let kept = self.c.from_cache.load(Ordering::SeqCst);
            eprintln!("{name}: from the internet {first} bytes for the first computer, {second} for the second; {kept} from the cache");
            assert!(first > 0 && kept > 0 && second < first / 2, "{name}: {first} {second} {kept}");
            self.stop.store(true, Ordering::SeqCst);
            self.thread.take().unwrap().join().unwrap();
            let begin = Instant::now();
            go(&self, 3);
            eprintln!("{name}: without the mirror it took {} s", begin.elapsed().as_secs());
            let _ = std::process::Command::new("sudo").args(["rm", "-rf"]).arg(&self.dir).status();
        }
    }

    #[cfg(target_os = "linux")]
    fn run(cmd: &mut std::process::Command) -> String {
        let out = cmd.output().unwrap();
        let said = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
        assert!(out.status.success(), "{cmd:?}: {}", said.chars().rev().take(1500).collect::<Vec<_>>().into_iter().rev().collect::<String>());
        String::from_utf8_lossy(&out.stdout).into_owned()
    }

    #[cfg(target_os = "linux")]
    fn real_dnf(image: &str, dnf5: bool) {
        use super::super::mirror_clients::{dnf5_override, dnf_file, Mirror};
        use std::process::Command;
        let real = Real::new(if dnf5 { "real-dnf5" } else { "real-dnf4" });
        let etc = real.dir.join("etc");
        fs::create_dir_all(&etc).unwrap();
        run(Command::new("docker").args(["run", "--rm", "-v", &format!("{}:/out", etc.display()), image, "sh", "-c", "for d in /etc/yum.repos.d /usr/share/dnf5/repos.d; do cp $d/*.repo /out/ 2>/dev/null; done; chmod a+rw /out/*"]));
        let mirror = Mirror { caches: &real.at, more: &[] };
        let files: Vec<PathBuf> = fs::read_dir(&etc).unwrap().flatten().map(|e| e.path()).collect();
        let texts: Vec<String> = files.iter().map(|p| fs::read_to_string(p).unwrap()).collect();
        let place = if dnf5 {
            fs::create_dir_all(real.dir.join("over")).unwrap();
            let text = dnf5_override(&texts, &mirror);
            assert!(text.contains("[fedora]") && text.contains("[updates]"), "{text}");
            fs::write(real.dir.join("over/90-z9-update-cache.repo"), text).unwrap();
            format!("{}:/etc/dnf/repos.override.d:ro", real.dir.join("over").display())
        } else {
            for (p, old) in files.iter().zip(&texts) {
                fs::write(p, dnf_file(old, &mirror, false)).unwrap();
            }
            format!("{}:/etc/yum.repos.d:ro", etc.display())
        };
        real.try_all(image, |_, _| {
            let said = run(Command::new("docker").args(["run", "--rm", "--network", "host", "-v", &place, image, "sh", "-c", "dnf -y install --downloadonly tree zsh 2>&1 && find /var/cache -name '*.rpm' | wc -l"]));
            assert!(said.lines().last().unwrap().trim().parse::<u32>().unwrap() >= 2, "{said}");
        });
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_dnf5_of_fedora_with_and_without_the_mirror() {
        real_dnf("fedora:latest", true);
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_dnf4_of_rocky_with_and_without_the_mirror() {
        real_dnf("rockylinux/rockylinux:9", false);
    }

    #[cfg(target_os = "linux")]
    fn real_zypper(image: &str) {
        use super::super::mirror_clients::{zypp_file, zypp_index, zypp_script};
        use std::process::Command;
        const INDEX: &str = "/usr/share/zypp/local/service/openSUSE/repo/repoindex.xml";
        let real = Real::new(&image.replace(['/', ':'], "-"));
        let etc = real.dir.join("etc");
        fs::create_dir_all(&etc).unwrap();
        run(Command::new("docker").args(["run", "--rm", "-v", &format!("{}:/out", etc.display()), image, "sh", "-c", &format!("cp /etc/zypp/repos.d/*.repo /out/; cp -L {INDEX} /out/ 2>/dev/null; chmod a+rw /out/*")]));
        let mut asks = 0;
        for path in fs::read_dir(&etc).unwrap().flatten().map(|e| e.path()) {
            let old = fs::read_to_string(&path).unwrap();
            let new = if path.ends_with("repoindex.xml") { zypp_index(&old, true) } else { zypp_file(&old, true) };
            asks += new.matches("plugin:").count();
            fs::write(&path, new).unwrap();
        }
        assert!(asks > 0, "no address of {image} was changed");
        fs::write(real.dir.join("ask"), zypp_script(&real.at)).unwrap();
        real.try_all(image, |r, _| {
            let go = format!("cp /in/etc/*.repo /etc/zypp/repos.d/; [ -f /in/etc/repoindex.xml ] && cat /in/etc/repoindex.xml > {INDEX}; mkdir -p /usr/lib/zypp/plugins/urlresolver && install -m 755 /in/ask /usr/lib/zypp/plugins/urlresolver/z9-update-cache; \
                zypper --non-interactive --gpg-auto-import-keys install --download-only tree zsh 2>&1; grep -h '^baseurl' /etc/zypp/repos.d/*.repo; ls -R /var/cache/zypp | grep -c '[.]rpm$'"); // the image has no `find`
            let said = run(Command::new("docker").args(["run", "--rm", "--network", "host", "-v", &format!("{}:/in:ro", r.dir.display()), image, "sh", "-c", &go]));
            // In one line, the end first: the page of the run shows only the beginning of a message.
            let end = said.lines().rev().take(30).collect::<Vec<_>>().join(" / ");
            assert!(said.contains("baseurl=plugin:"), "zypper wrote the files anew: {end}");
            assert!(said.lines().last().unwrap().trim().parse::<u32>().unwrap() >= 2, "too few packages: {end}");
        });
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_zypper_of_tumbleweed_with_and_without_the_mirror() {
        real_zypper("opensuse/tumbleweed");
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_zypper_of_leap_with_and_without_the_mirror() {
        real_zypper("opensuse/leap");
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_pacman_with_and_without_the_mirror() {
        use super::super::mirror_clients::{pacman_can, pacman_file, Mirror};
        use std::process::Command;
        let real = Real::new("real-pacman");
        let old = run(Command::new("docker").args(["run", "--rm", "archlinux:latest", "cat", "/etc/pacman.d/mirrorlist"]));
        assert!(pacman_can(&run(Command::new("docker").args(["run", "--rm", "archlinux:latest", "pacman", "--version"]))));
        let new = pacman_file(&old, &Mirror { caches: &real.at, more: &[] });
        assert!(new.contains("CacheServer = "), "{old}");
        let list = real.dir.join("mirrorlist");
        fs::write(&list, new).unwrap();
        real.try_all("Arch Linux", |_, _| {
            let said = run(Command::new("docker").args(["run", "--rm", "--network", "host", "-v", &format!("{}:/etc/pacman.d/mirrorlist:ro", list.display()), "archlinux:latest", "sh", "-c",
                "pacman -Syw --noconfirm --disable-sandbox tree zsh 2>&1 && ls /var/cache/pacman/pkg/*.zst | wc -l"]));
            assert!(said.lines().last().unwrap().trim().parse::<u32>().unwrap() >= 2, "{said}");
        });
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_apt_with_an_https_source() {
        use super::super::mirror_clients::{apt_file, apt_list, Mirror};
        const URL: &str = "https://download.docker.com/linux/ubuntu";
        let real = Real::new("real-apt-https");
        let key = reqwest::blocking::get(format!("{URL}/gpg")).unwrap().text().unwrap();
        fs::write(real.dir.join("docker.asc"), key).unwrap();
        let list = real.dir.join("docker.list");
        fs::write(&list, apt_list(URL, &Mirror { caches: &real.at, more: &[] }.of(URL).unwrap())).unwrap();
        let own = format!("Types: deb\nURIs: {URL}\nSuites: noble\nComponents: stable\nSigned-By: {}\n", real.dir.join("docker.asc").display());
        let new = apt_file(&own, true, &mut |u| (u == URL).then(|| format!("mirror+file:{}", list.display())));
        real.try_all("apt", |r, n| {
            let pc = r.dir.join(format!("pc{n}"));
            for sub in ["lists/partial", "cache/archives/partial", "got", "parts"] {
                fs::create_dir_all(pc.join(sub)).unwrap();
            }
            fs::write(pc.join("parts/docker.sources"), &new).unwrap();
            fs::write(pc.join("status"), "").unwrap();
            for what in [vec!["update"], vec!["download", "docker-compose-plugin"]] {
                run(std::process::Command::new("apt-get").current_dir(pc.join("got")).args(["-o", "Dir::Etc::sourcelist=/nonexistent", "-o", &format!("Dir::Etc::sourceparts={}", pc.join("parts").display())])
                    .args(["-o", &format!("Dir::State::lists={}", pc.join("lists").display()), "-o", &format!("Dir::Cache={}", pc.join("cache").display()), "-o", &format!("Dir::State::status={}", pc.join("status").display())])
                    .args(["-o", "Debug::NoLocking=1", "-o", "APT::Update::Error-Mode=any"]).args(what));
            }
            assert_eq!(fs::read_dir(pc.join("got")).unwrap().count(), 1);
        });
    }

    /// Flatpak has no second address: the agent changes it back, as the third computer here does.
    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_flatpak_with_and_without_the_mirror() {
        use super::super::mirror_clients::Mirror;
        const URL: &str = "https://dl.flathub.org/repo/";
        let real = Real::new("real-flatpak");
        real.try_all("Flatpak", |r, n| {
            let home = r.dir.join(format!("home{n}"));
            fs::create_dir_all(&home).unwrap();
            let flatpak = |args: &[&str]| run(std::process::Command::new("dbus-run-session").args(["--", "flatpak"]).args(args).env("HOME", &home).env("XDG_DATA_HOME", home.join("data")));
            flatpak(&["remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"]);
            let to = Mirror { caches: &r.at, more: &[] }.of(URL).unwrap().remove(0);
            flatpak(&["remote-modify", "--user", &format!("--url={to}"), "flathub"]);
            if n == 3 {
                flatpak(&["remote-modify", "--user", &format!("--url={URL}"), "flathub"]);
            }
            flatpak(&["install", "--user", "-y", "--noninteractive", "--no-related", "--no-deps", "flathub", "org.gnome.Calculator//stable"]);
            let now = flatpak(&["remotes", "--user", "--columns=name,url"]);
            assert!(now.contains(if n == 3 { URL } else { &to }), "{now}");
        });
    }

    #[cfg(target_os = "linux")]
    #[test]
    #[ignore]
    fn real_homebrew_with_and_without_the_mirror() {
        use super::super::mirror_clients::{brew_file, Mirror};
        const BREW: &str = "/home/linuxbrew/.linuxbrew/bin/brew";
        let real = Real::new("real-brew");
        let text = brew_file("", &Mirror { caches: &real.at, more: &[] }).unwrap();
        real.try_all("Homebrew", |r, n| {
            let own = r.dir.join(format!("brew{n}"));
            fs::create_dir_all(own.join("homebrew")).unwrap();
            fs::write(own.join("homebrew/brew.env"), &text).unwrap(); // read from here as from /etc/homebrew
            let said = run(std::process::Command::new(BREW).args(["fetch", "--force", "--verbose", "jq"]).env("XDG_CONFIG_HOME", &own).env("HOMEBREW_CACHE", own.join("cache")).env("HOMEBREW_NO_AUTO_UPDATE", "1").env("HOMEBREW_CURL_RETRIES", "4"));
            assert!(fs::read_dir(own.join("cache/downloads")).unwrap().flatten().any(|f| f.file_name().to_string_lossy().contains("jq")), "{said}");
        });
    }

    #[test]
    fn a_value_of_the_registry() {
        let printed = "\r\nHKEY_LOCAL_MACHINE\\SOFTWARE\\X\r\n    DOCacheHost    REG_SZ    192.0.2.10\r\n\r\n";
        assert_eq!(reg_value(printed, "DOCacheHost").as_deref(), Some("192.0.2.10"));
        assert_eq!(reg_value(printed, "Other"), None);
    }
}
