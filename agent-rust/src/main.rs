//! LAN NOC Native Rust Zero-Trust RMM Agent (Outbound-Only HTTPS).

mod telemetry;
use telemetry as collectors;
mod companion;
mod fs_helper;
mod mac_rd;
mod rd_webrtc;
mod security;
pub use security::tls_pin;
mod video_enc;
#[cfg(windows)]
mod win_native;
mod win_rd;
#[cfg(windows)]
mod win_service;

use clap::{Parser, Subcommand};
use reqwest::blocking::Client;
use security::{sha256_hex, ReplayGuard, SignedCommandEnvelope, SignedUninstallEnvelope, SignedUpdateEnvelope};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use std::process::Command;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::time::{Duration, Instant};

#[derive(Parser)]
#[command(name = "lannoc-agent", version, about = "LAN NOC Zero-Trust Rust RMM Agent")]
struct Cli {
    #[command(subcommand)]
    cmd: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Enroll this endpoint with a single-use LAN NOC enrollment token
    Enroll {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        config: PathBuf,
        #[arg(long, default_value = "")]
        pin_sha256: String,
        /// Explicitly opt in to signed remote script execution (default: read_only_telemetry)
        #[arg(long, default_value_t = false)]
        allow_remote_exec: bool,
        /// Optional comma-separated Standby LAN NOC server URLs for Active-Passive HA Failover
        #[arg(long, default_value = "")]
        failover_urls: String,
    },
    /// Run the outbound-only telemetry & signed command polling daemon
    Run {
        #[arg(long)]
        config: PathBuf,
    },
    /// Show optional Windows System Tray (Notification Area) status icon using HKLM\SOFTWARE\LAN-NOC\Agent
    Tray,
    /// Run the non-enrolled Tech Companion loopback helper (127.0.0.1:17945) for the local file tree.
    /// Runs as the signed-in technician only; it refuses to start as root / LocalSystem.
    Companion {
        #[arg(long, default_value_t = 17945)]
        port: u16,
        /// Only this web origin (e.g. https://noc.example.lan:8765) may call the companion. Repeatable.
        /// Without it, any localhost / private-LAN / .local / .lan / .internal origin may.
        #[arg(long = "allow-origin")]
        allow_origin: Vec<String>,
    },
    /// Native Windows Remote Desktop helper (runs in active user desktop session, zero PowerShell/AMSI)
    RdHelper {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        session_id: String,
        #[arg(long, default_value = "LAN NOC Admin")]
        operator: String,
        #[arg(long, default_value = "Remote support")]
        reason: String,
        #[arg(long, default_value_t = false)]
        require_consent: bool,
        /// Diagnostics: only capture for 60 s and log each attempt to this file.
        #[arg(long, hide = true)]
        probe_file: Option<String>,
        /// The server's TLS public-key pin. Given when the helper runs as the signed-in user, who may not be
        /// allowed to read the agent's config file (only SYSTEM and Administrators can).
        #[arg(long, hide = true, default_value = "")]
        pin_sha256: String,
    },
    /// macOS: print which Remote Desktop permissions are still missing ("screen", "accessibility").
    #[command(hide = true)]
    MacPermCheck,
    /// Remote file manager: answer LAN NOC's file requests (list, read, write, make folder) for one session.
    /// Without --server and --token it reads both from the agent's config, so the token is not in the process list.
    FsHelper {
        #[arg(long, default_value = "")]
        server: String,
        #[arg(long, default_value = "")]
        token: String,
        #[arg(long)]
        session_id: String,
    },
    /// Spawn rd-helper as NT AUTHORITY\SYSTEM inside the active Console/RDP session (captures Lock Screen & UAC)
    RdSpawn {
        #[arg(long)]
        server: String,
        #[arg(long)]
        token: String,
        #[arg(long)]
        session_id: String,
        #[arg(long, default_value = "LAN NOC Admin")]
        operator: String,
        #[arg(long, default_value = "Remote support")]
        reason: String,
        #[arg(long, default_value_t = false)]
        require_consent: bool,
        /// Internal: this run is the winlogon stepping stone; do not hop again.
        #[arg(long, default_value_t = false, hide = true)]
        no_hop: bool,
        /// Diagnostics: start the helper in capture-only mode, logging to this file.
        #[arg(long, hide = true)]
        probe_file: Option<String>,
    },
}

#[derive(Debug, Serialize, Deserialize)]
struct AgentConfig {
    server: String,
    #[serde(default)]
    failover_urls: Vec<String>,
    agent_id: String,
    agent_token: String,
    signing_key: String,
    #[serde(default)]
    server_ed25519_pubkey: String,
    #[serde(default)]
    pin_sha256: String,
    #[serde(default)]
    allow_remote_exec: bool,
    #[serde(default = "default_poll_sec")]
    poll_interval_sec: u64,
}

fn default_poll_sec() -> u64 { 20 }

#[derive(Debug, Deserialize)]
struct EnrollResponse {
    ok: bool,
    agent_id: Option<String>,
    agent_token: Option<String>,
    signing_key: Option<String>,
    ed25519_pubkey: Option<String>,
    poll_interval_sec: Option<u64>,
    error: Option<String>,
}

#[derive(Debug, Deserialize)]
struct WindowsTrayConfig {
    show_tray_icon: bool,
    icon_path: String,
    #[serde(default)]
    theme: Option<serde_json::Value>,
}

#[derive(Debug, Deserialize)]
struct WindowsPolicyConfig {
    #[serde(default)]
    uninstall_pin_sha256: String,
}

#[derive(Debug, Deserialize, Clone, PartialEq, Eq)]
struct DecoyPortSpec {
    port: u16,
    #[serde(default)]
    service: String,
}

#[derive(Debug, Deserialize)]
struct TelemetryResponse {
    ok: bool,
    #[serde(default)]
    ed25519_pubkey: String,
    #[serde(default)]
    commands: Vec<SignedCommandEnvelope>,
    #[serde(default)]
    update: Option<SignedUpdateEnvelope>,
    #[serde(default)]
    uninstall: Option<SignedUninstallEnvelope>,
    #[serde(default)]
    windows_tray: Option<WindowsTrayConfig>,
    #[serde(default)]
    windows_policy: Option<WindowsPolicyConfig>,
    /// Built-in scans the server asks for now ("inventory", "updates"). Only names: the code is ours.
    #[serde(default)]
    report_now: Vec<String>,
    /// The endpoint's "Choose drives" setting; used from the next report on.
    #[serde(default)]
    disk_config: Option<collectors::DiskConfig>,
    /// Assigned decoy TCP ports (server-role agents only).
    #[serde(default)]
    decoy_ports: Vec<DecoyPortSpec>,
}

/// The open decoy ports, each with the switch that ends its thread.
static DECOYS: std::sync::Mutex<Vec<(DecoyPortSpec, std::sync::Arc<AtomicBool>)>> = std::sync::Mutex::new(Vec::new());
/// What the server knows: the open ports, and those in use by another program.
static DECOYS_TOLD: std::sync::Mutex<(Vec<u16>, Vec<u16>)> = std::sync::Mutex::new((Vec::new(), Vec::new()));

