//! Windows Live Support Chat popup window spawned on demand during a Remote Desktop session.
#![cfg(windows)]

use base64::Engine as _;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::thread;

use super::ffi::system32_exe;

static RD_CHAT_SPAWNED: AtomicBool = AtomicBool::new(false);
static RD_CHAT_PID: AtomicU32 = AtomicU32::new(0);

/// The session goes on with another user: this one gets no more of its messages.
pub(super) fn close_win_chat_popup() {
    use std::os::windows::process::CommandExt;
    let pid = RD_CHAT_PID.swap(0, Ordering::SeqCst);
    if pid != 0 {
        let _ = std::process::Command::new(system32_exe("taskkill.exe"))
            .args(["/F", "/PID", &pid.to_string()])
            .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
            .output();
    }
}

pub(super) fn ensure_win_chat_popup(chat_url: &str, auth_hdr: &str, sid: &str) {
    if RD_CHAT_SPAWNED.swap(true, Ordering::SeqCst) {
        return;
    }
    let u_esc = chat_url.replace('\'', "''");
    let a_esc = auth_hdr.replace('\'', "''");
    let s_esc = sid.replace('\'', "''");
    let ps = format!(
        r#"try {{ [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 }} catch {{}}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
# Own taskbar identity: without it Windows groups the window under powershell.exe and shows the PowerShell icon.
try {{
    Add-Type -Namespace Z9Chat -Name Shell -MemberDefinition '[System.Runtime.InteropServices.DllImport("shell32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)] public static extern int SetCurrentProcessExplicitAppUserModelID(string appId);'
    [void][Z9Chat.Shell]::SetCurrentProcessExplicitAppUserModelID('Z9ControlCenter.LiveSupportChat')
}} catch {{}}
$chatUrl = '{u_esc}'
$authHdr = '{a_esc}'
$sid = '{s_esc}'
$script:lastSeq = 0
$script:userLabel = $env:USERNAME
try {{
    $cu = (Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue).UserName
    if ($cu) {{ $script:userLabel = ($cu -split '\\')[-1] }}
}} catch {{}}
$f = New-Object System.Windows.Forms.Form
$f.Text = 'Z9 Control Center - Live Support Chat'
$sendLabel = 'Send'
try {{
    if ($env:Z9_RD_UI_B64) {{
        $uiObj = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:Z9_RD_UI_B64)) | ConvertFrom-Json
        if ($uiObj.chat_title) {{ $f.Text = [string]$uiObj.chat_title }}
        if ($uiObj.chat_send) {{ $sendLabel = [string]$uiObj.chat_send }}
    }}
}} catch {{}}
$icoPath = 'C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico'
try {{ $reg = Get-ItemProperty 'HKLM:\SOFTWARE\LAN-NOC\Agent' -ErrorAction Stop; if ($reg.IconPath) {{ $icoPath = $reg.IconPath }} }} catch {{}}
try {{ if (Test-Path $icoPath) {{ $f.Icon = New-Object System.Drawing.Icon($icoPath) }} }} catch {{}}
$f.Size = New-Object System.Drawing.Size(348, 390)
$f.FormBorderStyle = 'FixedToolWindow'
$f.StartPosition = 'Manual'
$f.TopMost = $true
$f.BackColor = [System.Drawing.Color]::FromArgb(15, 23, 42)
$f.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$f.Location = New-Object System.Drawing.Point(($wa.Right - 362), ($wa.Bottom - 404))
$log = New-Object System.Windows.Forms.TextBox
$log.Multiline = $true; $log.ReadOnly = $true; $log.ScrollBars = 'Vertical'
$log.BackColor = [System.Drawing.Color]::FromArgb(30, 41, 59)
$log.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$log.Font = New-Object System.Drawing.Font('Segoe UI', 9.5)
$log.Location = New-Object System.Drawing.Point(10, 10); $log.Size = New-Object System.Drawing.Size(312, 286)
$inp = New-Object System.Windows.Forms.TextBox
$inp.BackColor = [System.Drawing.Color]::FromArgb(30, 41, 59)
$inp.ForeColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$inp.Location = New-Object System.Drawing.Point(10, 306); $inp.Size = New-Object System.Drawing.Size(216, 26)
$btn = New-Object System.Windows.Forms.Button
$btn.Text = $sendLabel; $btn.FlatStyle = 'Flat'
$btn.BackColor = [System.Drawing.Color]::FromArgb(56, 189, 248)
$btn.ForeColor = [System.Drawing.Color]::FromArgb(15, 23, 42)
$btn.Location = New-Object System.Drawing.Point(232, 305); $btn.Size = New-Object System.Drawing.Size(90, 26)
$f.Controls.AddRange(@($log, $inp, $btn))
$pollMsgs = {{
    try {{
        $res = Invoke-RestMethod -Uri "$($chatUrl)?session_id=$($sid)&since=$($script:lastSeq)" -Headers @{{ Authorization=$authHdr }} -TimeoutSec 5
        if ($res.stop) {{ $tm.Stop(); $f.Close(); return }}
        foreach ($m in @($res.messages)) {{
            $who = if ($m.sender -eq 'tech') {{ "[IT] $($m.author)" }} else {{ "$($m.author)" }}
            $log.AppendText("$who`: $($m.text)`r`n")
            if ([int]$m.seq -gt $script:lastSeq) {{ $script:lastSeq = [int]$m.seq }}
        }}
    }} catch {{}}
}}
$sendMsg = {{
    $txt = $inp.Text.Trim()
    if (-not $txt) {{ return }}
    $inp.Text = ''
    try {{
        $b = [System.Text.Encoding]::UTF8.GetBytes((@{{ session_id=$sid; author=$script:userLabel; text=$txt }} | ConvertTo-Json -Compress))
        Invoke-RestMethod -Uri $chatUrl -Method Post -Headers @{{ Authorization=$authHdr }} -ContentType 'application/json; charset=utf-8' -Body $b -TimeoutSec 8 | Out-Null
        & $pollMsgs
    }} catch {{
        # Not sent: it is still there to try again.
        if (-not $inp.Text) {{ $inp.Text = $txt; $inp.SelectionStart = $txt.Length }}
        [System.Media.SystemSounds]::Exclamation.Play()
    }}
}}
$btn.Add_Click($sendMsg)
$inp.Add_KeyDown({{ if ($_.KeyCode -eq 'Enter') {{ $_.SuppressKeyPress = $true; & $sendMsg }} }})
$tm = New-Object System.Windows.Forms.Timer; $tm.Interval = 1500
$tm.Add_Tick($pollMsgs)
$f.Add_Shown({{ & $pollMsgs; $f.Activate(); $inp.Focus() }})
$tm.Start()
[void]$f.ShowDialog()
$tm.Stop()
"#
    );
    // UTF-16LE Base64 for -EncodedCommand (immune to Windows CreateProcess quoting quirks).
    // Must use CREATE_NO_WINDOW (0x0800_0000), NOT DETACHED_PROCESS (0x0000_0008): combining
    // DETACHED_PROCESS with powershell.exe -WindowStyle Hidden causes ShowDialog() to exit silently.
    let utf16_bytes: Vec<u8> = ps.encode_utf16().flat_map(|u| u.to_le_bytes()).collect();
    let encoded = base64::engine::general_purpose::STANDARD.encode(&utf16_bytes);
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let ps_exe = system32_exe(r"WindowsPowerShell\v1.0\powershell.exe");
    match std::process::Command::new(&ps_exe)
        .args(["-NoProfile", "-STA", "-WindowStyle", "Hidden", "-EncodedCommand", &encoded])
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
    {
        Ok(mut child) => {
            RD_CHAT_PID.store(child.id(), Ordering::SeqCst);
            // Reset RD_CHAT_SPAWNED when the user closes the chat window so a subsequent
            // technician message can reopen it cleanly.
            let _ = thread::spawn(move || {
                let _ = child.wait();
                RD_CHAT_PID.store(0, Ordering::SeqCst);
                RD_CHAT_SPAWNED.store(false, Ordering::SeqCst);
            });
        }
        Err(_) => {
            RD_CHAT_SPAWNED.store(false, Ordering::SeqCst);
        }
    }
}
