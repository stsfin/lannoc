//! Signed self-uninstall helpers for Linux, macOS, and Windows.

use std::process::Command;

#[cfg(unix)]
const UNIX_SELF_UNINSTALL_SH: &str = r#"( trap '' HUP; sleep 2
  [ -x /usr/local/bin/lannoc-agent ] && /usr/local/bin/lannoc-agent leave-mirror 2>/dev/null
  if [ "$(uname -s)" = Darwin ]; then
    tccutil reset Accessibility com.stsfin.lannoc-agent 2>/dev/null || true
    tccutil reset ScreenCapture com.stsfin.lannoc-agent 2>/dev/null || true
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /Library/LaunchDaemons/io.lannoc.rmm-agent.plist
    [ -e "/Library/Application Support/LAN-NOC/apple-cache-is-ours" ] && AssetCacheManagerUtil flushCache 2>/dev/null && AssetCacheManagerUtil deactivate 2>/dev/null
    rm -rf "/Library/Application Support/LAN-NOC" /Library/Caches/z9-update-cache
    launchctl bootout system/io.lannoc.rmm-agent 2>/dev/null || true
  else
    systemctl disable lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
    [ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable 2>/dev/null
    crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l 2>/dev/null | grep -v lannoc-agent.py | crontab - 2>/dev/null)
    rm -f /etc/systemd/system/lannoc-agent.service /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py
    rm -f /etc/apt/apt.conf.d/90z9-update-cache /usr/local/lib/z9-update-cache
    rm -rf /etc/lannoc-agent /etc/lannoc-rmm /var/lib/lannoc-agent /var/cache/z9-update-cache
    systemctl daemon-reload 2>/dev/null || true
    pkill -f 'lannoc-agent[.]py run' 2>/dev/null
    systemctl stop lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
  fi
) </dev/null >/dev/null 2>&1 &
echo 'LAN NOC agent uninstall scheduled.'"#;

pub fn spawn_signed_self_uninstall() {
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