/// Runs at every check-in: a port that stays keeps listening, and one that was in use is tried again.
fn reconcile_decoy_ports(client: &Client, base: &str, token: &str, want: &[DecoyPortSpec]) {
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

#[cfg(windows)]
fn sync_windows_uninstall_pin(pol: &WindowsPolicyConfig) {
    if pol.uninstall_pin_sha256.len() == 64 {
        let _ = Command::new("reg")
            .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "UninstallPinHash", "/t", "REG_SZ", "/d", &pol.uninstall_pin_sha256, "/f"])
            .output();
    } else {
        let _ = Command::new("reg")
            .args(["delete", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "UninstallPinHash", "/f"])
            .output();
    }
}

/// systemd (Restart=always) and launchd (KeepAlive) start the new binary by themselves. The Windows
/// scheduled task does not restart a program that exits normally, so start it again once this process
/// has exited (MultipleInstances=IgnoreNew would ignore a start while it still runs).
/// The LAN NOC logo for the tray icon, built into the Windows agent so the icon does not depend on the
/// installer downloading it from the server (a server without the file left the Windows shield icon).
#[cfg(windows)]
const TRAY_ICON_ICO: &[u8] = include_bytes!("../../lannoc-agent.ico");

#[cfg(windows)]
fn ensure_tray_icon_file() {
    let path = std::path::Path::new(r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico");
    // Replace known older default icons (pre-5.10.6 PNG-only icon and v5.10.7-v5.18.0 legacy triangle icon)
    // with the new Z9 Control Center icon while preserving any custom white-label icon.
    const OLD_DEFAULT_ICONS: &[&str] = &[
        "1c38756183ba5619d10b5a798048e90cd46dce4c010bd5f05c3b22b0a5754698",
        "d7ac0da93a8308109b1cacfa5c6cc67a94d6f8650dd4692a1ae731ae81686784",
    ];
    let ok = fs::read(path)
        .map(|b| {
            b.len() > 64
                && b[..4] == [0, 0, 1, 0]
                && !OLD_DEFAULT_ICONS.contains(&sha256_hex(&b).as_str())
        })
        .unwrap_or(false);
    if !ok {
        let _ = fs::write(path, TRAY_ICON_ICO);
    }
}

fn spawn_restart_after_update() {
    #[cfg(windows)]
    {
        let _ = Command::new("powershell")
            .args([
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                win_service::restart_command(),
            ])
            .spawn();
    }
}

#[cfg(unix)]
const UNIX_SELF_UNINSTALL_SH: &str = r#"( trap '' HUP; sleep 2
  if [ "$(uname -s)" = Darwin ]; then
    tccutil reset Accessibility com.stsfin.lannoc-agent 2>/dev/null || true
    tccutil reset ScreenCapture com.stsfin.lannoc-agent 2>/dev/null || true
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /Library/LaunchDaemons/io.lannoc.rmm-agent.plist
    rm -rf "/Library/Application Support/LAN-NOC"
    launchctl bootout system/io.lannoc.rmm-agent 2>/dev/null || true
  else
    systemctl disable lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
    [ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable 2>/dev/null
    crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l 2>/dev/null | grep -v lannoc-agent.py | crontab - 2>/dev/null)
    rm -f /etc/systemd/system/lannoc-agent.service /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py
    rm -rf /etc/lannoc-agent /etc/lannoc-rmm /var/lib/lannoc-agent
    systemctl daemon-reload 2>/dev/null || true
    pkill -f 'lannoc-agent[.]py run' 2>/dev/null
    systemctl stop lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
  fi
) </dev/null >/dev/null 2>&1 &
echo 'LAN NOC agent uninstall scheduled.'"#;

fn spawn_signed_self_uninstall() {
    #[cfg(unix)]
    {
        // Same script as _LINUX_UNINSTALL_SCRIPT in z9_rmm_agent.py (Linux and macOS; no nohup, which
        // fails under launchd; files first, service stop last).
        let _ = Command::new("sh")
            .args(["-c", UNIX_SELF_UNINSTALL_SH])
            .spawn();
    }
    #[cfg(windows)]
    {
        let _ = Command::new("powershell")
            .args([
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                "$u='C:\\Program Files\\LAN-NOC-Agent\\Uninstall-LanNocAgent.ps1'; if(Test-Path $u){ Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -ExecutionPolicy Bypass -File `\"$u`\" -ForceSigned\" } else { Start-Process cmd.exe -WindowStyle Hidden -ArgumentList '/c ping 127.0.0.1 -n 3 >nul & sc stop LANNOCAgent & sc delete LANNOCAgent & rmdir /s /q \"C:\\Program Files\\LAN-NOC-Agent\" & rmdir /s /q \"C:\\ProgramData\\LAN-NOC-Agent\"' }",
            ])
            .spawn();
    }
}

#[cfg(windows)]
fn sync_windows_tray_registry(tray: &WindowsTrayConfig) {
    let val = if tray.show_tray_icon { "1" } else { "0" };
    let _ = Command::new("reg")
        .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "ShowTrayIcon", "/t", "REG_DWORD", "/d", val, "/f"])
        .output();
    if !tray.icon_path.is_empty() {
        let _ = Command::new("reg")
            .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "IconPath", "/t", "REG_SZ", "/d", &tray.icon_path, "/f"])
            .output();
    }
    if let Some(ref theme) = tray.theme {
        if let Ok(raw) = serde_json::to_string(theme) {
            let _ = Command::new("reg")
                .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "TrayThemeJson", "/t", "REG_SZ", "/d", &raw, "/f"])
                .output();
        }
        if let Some(brand) = theme.get("brand_name").and_then(|v| v.as_str()).filter(|s| !s.is_empty()) {
            let _ = Command::new("reg")
                .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "BrandName", "/t", "REG_SZ", "/d", brand, "/f"])
                .output();
        }
    }
}

#[cfg(windows)]
fn update_windows_tray_status(status: &str) {
    let _ = Command::new("reg")
        .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "AgentStatus", "/t", "REG_SZ", "/d", status, "/f"])
        .output();
}

