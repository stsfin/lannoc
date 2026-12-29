//! Windows System Tray icon, status dot, self-service menu, reboot snooze prompt, and registry policy sync.

use crate::agent::config::{WindowsPolicyConfig, WindowsTrayConfig};
use crate::security::sha256_hex;
use reqwest::blocking::Client;
use std::fs;
use std::process::Command;

/// The LAN NOC logo for the tray icon, built into the Windows agent so the icon does not depend on the
/// installer downloading it from the server (a server without the file left the Windows shield icon).
const TRAY_ICON_ICO: &[u8] = include_bytes!("../../../lannoc-agent.ico");

/// Where the tray icon leaves its support requests: it runs as the signed-in user, who may not read the agent's token.
const TRAY_REQUESTS: &str = r"C:\ProgramData\LAN-NOC-Agent\tray-requests";

pub fn ensure_tray_icon_file() {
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

const UNINSTALLER: &str = r"C:\Program Files\LAN-NOC-Agent\Uninstall-LanNocAgent.ps1";
/// In the data folder, which only SYSTEM and administrators can open. Up to 6.0.1 the hash was in the registry, where every
/// user of the PC could read it and try all short PINs.
const PIN_FILE: &str = r"C:\ProgramData\LAN-NOC-Agent\uninstall-pin.txt";
const OLD_PIN_LOOKUP: &str =
    "$expectedHash = (Get-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -EA SilentlyContinue).UninstallPinHash";
/// The same lines as _UNINSTALL_PIN_LOOKUP in modules/rmm/z9_rmm_installers.py.
const PIN_LOOKUP: &str = r#"if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""; exit }
$expectedHash = "$(Get-Content -LiteralPath 'C:\ProgramData\LAN-NOC-Agent\uninstall-pin.txt' -Raw -EA SilentlyContinue)".Trim()
if (-not $expectedHash) { $expectedHash = (Get-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -EA SilentlyContinue).UninstallPinHash }"#;

/// The uninstaller, reading the PIN from the file. None when it is not the one that Z9 installed.
fn uninstaller_with_pin_file(script: &str) -> Option<String> {
    if script.contains("uninstall-pin.txt") {
        return Some(script.to_string());
    }
    script.contains(OLD_PIN_LOOKUP).then(|| script.replace(OLD_PIN_LOOKUP, PIN_LOOKUP))
}

/// Closes the file to users before the hash goes into it.
fn write_pin_file(hash: &str) -> std::io::Result<()> {
    if fs::read_to_string(PIN_FILE).map_or(false, |now| now == hash) {
        return Ok(());
    }
    fs::write(PIN_FILE, "")?;
    let closed = Command::new("icacls")
        .args([PIN_FILE, "/inheritance:r", "/grant:r", "*S-1-5-18:F", "*S-1-5-32-544:F"])
        .output()?;
    if !closed.status.success() {
        return Err(std::io::Error::other(String::from_utf8_lossy(&closed.stderr).trim().to_string()));
    }
    fs::write(PIN_FILE, hash)
}

/// Puts the hash where only administrators can read it. False when the uninstaller on this PC would not find it there.
fn keep_pin_in_file(hash: &str) -> bool {
    let Ok(script) = fs::read_to_string(UNINSTALLER) else { return false };
    let Some(wanted) = uninstaller_with_pin_file(&script) else { return false };
    let done = write_pin_file(hash).and_then(|_| {
        if wanted == script {
            return Ok(());
        }
        let part = format!("{UNINSTALLER}.new");
        fs::write(&part, &wanted)?;
        fs::rename(&part, UNINSTALLER)
    });
    if let Err(e) = &done {
        eprintln!("[lannoc-agent] the uninstall PIN stays in the registry: {e}");
    }
    done.is_ok()
}

pub fn sync_windows_uninstall_pin(pol: &WindowsPolicyConfig) {
    let hash = &pol.uninstall_pin_sha256;
    if hash.len() != 64 {
        let _ = fs::remove_file(PIN_FILE);
    }
    if hash.len() == 64 && !keep_pin_in_file(hash) {
        let _ = Command::new("reg")
            .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "UninstallPinHash", "/t", "REG_SZ", "/d", &pol.uninstall_pin_sha256, "/f"])
            .output();
    } else {
        let _ = Command::new("reg")
            .args(["delete", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "UninstallPinHash", "/f"])
            .output();
    }
}

