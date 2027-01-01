//! Signed self-update (SHA-256 verified atomic binary replacement) and macOS app-bundle sync.

use crate::security::sha256_hex;
use reqwest::blocking::Client;
use std::fs;
use std::time::Duration;

/// Ok(true): replaced, restart needed. Ok(false): the running binary already is that build.
pub fn apply_signed_self_update(_client: &Client, url: &str, expected_sha256: &str) -> Result<bool, String> {
    if let Ok(cur) = std::env::current_exe().and_then(fs::read) {
        if sha256_hex(&cur) == expected_sha256.to_lowercase() {
            return Ok(false);
        }
    }
    let dl_client = Client::builder()
        .timeout(Duration::from_secs(120))
        .user_agent(concat!("LAN-NOC-Rust-Agent/", env!("CARGO_PKG_VERSION")))
        .build()
        .map_err(|e| format!("dl_client: {e}"))?;
    let bytes = dl_client
        .get(url)
        .send()
        .and_then(|r| r.error_for_status())
        .and_then(|r| r.bytes())
        .map_err(|e| format!("Download failed: {e}"))?;
    let actual_sha = sha256_hex(&bytes);
    if actual_sha != expected_sha256.to_lowercase() {
        return Err(format!("SHA-256 mismatch: expected {expected_sha256}, got {actual_sha}"));
    }
    let exe = program_file().map_err(|e| format!("current_exe: {e}"))?;
    let new_path = exe.with_extension("new");
    let old_path = exe.with_extension(format!("old.{}", std::process::id()));
    fs::write(&new_path, &bytes).map_err(|e| format!("write new binary: {e}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(&new_path, fs::Permissions::from_mode(0o755));
    }
    if let Err(why) = starts_here(&new_path) {
        let _ = fs::remove_file(&new_path);
        return Err(format!("the new agent {why}; the old one stays"));
    }
    #[cfg(unix)]
    {
        fs::rename(&new_path, &exe).map_err(|e| format!("atomic replace failed: {e}"))?;
    }
    #[cfg(windows)]
    {
        // Best-effort cleanup of any stale .old* backups from prior updates
        if let Some(parent) = exe.parent() {
            if let Ok(entries) = fs::read_dir(parent) {
                for ent in entries.flatten() {
                    if let Some(n) = ent.file_name().to_str() {
                        if n.starts_with("lannoc-agent.old") {
                            let _ = fs::remove_file(ent.path());
                        }
                    }
                }
            }
        }
        fs::rename(&exe, &old_path).map_err(|e| format!("rename running exe: {e}"))?;
        fs::rename(&new_path, &exe).map_err(|e| format!("swap new exe: {e}"))?;
    }
    let _ = old_path;
    Ok(true)
}

/// Runs the new program once with --version. One that cannot start on this computer (a missing system library, another
/// processor) would replace the agent and never report again.
fn starts_here(program: &std::path::Path) -> Result<(), String> {
    #[cfg(windows)]
    {
        #[link(name = "kernel32")]
        extern "system" {
            fn SetErrorMode(mode: u32) -> u32;
        }
        // SAFETY: a plain flag. Without it Windows waits with a message box when a library is missing, which nobody sees.
        unsafe { SetErrorMode(0x0001 | 0x8000) }; // SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX
    }
    let mut child = std::process::Command::new(program)
        .arg("--version")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .spawn()
        .map_err(|e| format!("does not start: {e}"))?;
    for _ in 0..240 {
        match child.try_wait() {
            Ok(Some(st)) if st.success() => return Ok(()),
            Ok(Some(st)) => return Err(format!("ended with {st}")),
            Ok(None) => std::thread::sleep(Duration::from_millis(250)),
            Err(e) => return Err(e.to_string()),
        }
    }
    let _ = child.kill();
    let _ = child.wait();
    Err("did not answer within a minute".to_string())
}

/// The file of the running program. macOS names the link it was started through (/usr/local/bin/lannoc-agent); replacing
/// that would turn the link into a file of its own and leave the program in the app folder old for good.
fn program_file() -> std::io::Result<std::path::PathBuf> {
    let exe = std::env::current_exe()?;
    #[cfg(unix)]
    {
        if let Ok(real) = fs::canonicalize(&exe) {
            return Ok(real);
        }
    }
    Ok(exe)
}

/// Remote Desktop runs the program in the app folder. Up to 5.28.1 an update left that one old when the service runs
/// /usr/local/bin/lannoc-agent, so the installed agent brings it to its own version when it starts.
#[cfg(target_os = "macos")]
pub fn renew_app_copy() {
    use std::os::unix::fs::PermissionsExt;
    use std::process::Command;
    let app = std::path::Path::new("/Library/Application Support/LAN-NOC/LAN NOC Agent.app");
    let copy = app.join("Contents/MacOS/lannoc-agent");
    let Ok(exe) = program_file() else { return };
    if exe == copy {
        // An update of this program puts one without the app's signature in its place.
        let signed = Command::new("/usr/bin/codesign").arg("-dv").arg(app).output();
        if signed.map_or(false, |o| !signed_as_the_app(&String::from_utf8_lossy(&o.stderr))) {
            sign_app(app);
        }
        return;
    }
    if exe != std::path::Path::new("/usr/local/bin/lannoc-agent") || !copy.is_file() {
        return;
    }
    // Compared by version: signing the app changes the bytes of the copy.
    let version = Command::new(&copy).arg("--version").output().map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    if version.split_whitespace().last() == Some(env!("CARGO_PKG_VERSION")) {
        return;
    }
    let new = copy.with_extension("new");
    let done = fs::copy(&exe, &new)
        .and_then(|_| fs::set_permissions(&new, fs::Permissions::from_mode(0o755)))
        .and_then(|_| fs::rename(&new, &copy));
    if let Err(e) = done {
        let _ = fs::remove_file(&new);
        eprintln!("[lannoc-agent] could not renew the program in the app folder: {e}");
        return;
    }
    sign_app(app);
    println!("[lannoc-agent] renewed the program in the app folder");
}

/// What `codesign -dv` says about the app: our own name, and not the one that the compiler gave the bare program.
#[cfg(any(target_os = "macos", test))]
fn signed_as_the_app(said: &str) -> bool {
    said.lines().any(|l| l.trim() == "Identifier=com.stsfin.lannoc-agent")
}

#[cfg(target_os = "macos")]
fn sign_app(app: &std::path::Path) {
    use std::process::Command;
    let signed = Command::new("/usr/bin/codesign").args(["--force", "--deep", "--sign", "-", "--identifier", "com.stsfin.lannoc-agent"]).arg(app).output();
    if !signed.map_or(false, |o| o.status.success()) {
        eprintln!("[lannoc-agent] the app could not be signed: it may have to be allowed again by hand");
        return;
    }
    // What the user allowed was for the old program: macOS shows it as on, but it does not count. Let it ask again.
    for what in ["ScreenCapture", "Accessibility"] {
        let _ = Command::new("/usr/bin/tccutil").args(["reset", what, "com.stsfin.lannoc-agent"]).output();
    }
}

#[cfg(test)]
mod tests {
    use super::signed_as_the_app;

    #[test]
    fn a_program_that_replaced_itself_is_not_signed_as_the_app() {
        assert!(signed_as_the_app("Executable=/x/lannoc-agent\nIdentifier=com.stsfin.lannoc-agent\nSignature=adhoc\n"));
        assert!(!signed_as_the_app("Executable=/x/lannoc-agent\nIdentifier=lannoc_agent-5f2a\nSignature=adhoc\n"));
        assert!(!signed_as_the_app("/x/LAN NOC Agent.app: code object is not signed at all\n"));
    }
}

/// systemd (Restart=always) and launchd (KeepAlive) start the new binary by themselves. The Windows
/// scheduled task does not restart a program that exits normally, so start it again once this process
/// has exited (MultipleInstances=IgnoreNew would ignore a start while it still runs).
pub fn spawn_restart_after_update() {
    #[cfg(windows)]
    {
        let _ = std::process::Command::new("powershell")
            .args([
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                crate::windows::service::restart_command(),
            ])
            .spawn();
    }
}