#[cfg(windows)]
fn run_windows_tray_helper() {
    // Lightweight PowerShell NotifyIcon host reading ShowTrayIcon, IconPath & AgentStatus from HKLM\SOFTWARE\LAN-NOC\Agent
    // Draws a live status color ball (green=online, amber=degraded, red=offline) onto the enterprise brand icon.
    let ps = r#"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -Namespace LanNocWin -Name Native -MemberDefinition '[System.Runtime.InteropServices.DllImport("user32.dll", SetLastError=true)] public static extern bool DestroyIcon(System.IntPtr hIcon);'
$script:lastHicon = [System.IntPtr]::Zero
$script:lastKey = ''
function Build-StatusIcon($iconPath, $status) {
    $bmp = New-Object System.Drawing.Bitmap(32, 32)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.Clear([System.Drawing.Color]::Transparent)
    try {
        if ($iconPath -and (Test-Path $iconPath)) {
            if ($iconPath.ToLower().EndsWith('.ico')) {
                $b = [System.IO.File]::ReadAllBytes($iconPath)
                $n = [BitConverter]::ToUInt16($b, 4); $best = -1; $bestW = 0
                for ($i = 0; $i -lt $n; $i++) {
                    $w = [int]$b[6 + 16 * $i]; if ($w -eq 0) { $w = 256 }
                    if ($best -lt 0 -or ([math]::Abs($w - 32) -lt [math]::Abs($bestW - 32))) { $best = $i; $bestW = $w }
                }
                $size = [BitConverter]::ToInt32($b, 6 + 16 * $best + 8); $off = [BitConverter]::ToInt32($b, 6 + 16 * $best + 12)
                if ($b[$off] -eq 0x89 -and $b[$off + 1] -eq 0x50) {
                    $ms = New-Object System.IO.MemoryStream($b, $off, $size)
                    $img = [System.Drawing.Image]::FromStream($ms)
                    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                    $g.DrawImage($img, 0, 0, 32, 32)
                    $img.Dispose(); $ms.Dispose()
                } else {
                    $ic = New-Object System.Drawing.Icon($iconPath, 32, 32)
                    $g.DrawIcon($ic, (New-Object System.Drawing.Rectangle(0, 0, 32, 32)))
                    $ic.Dispose()
                }
            } else {
                $img = [System.Drawing.Image]::FromFile($iconPath)
                $g.DrawImage($img, 0, 0, 32, 32)
                $img.Dispose()
            }
        } else {
            $g.DrawIcon([System.Drawing.SystemIcons]::Shield, (New-Object System.Drawing.Rectangle(0, 0, 32, 32)))
        }
    } catch {
        $g.DrawIcon([System.Drawing.SystemIcons]::Shield, (New-Object System.Drawing.Rectangle(0, 0, 32, 32)))
    }
    $col = switch ($status) {
        'online'   { [System.Drawing.Color]::FromArgb(255, 34, 197, 94) }
        'degraded' { [System.Drawing.Color]::FromArgb(255, 245, 158, 11) }
        default    { [System.Drawing.Color]::FromArgb(255, 239, 68, 68) }
    }
    $ring = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 15, 23, 42))
    $dot  = New-Object System.Drawing.SolidBrush($col)
    $g.FillEllipse($ring, 18, 18, 13, 13)
    $g.FillEllipse($dot,  20, 20, 9, 9)
    $ring.Dispose(); $dot.Dispose(); $g.Dispose()
    $hIcon = $bmp.GetHicon()
    $bmp.Dispose()
    $icon = [System.Drawing.Icon]::FromHandle($hIcon)
    return @($icon, $hIcon)
}
$reg = Get-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -ErrorAction SilentlyContinue
if (-not $reg -or $reg.ShowTrayIcon -ne 1) { exit 0 }
$ni = New-Object System.Windows.Forms.NotifyIcon
$refresh = {
    $r = Get-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -ErrorAction SilentlyContinue
    if (-not $r -or $r.ShowTrayIcon -ne 1) { $ni.Visible = $false; [System.Windows.Forms.Application]::Exit(); return }
    $st = if ($r.AgentStatus) { $r.AgentStatus } else { 'online' }
    $brand = if ($r.BrandName) { $r.BrandName } else { 'Z9 Control Center' }
    $icoPath = if ($r.IconPath) { $r.IconPath } else { 'C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico' }
    $icoSig = '0'
    try {
        if ($icoPath -and (Test-Path -LiteralPath $icoPath)) {
            $fi = Get-Item -LiteralPath $icoPath -ErrorAction SilentlyContinue
            if ($fi) { $icoSig = "$($fi.LastWriteTimeUtc.Ticks):$($fi.Length)" }
        }
    } catch {}
    $key = "$icoPath|$st|$icoSig"
    if ($key -ne $script:lastKey) {
        $prevIcon = $ni.Icon
        $prevH = $script:lastHicon
        $pair = Build-StatusIcon $icoPath $st
        $ni.Icon = $pair[0]
        $script:lastHicon = $pair[1]
        $script:lastKey = $key
        if ($prevIcon) { try { $prevIcon.Dispose() } catch {} }
        if ($prevH -ne [System.IntPtr]::Zero) { try { [LanNocWin.Native]::DestroyIcon($prevH) | Out-Null } catch {} }
    }
    $tip = "$brand ($st)"
    if ($tip.Length -gt 63) { $tip = $tip.Substring(0, 63) }
    $ni.Text = $tip
    # Phase 23.1: Workstation Reboot Deferral / Snooze Prompt
    if ($r.PendingReboot -eq 1 -and -not $script:rebootDialogOpen) {
        $due = 0L
        try { $due = [long]$r.RebootAfterEpoch } catch {}
        $nowE = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        if ($nowE -ge $due) {
            $script:rebootDialogOpen = $true
            $snoozed = 0; $maxS = 3
            try { $snoozed = [int]$r.RebootSnoozeCount } catch {}
            try { if ($r.RebootMaxSnooze -gt 0) { $maxS = [int]$r.RebootMaxSnooze } } catch {}
            $rem = [Math]::Max(0, $maxS - $snoozed)
            $dlg = New-Object System.Windows.Forms.Form
            $dlg.Text = "$brand - Restart Required"
            $dlg.Size = New-Object System.Drawing.Size(420, 185)
            $dlg.StartPosition = 'CenterScreen'
            $dlg.TopMost = $true
            $dlg.FormBorderStyle = 'FixedDialog'
            $dlg.MaximizeBox = $false; $dlg.MinimizeBox = $false
            $lbl = New-Object System.Windows.Forms.Label
            $lbl.Text = "Updates have been installed and a restart is required.`nRemaining snoozes: $rem of $maxS."
            $lbl.Location = New-Object System.Drawing.Point(16, 16)
            $lbl.Size = New-Object System.Drawing.Size(375, 55)
            $dlg.Controls.Add($lbl)
            $btnNow = New-Object System.Windows.Forms.Button; $btnNow.Text = 'Restart Now'; $btnNow.Location = New-Object System.Drawing.Point(16, 95); $btnNow.Size = New-Object System.Drawing.Size(110, 30)
            $btn1h  = New-Object System.Windows.Forms.Button; $btn1h.Text  = 'Snooze 1h';   $btn1h.Location  = New-Object System.Drawing.Point(134, 95); $btn1h.Size  = New-Object System.Drawing.Size(85, 30); $btn1h.Enabled = ($rem -gt 0)
            $btn4h  = New-Object System.Windows.Forms.Button; $btn4h.Text  = 'Snooze 4h';   $btn4h.Location  = New-Object System.Drawing.Point(225, 95); $btn4h.Size  = New-Object System.Drawing.Size(85, 30); $btn4h.Enabled = ($rem -gt 0)
            $btnEve = New-Object System.Windows.Forms.Button; $btnEve.Text = 'Tonight';     $btnEve.Location = New-Object System.Drawing.Point(316, 95); $btnEve.Size = New-Object System.Drawing.Size(75, 30); $btnEve.Enabled = ($rem -gt 0)
            $script:rbChoice = 0
            $btnNow.Add_Click({ $script:rbChoice = 1; $dlg.Close() })
            $btn1h.Add_Click({  $script:rbChoice = 2; $dlg.Close() })
            $btn4h.Add_Click({  $script:rbChoice = 3; $dlg.Close() })
            $btnEve.Add_Click({ $script:rbChoice = 4; $dlg.Close() })
            $dlg.Controls.AddRange(@($btnNow, $btn1h, $btn4h, $btnEve))
            [void]$dlg.ShowDialog()
            $script:rebootDialogOpen = $false
            if ($script:rbChoice -eq 1 -or $rem -le 0) {
                try { Set-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -Name PendingReboot -Value 0 -ErrorAction SilentlyContinue } catch {}
                Start-Process shutdown.exe -ArgumentList '/r /t 30 /c "Z9 Control Center scheduled restart"' -WindowStyle Hidden
            } else {
                $addSec = switch ($script:rbChoice) { 2 { 3600 } 3 { 14400 } 4 { 28800 } default { 3600 } }
                $nextE = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + $addSec
                try {
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -Name RebootAfterEpoch -Value $nextE -ErrorAction SilentlyContinue
                    Set-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -Name RebootSnoozeCount -Value ($snoozed + 1) -ErrorAction SilentlyContinue
                } catch {}
            }
        }
    }
}
$script:rebootDialogOpen = $false
& $refresh
$ni.Visible = $true
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 15000
$timer.Add_Tick($refresh)
$timer.Start()
$menu = New-Object System.Windows.Forms.ContextMenuStrip
# Phase 23.2: End-User Self-Service Tray Menu
$copyItem = $menu.Items.Add('Copy Hostname & IP')
$copyItem.Add_Click({
    $hn = $env:COMPUTERNAME
    $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1 -ExpandProperty IPAddress)
    $txt = "Hostname: $hn | IP: $ip"
    try { [System.Windows.Forms.Clipboard]::SetText($txt) } catch {}
    $ni.ShowBalloonTip(3000, 'LAN NOC', "Copied: $txt", [System.Windows.Forms.ToolTipIcon]::Info)
})
$helpItem = $menu.Items.Add('Request Remote Support...')
$helpItem.Add_Click({
    $f = New-Object System.Windows.Forms.Form; $f.Text = 'Request Remote Support'; $f.Size = New-Object System.Drawing.Size(380, 170); $f.StartPosition = 'CenterScreen'; $f.TopMost = $true
    $tb = New-Object System.Windows.Forms.TextBox; $tb.Multiline = $true; $tb.Location = New-Object System.Drawing.Point(12, 12); $tb.Size = New-Object System.Drawing.Size(340, 75); $tb.Text = 'Please assist with this computer.'
    $ok = New-Object System.Windows.Forms.Button; $ok.Text = 'Send Request'; $ok.Location = New-Object System.Drawing.Point(242, 95); $ok.Size = New-Object System.Drawing.Size(110, 28)
    $ok.Add_Click({
        try {
            $dir = 'C:\ProgramData\LAN-NOC-Agent\tray-requests'
            $fn = Join-Path $dir ("req-" + [guid]::NewGuid().ToString('N') + ".json")
            $json = (@{ hostname=$env:COMPUTERNAME; user=$env:USERNAME; message=$tb.Text } | ConvertTo-Json -Compress)
            [System.IO.File]::WriteAllText($fn, $json, [System.Text.UTF8Encoding]::new($false))
            $ni.ShowBalloonTip(4000, 'Z9 Control Center', 'Support request queued for IT.', [System.Windows.Forms.ToolTipIcon]::Info)
        } catch {
            $ni.ShowBalloonTip(4000, 'Z9 Control Center', 'Could not queue support request.', [System.Windows.Forms.ToolTipIcon]::Warning)
        }
        $f.Close()
    })
    $f.Controls.AddRange(@($tb, $ok)); [void]$f.ShowDialog()
})
$netItem = $menu.Items.Add('Quick Network Check')
$netItem.Add_Click({
    $gw = (Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty NextHop)
    $gwOk = if ($gw) { Test-Connection -ComputerName $gw -Count 1 -Quiet -ErrorAction SilentlyContinue } else { $false }
    $dnsOk = Test-Connection -ComputerName '1.1.1.1' -Count 1 -Quiet -ErrorAction SilentlyContinue
    $msg = "Host: $env:COMPUTERNAME`nGateway ($gw): $(if($gwOk){'OK'}else{'FAIL'})`nInternet (1.1.1.1): $(if($dnsOk){'OK'}else{'FAIL'})"
    [System.Windows.Forms.MessageBox]::Show($msg, 'LAN NOC Network Check', [System.Windows.Forms.MessageBoxButtons]::OK, [System.Windows.Forms.MessageBoxIcon]::Information) | Out-Null
})
[void]$menu.Items.Add('-')
$exitItem = $menu.Items.Add('Hide Tray Icon')
$exitItem.Add_Click({ $timer.Stop(); $ni.Visible = $false; [System.Windows.Forms.Application]::Exit() })
$ni.ContextMenuStrip = $menu
# Phase 25.7: White-Label Themeable Branded Popup on Left-Click
function Parse-HexColor($hex, $fallback) {
    try { return [System.Drawing.ColorTranslator]::FromHtml($hex) } catch { return [System.Drawing.ColorTranslator]::FromHtml($fallback) }
}
$ni.Add_MouseClick({
    param($s, $e)
    if ($e.Button -ne [System.Windows.Forms.MouseButtons]::Left) { return }
    $r = Get-ItemProperty -Path 'HKLM:\SOFTWARE\LAN-NOC\Agent' -ErrorAction SilentlyContinue
    $th = $null
    try { if ($r.TrayThemeJson) { $th = $r.TrayThemeJson | ConvertFrom-Json } } catch {}
    $brand = if ($th -and $th.brand_name) { $th.brand_name } elseif ($r.BrandName) { $r.BrandName } else { 'LAN NOC IT Support' }
    $sub   = if ($th -and $th.subtitle)   { $th.subtitle } else { 'Managed Endpoint & Helpdesk' }
    $bgC   = Parse-HexColor ($th.bg_color)     '#0f172a'
    $cardC = Parse-HexColor ($th.card_color)   '#1e293b'
    $accC  = Parse-HexColor ($th.accent_color) '#38bdf8'
    $txtC  = Parse-HexColor ($th.text_color)   '#f8fafc'
    $links = @(); if ($th -and $th.custom_links) { $links = @($th.custom_links) }
    $h = 240 + ($links.Count * 34)
    $pop = New-Object System.Windows.Forms.Form
    $pop.Text = $brand; $pop.FormBorderStyle = 'FixedToolWindow'; $pop.StartPosition = 'Manual'
    $pop.TopMost = $true; $pop.BackColor = $bgC; $pop.ForeColor = $txtC; $pop.Size = New-Object System.Drawing.Size(320, $h)
    $wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $pop.Location = New-Object System.Drawing.Point(($wa.Right - 332), ($wa.Bottom - $h - 12))
    $hdr = New-Object System.Windows.Forms.Label; $hdr.Text = $brand; $hdr.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold); $hdr.ForeColor = $accC; $hdr.Location = New-Object System.Drawing.Point(14, 12); $hdr.Size = New-Object System.Drawing.Size(288, 22)
    $subL = New-Object System.Windows.Forms.Label; $subL.Text = $sub; $subL.Font = New-Object System.Drawing.Font('Segoe UI', 8.5); $subL.ForeColor = $txtC; $subL.Location = New-Object System.Drawing.Point(14, 34); $subL.Size = New-Object System.Drawing.Size(288, 18)
    $pop.Controls.AddRange(@($hdr, $subL))
    $y = 62
    function Add-PopBtn($label, $act) {
        $b = New-Object System.Windows.Forms.Button; $b.Text = $label; $b.FlatStyle = 'Flat'; $b.BackColor = $cardC; $b.ForeColor = $txtC
        $b.FlatAppearance.BorderColor = $accC; $b.Location = New-Object System.Drawing.Point(14, $y); $b.Size = New-Object System.Drawing.Size(280, 28)
        $b.Add_Click($act); $pop.Controls.Add($b); $script:y += 34
    }
    if (-not $th -or $th.show_copy_ip -ne $false) { Add-PopBtn 'Copy Hostname & IP' { $copyItem.PerformClick(); $pop.Close() } }
    if (-not $th -or $th.show_support -ne $false) { Add-PopBtn 'Request Remote Support...' { $pop.Close(); $helpItem.PerformClick() } }
    if (-not $th -or $th.show_netcheck -ne $false) { Add-PopBtn 'Quick Network Check' { $pop.Close(); $netItem.PerformClick() } }
    foreach ($lk in $links) {
        if ($lk.label -and $lk.url -match '^(https?://|mailto:)') {
            $u = $lk.url
            Add-PopBtn $lk.label ({ param($s,$e) Start-Process $u; $pop.Close() }.GetNewClosure())
        }
    }
    $pop.Add_Deactivate({ $pop.Close() })
    [void]$pop.Show()
})
[System.Windows.Forms.Application]::Run()
"#;
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        let _ = Command::new("powershell")
            .args(["-NoProfile", "-WindowStyle", "Hidden", "-Command", ps])
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
    #[cfg(not(windows))]
    {
        let _ = ps;
    }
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
fn renew_app_copy() {
    use std::os::unix::fs::PermissionsExt;
    let app = std::path::Path::new("/Library/Application Support/LAN-NOC/LAN NOC Agent.app");
    let copy = app.join("Contents/MacOS/lannoc-agent");
    let Ok(exe) = program_file() else { return };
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
    let _ = Command::new("/usr/bin/codesign").args(["--force", "--deep", "--sign", "-", "--identifier", "com.stsfin.lannoc-agent"]).arg(app).output();
    // What the user allowed was for the old program: macOS shows it as on, but it does not count. Let it ask again.
    for what in ["ScreenCapture", "Accessibility"] {
        let _ = Command::new("/usr/bin/tccutil").args(["reset", what, "com.stsfin.lannoc-agent"]).output();
    }
    println!("[lannoc-agent] renewed the program in the app folder");
}