pub fn sync_windows_tray_registry(tray: &WindowsTrayConfig) {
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

const RUN_KEY: &str = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run";
const RUN_VALUE: &str = "LANNOCAgentTray";

/// What starts the tray at sign-in, without a window. This is a console program: started directly, Windows 11 and
/// Server 2025 open Windows Terminal for it.
fn tray_start_command(exe: &str) -> String {
    format!("conhost.exe --headless \"{exe}\" tray")
}

/// The setup program up to 5.40.0 and older installers started the tray directly, and an update replaces only the program.
/// `found` is what `reg query` prints. An entry that somebody removed or changed to something else stays as it is.
fn starts_tray_with_a_window(found: &str) -> bool {
    let line = found.lines().find(|l| l.contains(RUN_VALUE)).unwrap_or("").to_ascii_lowercase();
    line.contains("lannoc-agent.exe") && line.trim_end().ends_with(" tray") && !line.contains("--headless")
}

/// Corrects the entry of an existing installation. The window goes away at the next sign-in.
pub fn hide_tray_window_at_sign_in() {
    let Ok(found) = Command::new("reg").args(["query", RUN_KEY, "/v", RUN_VALUE]).output() else { return };
    if !starts_tray_with_a_window(&String::from_utf8_lossy(&found.stdout)) {
        return;
    }
    let Ok(exe) = std::env::current_exe() else { return };
    match Command::new("reg").args(["add", RUN_KEY, "/v", RUN_VALUE, "/t", "REG_SZ", "/d", &tray_start_command(&exe.to_string_lossy()), "/f"]).output() {
        Ok(o) if o.status.success() => println!("[lannoc-agent] the tray icon starts without a console window from the next sign-in on"),
        Ok(o) => eprintln!("[lannoc-agent] the start of the tray icon could not be changed: {}", String::from_utf8_lossy(&o.stderr).trim()),
        Err(e) => eprintln!("[lannoc-agent] the start of the tray icon could not be changed: {e}"),
    }
}

pub fn update_windows_tray_status(status: &str) {
    let _ = Command::new("reg")
        .args(["add", r"HKLM\SOFTWARE\LAN-NOC\Agent", "/v", "AgentStatus", "/t", "REG_SZ", "/d", status, "/f"])
        .output();
}

/// The agent's folder is closed to users. In this one they may add files, but not list, read or change those of others.
pub fn open_tray_folder() {
    let _ = fs::create_dir_all(TRAY_REQUESTS);
    let _ = Command::new("icacls")
        .args([TRAY_REQUESTS, "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-11:(RA,WD,S)"])
        .output();
}

/// Sends the support requests of the tray icon with the agent's token. Any user can write to that folder, or turn it into a
/// link to another one: only small files with the name the tray gives them are read and deleted.
pub fn send_tray_requests(client: &Client, base: &str, token: &str) {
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

pub fn run_windows_tray_helper() {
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
    # Workstation Reboot Deferral / Snooze Prompt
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
# End-User Self-Service Tray Menu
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
# White-Label Themeable Branded Popup on Left-Click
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
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    // Not waited for: a console window that Windows opened for this program stays until the program ends.
    let _ = Command::new("powershell")
        .args(["-NoProfile", "-WindowStyle", "Hidden", "-Command", ps])
        .creation_flags(CREATE_NO_WINDOW)
        .spawn();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_direct_start_of_the_tray_is_corrected() {
        let line = |value: &str| format!("\r\n{RUN_KEY}\r\n    {RUN_VALUE}    REG_SZ    {value}\r\n\r\n");
        let exe = r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.exe";
        assert!(starts_tray_with_a_window(&line(&format!("\"{exe}\" tray"))));
        assert!(!starts_tray_with_a_window(&line(&tray_start_command(exe))));
        assert!(!starts_tray_with_a_window(&line(r"C:\Tools\other.exe tray")));
        assert!(!starts_tray_with_a_window(""));
    }

    #[test]
    fn an_older_uninstaller_learns_where_the_pin_is() {
        let old = format!("\u{feff}param([switch]$ForceSigned)\r\n{OLD_PIN_LOOKUP}\r\nif ($expectedHash) {{ }}\r\n");
        let new = uninstaller_with_pin_file(&old).unwrap();
        assert!(new.starts_with("\u{feff}param(") && new.contains(PIN_LOOKUP) && new.contains(PIN_FILE));
        assert_eq!(uninstaller_with_pin_file(&new).unwrap(), new); // the next report changes nothing
        assert!(uninstaller_with_pin_file("Write-Host 'of somebody else'").is_none());
    }

    #[test]
    fn the_registry_keeps_the_quotes_of_the_command() {
        let key = format!(r"HKCU\Software\Z9-test-{}", std::process::id());
        let want = tray_start_command(r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.exe");
        assert!(Command::new("reg").args(["add", &key, "/v", RUN_VALUE, "/t", "REG_SZ", "/d", &want, "/f"]).output().unwrap().status.success());
        let found = Command::new("reg").args(["query", &key, "/v", RUN_VALUE]).output().unwrap();
        let _ = Command::new("reg").args(["delete", &key, "/f"]).output();
        assert!(String::from_utf8_lossy(&found.stdout).contains(&want));
    }
}