/// Ok(true): replaced, restart needed. Ok(false): the running binary already is that build.
fn apply_signed_self_update(_client: &Client, url: &str, expected_sha256: &str) -> Result<bool, String> {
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

/// Writes the agent's config. It holds the agent's token, so only its owner may read it; on Windows the installer
/// sets the rights of the folder.
fn write_config(path: &std::path::Path, text: &str) -> std::io::Result<()> {
    let mut o = fs::OpenOptions::new();
    o.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    let mut f = o.open(path)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        f.set_permissions(fs::Permissions::from_mode(0o600))?; // the file may exist with wider rights
    }
    std::io::Write::write_all(&mut f, text.as_bytes())
}

/// Where the installers put the agent's config.
fn usual_config() -> Option<&'static std::path::Path> {
    [
        r"C:\ProgramData\LAN-NOC-Agent\config.json",
        "/etc/lannoc-agent/config.json",
        "/etc/lannoc-rmm/config.json",
        "/Library/Application Support/LAN-NOC/agent.json",
    ]
    .into_iter()
    .map(std::path::Path::new)
    .find(|p| p.exists())
}

/// The server address and agent token from the agent's config.
fn server_and_token() -> Option<(String, String)> {
    let txt = fs::read_to_string(usual_config()?).ok()?;
    let v: serde_json::Value = serde_json::from_str(txt.trim_start_matches('\u{feff}')).ok()?;
    let text = |k: &str| v.get(k).and_then(|x| x.as_str()).filter(|s| !s.is_empty()).map(str::to_string);
    Some((text("server")?, text("agent_token")?))
}

/// Pin from config.json, for the connection to the server (see tls_pin.rs).
fn load_pin_from_config(config: &std::path::Path) {
    if let Ok(txt) = fs::read_to_string(config) {
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(&txt) {
            tls_pin::set_pin(v.get("pin_sha256").and_then(|p| p.as_str()).unwrap_or(""));
        }
    }
}

fn build_http_client() -> Client {
    tls_pin::server_client_builder()
        .timeout(Duration::from_secs(20))
        .user_agent(concat!("LAN-NOC-Rust-Agent/", env!("CARGO_PKG_VERSION")))
        .build()
        .expect("Failed to build HTTPS client")
}

/// Signed commands that are still running in the background (see `run_command_in_background`).
static RUNNING_COMMANDS: AtomicUsize = AtomicUsize::new(0);

// Built-in scans: the inventory and update scans ship inside the agent (agent-rust/scripts/, written by
// packaging/gen_agent_scripts.py) and run when the server asks for a report, also in read-only mode.
// The server only names the scan; it never sends the code. Results go to /script-callback with our token.
#[cfg(windows)]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "powershell", include_str!("../scripts/windows-inventory.ps1"), 180),
    ("updates", "powershell", include_str!("../scripts/windows-updates.ps1"), 240),
];
#[cfg(target_os = "macos")]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "bash", include_str!("../scripts/macos-inventory.sh"), 180),
    ("updates", "bash", include_str!("../scripts/macos-updates.sh"), 300),
];
#[cfg(not(any(windows, target_os = "macos")))]
static BUILTIN_SCANS: [(&str, &str, &str, u64); 2] = [
    ("inventory", "bash", include_str!("../scripts/linux-inventory.sh"), 180),
    ("updates", "bash", include_str!("../scripts/linux-updates.sh"), 180),
];
static SCAN_RUNNING: [AtomicBool; 2] = [AtomicBool::new(false), AtomicBool::new(false)];

/// Start the built-in scans the server asked for, each at most once at a time.
fn run_builtin_scans(names: &[String]) {
    for (i, (what, shell, script, timeout)) in BUILTIN_SCANS.iter().enumerate() {
        if !names.iter().any(|n| n == what) || SCAN_RUNNING[i].swap(true, Ordering::SeqCst) {
            continue;
        }
        std::thread::spawn(move || {
            #[cfg(windows)]
            if *what == "inventory" {
                let apps = win_native::collect_installed_software_native();
                if !apps.is_empty() {
                    if let Ok(raw) = fs::read_to_string(r"C:\ProgramData\LAN-NOC-Agent\config.json") {
                        if let Ok(cfg) = serde_json::from_str::<AgentConfig>(raw.trim_start_matches('\u{feff}')) {
                            let base = cfg.server.trim_end_matches('/');
                            let client = build_http_client();
                            let payload = serde_json::json!({
                                "kind": "inventory",
                                "apps": apps,
                                "native": true,
                            });
                            if client
                                .post(format!("{base}/api/v56/rmm-agent/script-callback"))
                                .bearer_auth(&cfg.agent_token)
                                .timeout(Duration::from_secs(20))
                                .json(&payload)
                                .send()
                                .map(|r| r.status().is_success())
                                .unwrap_or(false)
                            {
                                SCAN_RUNNING[i].store(false, Ordering::SeqCst);
                                return;
                            }
                        }
                    }
                }
            }
            let (code, stdout, stderr, _ms) = execute_signed_script(shell, script, *timeout, None);
            if code != 0 {
                let msg = if stderr.trim().is_empty() { stdout } else { stderr };
                let tail: String = msg.trim().chars().rev().take(300).collect::<Vec<_>>().into_iter().rev().collect();
                eprintln!("[lannoc-agent] Built-in {what} scan exited with {code}: {tail}");
            }
            SCAN_RUNNING[i].store(false, Ordering::SeqCst);
        });
    }
}
/// Set by the wake listener when the server has work queued: the agent loop then checks in at once.
static WAKE_NOW: AtomicBool = AtomicBool::new(false);
/// The server the agent loop currently talks to (empty while the loop is not running).
static WAKE_BASE: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());

/// Keep one long-poll request open on the server's /wake endpoint, so queued commands, remote desktop and
/// terminal sessions start within a second or two instead of at the next check-in.
fn start_wake_listener(client: Client, token: String) {
    std::thread::spawn(move || loop {
        let base = WAKE_BASE.lock().map(|b| b.clone()).unwrap_or_default();
        if base.is_empty() {
            std::thread::sleep(Duration::from_secs(2));
            continue;
        }
        let started = Instant::now();
        let resp = client
            .post(format!("{base}/api/v56/rmm-agent/wake"))
            .bearer_auth(&token)
            .timeout(Duration::from_secs(40))
            .json(&serde_json::json!({}))
            .send();
        match resp {
            Ok(r) if r.status().is_success() => {
                let wake = r
                    .json::<serde_json::Value>()
                    .ok()
                    .and_then(|v| v.get("wake").and_then(|w| w.as_bool()))
                    .unwrap_or(false);
                if wake {
                    WAKE_NOW.store(true, Ordering::SeqCst);
                    std::thread::sleep(Duration::from_secs(2));
                } else if started.elapsed() < Duration::from_secs(2) {
                    std::thread::sleep(Duration::from_secs(5));
                }
            }
            // A server without the wake channel (older than 5.10.8): try again much later.
            Ok(r) if r.status().as_u16() == 404 => std::thread::sleep(Duration::from_secs(600)),
            _ => std::thread::sleep(Duration::from_secs(15)),
        }
    });
}

/// Run a script, stopping it (with its child processes) once `timeout_sec` has passed.
/// When `stream` is provided, partial stdout/stderr chunks are streamed every ~2.5s to `/command-chunk`.
fn execute_signed_script(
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
fn run_command_in_background(client: &Client, res_url: &str, token: &str, cmd_id: String, shell: String, script: String, timeout_sec: u64) {
    RUNNING_COMMANDS.fetch_add(1, Ordering::SeqCst);
    let client = client.clone();
    let res_url = res_url.to_string();
    let chunk_url = res_url.replace("/command-result", "/command-chunk");
    let token = token.to_string();
    std::thread::spawn(move || {
        let (code, stdout, stderr, ms) = execute_signed_script(&shell, &script, timeout_sec, Some((&client, &chunk_url, &token, &cmd_id)));
        collectors::rescan_updates();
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

/// Where the tray icon leaves its support requests: it runs as the signed-in user, who may not read the agent's token.
#[cfg(windows)]
const TRAY_REQUESTS: &str = r"C:\ProgramData\LAN-NOC-Agent\tray-requests";

/// The agent's folder is closed to users. In this one they may add files, but not list, read or change those of others.
#[cfg(windows)]
fn open_tray_folder() {
    let _ = fs::create_dir_all(TRAY_REQUESTS);
    let _ = Command::new("icacls")
        .args([TRAY_REQUESTS, "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-11:(RA,WD,S)"])
        .output();
}

/// Sends the support requests of the tray icon with the agent's token. Any user can write to that folder, or turn it into a
/// link to another one: only small files with the name the tray gives them are read and deleted.
#[cfg(windows)]
fn send_tray_requests(client: &Client, base: &str, token: &str) {
    let is_request = |name: &str| {
        name.strip_prefix("req-")
            .and_then(|n| n.strip_suffix(".json"))
            .map_or(false, |id| id.len() == 32 && id.bytes().all(|b| b.is_ascii_hexdigit()))
    };
    match fs::symlink_metadata(TRAY_REQUESTS) {
        Ok(m) if m.is_dir() && !m.file_type().is_symlink() => {}
        _ => return,
    }
    let entries = match fs::read_dir(TRAY_REQUESTS) {
        Ok(e) => e,
        Err(_) => return,
    };
    let url = format!("{base}/api/v56/rmm-agent/support-request");
    for ent in entries.flatten().filter(|e| is_request(&e.file_name().to_string_lossy())).take(5) {
        let path = ent.path();
        let small_file = fs::symlink_metadata(&path).map_or(false, |m| m.is_file() && m.len() <= 8192);
        let request = if small_file {
            fs::read_to_string(&path).ok().and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok())
        } else {
            None
        };
        if let Some(body) = request {
            match client.post(&url).bearer_auth(token).json(&body).send() {
                Ok(r) if !r.status().is_server_error() => {}
                _ => return, // the server is away: the request waits for the next round
            }
        }
        let _ = fs::remove_file(&path);
    }
}

/// The agent loop: telemetry, signed commands, updates. Returns when `stop` is set (service stop)
/// or after a signed uninstall.
fn run_agent(config: &std::path::Path, client: &Client, stop: &AtomicBool) {
    #[cfg(windows)]
    ensure_tray_icon_file();
    #[cfg(windows)]
    win_native::ensure_safeboot_network_registered();
    #[cfg(windows)]
    open_tray_folder();
    #[cfg(windows)]
    win_service::start_sas_listener();
    // The Tech Companion file bridge is NOT started here: the agent runs as LocalSystem / root, and the
    // bridge reads and writes any path, so any local user could have used it to act as SYSTEM / root.
    // Technicians run it as themselves with `lannoc-agent companion` (see companion.rs).
    #[cfg(unix)]
    {
        // Older versions left it readable for every user of the computer (macOS).
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(config, fs::Permissions::from_mode(0o600));
    }
    #[cfg(target_os = "macos")]
    renew_app_copy();
    let raw = fs::read_to_string(&config).expect("Failed to read agent config");
    let mut cfg: AgentConfig = serde_json::from_str(raw.trim_start_matches('\u{feff}')).expect("Invalid agent config JSON");
    // For the tray's "Request Remote Support": two computers may have the same name.
    #[cfg(windows)]
    let _ = Command::new("reg")
        .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "AgentId", "/t", "REG_SZ", "/d", &cfg.agent_id, "/f"])
        .output();
    let mut guard = ReplayGuard::new();
    let mut server_pool: Vec<String> = vec![cfg.server.trim_end_matches('/').to_string()];
    for u in &cfg.failover_urls {
        let cu = u.trim().trim_end_matches('/').to_string();
        if !cu.is_empty() && !server_pool.contains(&cu) {
            server_pool.push(cu);
        }
    }
    let mut active_idx: usize = 0;
    let mut consec_fail: u32 = 0;
    let mut ticks_on_standby: u32 = 0;
    start_wake_listener(client.clone(), cfg.agent_token.clone());

    while !stop.load(Ordering::SeqCst) {
        // Periodic failback check to Primary (index 0) when running on a Standby server
        if active_idx != 0 && ticks_on_standby >= 5 {
            let probe_url = format!("{}/api/health", server_pool[0]);
            if let Ok(r) = client.get(&probe_url).send() {
                if r.status().is_success() {
                    eprintln!("[lannoc-agent] Primary server {} recovered; failing back.", server_pool[0]);
                    active_idx = 0;
                    consec_fail = 0;
                    ticks_on_standby = 0;
                }
            }
        }
        let active_base = server_pool[active_idx].clone();
        if let Ok(mut b) = WAKE_BASE.lock() {
            *b = active_base.clone();
        }
        let tel_url = format!("{}/api/v56/rmm-agent/telemetry", active_base);
        let res_url = format!("{}/api/v56/rmm-agent/command-result", active_base);
        #[cfg(windows)]
        send_tray_requests(client, active_base.as_str(), &cfg.agent_token);
        let report = collectors::collect_telemetry();
        let mut report_json = serde_json::to_value(&report).unwrap_or_else(|_| serde_json::json!({}));
        if let Some(obj) = report_json.as_object_mut() {
            obj.insert("local_remote_exec".to_string(), serde_json::Value::Bool(cfg.allow_remote_exec));
            // The address this endpoint uses towards the server, so the IP shown in RMM follows DHCP changes.
            if let Some(ip) = primary_ip_towards(&active_base) {
                obj.insert("ip".to_string(), serde_json::Value::String(ip));
            }
        }
        let mut delivered = false;
        if let Ok(resp) = client
            .post(&tel_url)
            .bearer_auth(&cfg.agent_token)
            .json(&report_json)
            .send()
        {
            if let Ok(parsed) = resp.json::<TelemetryResponse>() {
                delivered = true;
                consec_fail = 0;
                if active_idx != 0 {
                    ticks_on_standby = ticks_on_standby.saturating_add(1);
                }
                if parsed.ok {
                    // TOFU-pin server Ed25519 public key on first check-in if not already pinned.
                    if cfg.server_ed25519_pubkey.is_empty() && parsed.ed25519_pubkey.len() == 64 {
                        cfg.server_ed25519_pubkey = parsed.ed25519_pubkey.clone();
                        if let Ok(txt) = serde_json::to_string_pretty(&cfg) {
                            let _ = write_config(config, &txt);
                        }
                    }
                    if let Some(ref dc) = parsed.disk_config {
                        collectors::set_disk_config(dc.clone());
                    }
                    reconcile_decoy_ports(&client, &active_base, &cfg.agent_token, &parsed.decoy_ports);
                    #[cfg(windows)]
                    {
                        update_windows_tray_status("online");
                        if let Some(ref tray) = parsed.windows_tray {
                            sync_windows_tray_registry(tray);
                        }
                        if let Some(ref wpol) = parsed.windows_policy {
                            sync_windows_uninstall_pin(wpol);
                        }
                    }
                    if let Some(uninst) = parsed.uninstall {
                        match guard.verify_uninstall(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &uninst) {
                            Ok(()) => {
                                eprintln!("[lannoc-agent] Verified signed uninstall directive; removing agent.");
                                spawn_signed_self_uninstall();
                                // A clean return: as a service this reports "stopped", so Windows does not
                                // restart the agent while the uninstaller removes it.
                                return;
                            }
                            Err(e) => eprintln!("[lannoc-agent] Rejected signed uninstall directive: {e}"),
                        }
                    }
                    if parsed.update.is_some() && RUNNING_COMMANDS.load(Ordering::SeqCst) > 0 {
                        eprintln!("[lannoc-agent] Update postponed: a command is still running.");
                    } else if let Some(upd) = parsed.update {
                        match guard.verify_update(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &upd) {
                            Ok(()) => {
                                match apply_signed_self_update(&client, &upd.payload.download_url, &upd.payload.sha256) {
                                    Ok(true) => {
                                        eprintln!("[lannoc-agent] Updated to v{}; exiting for service restart.", upd.payload.version);
                                        spawn_restart_after_update();
                                        std::process::exit(0);
                                    }
                                    Ok(false) => eprintln!("[lannoc-agent] Already running the v{} build; nothing to update.", upd.payload.version),
                                    Err(e) => eprintln!("[lannoc-agent] Self-update to v{} failed: {e}", upd.payload.version),
                                }
                            }
                            Err(e) => eprintln!("[lannoc-agent] Update signature verification failed: {e}"),
                        }
                    }
                }
                if parsed.ok && !parsed.report_now.is_empty() {
                    run_builtin_scans(&parsed.report_now);
                }
                if parsed.ok && cfg.allow_remote_exec {
                    for env in parsed.commands {
                        match guard.verify_and_record(&cfg.signing_key, &cfg.server_ed25519_pubkey, &cfg.agent_id, &env) {
                            Ok(()) => run_command_in_background(
                                &client,
                                &res_url,
                                &cfg.agent_token,
                                env.payload.cmd_id.clone(),
                                env.payload.shell.clone(),
                                env.payload.script.clone(),
                                env.payload.timeout_sec,
                            ),
                            Err(err) => {
                                let _ = client
                                    .post(&res_url)
                                    .bearer_auth(&cfg.agent_token)
                                    .json(&serde_json::json!({
                                        "cmd_id": env.payload.cmd_id,
                                        "exit_code": -2,
                                        "stdout": "",
                                        "stderr": format!("Zero-Trust verification rejected: {err}"),
                                        "duration_ms": 0,
                                    }))
                                    .send();
                            }
                        }
                    }
                }
            }
        }
        if !delivered {
            consec_fail = consec_fail.saturating_add(1);
            #[cfg(windows)]
            update_windows_tray_status(if consec_fail >= 3 { "offline" } else { "degraded" });
            if server_pool.len() > 1 && consec_fail >= 3 {
                active_idx = (active_idx + 1) % server_pool.len();
                consec_fail = 0;
                ticks_on_standby = 0;
                eprintln!("[lannoc-agent] Failover -> switching active server to {}", server_pool[active_idx]);
            }
        }
        // Sleep in short steps so a service stop, or a wake from the server, is handled at once.
        let until = Instant::now() + Duration::from_secs(cfg.poll_interval_sec.max(10));
        while Instant::now() < until && !stop.load(Ordering::SeqCst) {
            if WAKE_NOW.swap(false, Ordering::SeqCst) {
                break;
            }
            std::thread::sleep(Duration::from_millis(250));
        }
    }
    if let Ok(mut b) = WAKE_BASE.lock() {
        b.clear();
    }
}

static NEVER_STOP: AtomicBool = AtomicBool::new(false);

#[cfg(windows)]
fn run_agent_as_service(config: &std::path::Path, stop: &AtomicBool) {
    load_pin_from_config(config);
    let client = build_http_client();
    run_agent(config, &client, stop);
}

fn main() {
    let cli = Cli::parse();
    match &cli.cmd {
        Commands::Enroll { pin_sha256, .. } => tls_pin::set_pin(pin_sha256),
        Commands::Run { config } => load_pin_from_config(config),
        Commands::RdHelper { pin_sha256, .. } if !pin_sha256.is_empty() => tls_pin::set_pin(pin_sha256),
        // Helpers (file manager, remote desktop) are started by scripts or in another session: read the pin
        // from the agent's usual config file.
        _ => {
            if let Some(p) = usual_config() {
                load_pin_from_config(p);
            }
        }
    }
    let client = build_http_client();

    match cli.cmd {
        Commands::Enroll {
            server,
            token,
            config,
            pin_sha256,
            allow_remote_exec,
            failover_urls,
        } => {
            let url = format!("{}/api/v56/rmm-agent/register", server.trim_end_matches('/'));
            let rep = collectors::collect_telemetry();
            let body = serde_json::json!({
                "enroll_token": token,
                "hostname": rep.hostname,
                "os": rep.os,
                "os_version": rep.os_version,
                "arch": rep.arch,
                "agent_version": rep.agent_version,
                "serial": rep.serial_number,
                "manufacturer": rep.manufacturer,
                "model": rep.model,
                "form_factor": rep.form_factor,
                "allow_remote_exec": allow_remote_exec,
            });
            let resp: EnrollResponse = client
                .post(&url)
                .json(&body)
                .send()
                .expect("Failed to contact LAN NOC server")
                .json()
                .expect("Invalid JSON from LAN NOC server");
            if !resp.ok {
                eprintln!("Enrollment failed: {}", resp.error.unwrap_or_default());
                std::process::exit(1);
            }
            let parsed_failovers: Vec<String> = failover_urls
                .split(',')
                .map(|s| s.trim().trim_end_matches('/').to_string())
                .filter(|s| s.starts_with("http://") || s.starts_with("https://"))
                .collect();
            let cfg = AgentConfig {
                server: server.trim_end_matches('/').to_string(),
                failover_urls: parsed_failovers,
                agent_id: resp.agent_id.expect("missing agent_id"),
                agent_token: resp.agent_token.expect("missing agent_token"),
                signing_key: resp.signing_key.expect("missing signing_key"),
                server_ed25519_pubkey: resp.ed25519_pubkey.unwrap_or_default(),
                pin_sha256,
                allow_remote_exec,
                poll_interval_sec: resp.poll_interval_sec.unwrap_or(30),
            };
            if let Some(parent) = config.parent() {
                let _ = fs::create_dir_all(parent);
            }
            write_config(&config, &serde_json::to_string_pretty(&cfg).unwrap())
                .expect("Failed to write config.json");
            println!("Enrolled successfully as {} (remote_exec={})", cfg.agent_id, cfg.allow_remote_exec);
        }
        Commands::Run { config } => {
            #[cfg(windows)]
            {
                // Started by the Service Control Manager: run as the LANNOCAgent service until stopped.
                if win_service::run_as_service_if_started_by_scm(&config, run_agent_as_service) {
                    return;
                }
                // Foreground (scheduled task or console): one agent loop at a time.
                let _lock = match win_service::SingleInstance::acquire(Some(Duration::from_secs(90)), None) {
                    Some(l) => l,
                    None => {
                        eprintln!("[lannoc-agent] Another agent copy is running (service: {}); exiting.", win_service::service_is_running());
                        return;
                    }
                };
                if win_service::migrate_from_scheduled_task(&config) {
                    std::process::exit(0);
                }
                run_agent(&config, &client, &NEVER_STOP);
            }
            #[cfg(not(windows))]
            run_agent(&config, &client, &NEVER_STOP);
        }
        Commands::Tray => {
            #[cfg(windows)]
            run_windows_tray_helper();
        }
        Commands::Companion { port, allow_origin } => {
            if let Some(who) = companion::privileged_account() {
                eprintln!(
                    "[lannoc-companion] refusing to run as {who}: the Tech Companion reads and writes files with the \
                     rights of the account it runs as. Start it as the signed-in technician instead."
                );
                std::process::exit(1);
            }
            companion::pin_origins(&allow_origin);
            companion::run_companion_server(port, "companion");
        }
        Commands::RdHelper {
            server,
            token,
            session_id,
            operator,
            reason,
            require_consent,
            probe_file,
            ..
        } => {
            #[cfg(target_os = "macos")]
            {
                let _ = probe_file;
                mac_rd::run_rd_helper(&server, &token, &session_id, &operator, &reason, require_consent);
            }
            #[cfg(not(target_os = "macos"))]
            win_rd::run_rd_helper(&server, &token, &session_id, &operator, &reason, require_consent, probe_file.as_deref());
        }
        Commands::MacPermCheck => mac_rd::print_permission_check(),
        Commands::FsHelper { server, token, session_id } => {
            let (server, token) = if token.is_empty() {
                match server_and_token() {
                    Some(found) => found,
                    None => {
                        eprintln!("[lannoc-agent] fs-helper: no readable agent config with a server and a token");
                        std::process::exit(1);
                    }
                }
            } else {
                (server, token)
            };
            fs_helper::run_fs_helper(&server, &token, &session_id);
        }
        Commands::RdSpawn {
            server,
            token,
            session_id,
            operator,
            reason,
            require_consent,
            no_hop,
            probe_file,
        } => {
            let mut consent_flag = if require_consent { " --require-consent" } else { "" }.to_string();
            if let Some(pf) = probe_file.as_deref() {
                consent_flag.push_str(&format!(" --probe-file \"{}\"", pf.replace('"', "")));
            }
            let common = format!(
                "--server \"{}\" --token \"{}\" --session-id {} --operator \"{}\" --reason \"{}\"{}",
                server.replace('"', ""),
                token.replace('"', ""),
                session_id.replace('"', ""),
                operator.replace('"', ""),
                reason.replace('"', ""),
                consent_flag
            );
            let tail = format!("rd-helper {common}");
            let hop = format!("rd-spawn {common} --no-hop");
            match win_rd::spawn_rd_helper_in_active_session(&tail, if no_hop { None } else { Some(&hop) }) {
                Ok(sess_id) => println!("Spawned SYSTEM rd-helper in active session {sess_id}"),
                Err(e) => {
                    eprintln!("rd-spawn failed: {e}");
                    std::process::exit(1);
                }
            }
        }
    }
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

#[cfg(test)]
mod cli_inventory_tests {
    use super::Cli;
    use clap::CommandFactory;

    fn clean(s: &str) -> String {
        s.split_whitespace().collect::<Vec<_>>().join(" ")
    }

    #[test]
    fn cli_inventory_matches_snapshot() {
        let root = Cli::command();
        let mut lines = Vec::new();
        let root_about = root.get_about().map(|s| clean(&s.to_string())).unwrap_or_default();
        lines.push(format!("{} | {}", root.get_name(), root_about));
        for sub in root.get_subcommands() {
            let s_about = sub.get_about().map(|s| clean(&s.to_string())).unwrap_or_default();
            lines.push(format!("{} | hidden={} | {}", sub.get_name(), sub.is_hide_set(), s_about));
            for arg in sub.get_arguments() {
                let Some(long) = arg.get_long() else { continue };
                if long == "help" || long == "version" {
                    continue;
                }
                let help = arg.get_help().map(|s| clean(&s.to_string())).unwrap_or_default();
                if help.is_empty() {
                    lines.push(format!("  --{} | hidden={} |", long, arg.is_hide_set()));
                } else {
                    lines.push(format!("  --{} | hidden={} | {}", long, arg.is_hide_set(), help));
                }
            }
        }
        let actual = format!("{}\n", lines.join("\n"));
        let expected = include_str!("../cli_inventory.txt").replace("\r\n", "\n");
        assert_eq!(actual, expected, "CLI changed: update agent-rust/cli_inventory.txt if intentional");
    }
}

/// Local source address the OS picks to reach `base` (e.g. "https://noc.lan:8765"). A UDP "connect" sends
/// nothing; it only asks the routing table which interface and address would be used.
fn primary_ip_towards(base: &str) -> Option<String> {
    use std::net::{ToSocketAddrs, UdpSocket};
    let rest = base.split("://").nth(1).unwrap_or(base);
    let host_port = rest.split('/').next().unwrap_or(rest);
    let target = if host_port.starts_with('[') || host_port.rsplit_once(':').map(|(_, p)| p.parse::<u16>().is_ok()).unwrap_or(false) {
        host_port.to_string()
    } else {
        format!("{}:80", host_port)
    };
    let addr = target.to_socket_addrs().ok()?.next()?;
    let bind = if addr.is_ipv4() { "0.0.0.0:0" } else { "[::]:0" };
    let sock = UdpSocket::bind(bind).ok()?;
    sock.connect(addr).ok()?;
    let ip = sock.local_addr().ok()?.ip();
    if ip.is_unspecified() || ip.is_loopback() { None } else { Some(ip.to_string()) }
}
