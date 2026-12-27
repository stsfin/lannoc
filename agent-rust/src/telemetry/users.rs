//! Local human user account & active sign-in enumeration across Windows, Linux, and macOS.

use super::UserAccountInfo;

fn is_service_account(name: &str) -> bool {
    let n = name.trim();
    if n.is_empty() || n.ends_with('$') {
        return true;
    }
    let low = n.to_ascii_lowercase();
    if matches!(
        low.as_str(),
        "defaultaccount"
            | "wdagutilityaccount"
            | "wsiaccount"
            | "system"
            | "local service"
            | "network service"
            | "anonymous logon"
            | "iusr"
            | "iwam"
            | "aspnet"
            | "sqldebugger"
            | "sshd"
            | "inteltelemetryagent"
            | "defaultapppool"
            | "iis_iusrs"
            | "nobody"
            | "daemon"
    ) {
        return true;
    }
    for pfx in [
        "dwm-",
        "umfd-",
        "iusr_",
        "iwam_",
        "nt authority\\",
        "nt service\\",
        "font driver host\\",
        "window manager\\",
        "healthmailbox",
        "sm_",
        "mssql",
        "sql",
        "sshd_",
        "__vmware",
        "inteltelemetry",
    ] {
        if low.starts_with(pfx) {
            return true;
        }
    }
    false
}

pub(super) fn collect_users() -> (Vec<String>, Vec<UserAccountInfo>) {
    #[cfg(target_os = "windows")]
    {
        // Native Win32 NetUserEnum + WTSQuerySessionInformationW (zero PowerShell, native UTF-16 -> UTF-8).
        if let Some((signed_vals, raw_accts)) = crate::win_native::collect_users_native() {
            let mut accounts: Vec<UserAccountInfo> = Vec::new();
            let mut seen = std::collections::HashSet::new();
            let mut signed_set = std::collections::HashSet::new();
            for s in &signed_vals {
                let n = s.trim();
                if !is_service_account(n) {
                    signed_set.insert(n.to_ascii_lowercase());
                }
            }
            for (raw_name, disabled) in raw_accts {
                let name = raw_name.trim().to_string();
                if is_service_account(&name) || !seen.insert(name.to_ascii_lowercase()) {
                    continue;
                }
                let signed_in = signed_set.contains(&name.to_ascii_lowercase());
                accounts.push(UserAccountInfo { name, disabled, signed_in });
            }
            for s in &signed_vals {
                let name = s.trim().to_string();
                if !is_service_account(&name) && seen.insert(name.to_ascii_lowercase()) {
                    accounts.push(UserAccountInfo { name, disabled: false, signed_in: true });
                }
            }
            accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.to_ascii_lowercase().cmp(&b.name.to_ascii_lowercase())));
            accounts.truncate(24);
            let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
            return (names, accounts);
        }
        let ps = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;\
                  $signed=@();\
                  $cs=(Get-CimInstance Win32_ComputerSystem -EA SilentlyContinue).UserName;\
                  if($cs){$signed+=($cs -split '\\\\')[-1]};\
                  try{foreach($l in (quser 2>$null)){if($l -match '^\\s*>?(\\S+)\\s+.*Active'){$signed+=$Matches[1]}}}catch{};\
                  $accts=@(Get-CimInstance Win32_UserAccount -Filter 'LocalAccount=True' -EA SilentlyContinue|ForEach-Object{\
                    [PSCustomObject]@{name=[string]$_.Name;disabled=[bool]$_.Disabled}\
                  });\
                  [PSCustomObject]@{signed=$signed;accounts=$accts}|ConvertTo-Json -Compress -Depth 3";
        let out = super::run_capture("powershell", &["-NoProfile", "-Command", ps]);
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(out.trim()) {
            let mut signed_set = std::collections::HashSet::new();
            let signed_vals: Vec<&str> = match v.get("signed") {
                Some(serde_json::Value::Array(arr)) => arr.iter().filter_map(|x| x.as_str()).collect(),
                Some(serde_json::Value::String(s)) => vec![s.as_str()],
                _ => Vec::new(),
            };
            for s in &signed_vals {
                let n = s.trim();
                if !is_service_account(n) {
                    signed_set.insert(n.to_ascii_lowercase());
                }
            }
            let acct_vals: Vec<&serde_json::Value> = match v.get("accounts") {
                Some(serde_json::Value::Array(arr)) => arr.iter().collect(),
                Some(obj @ serde_json::Value::Object(_)) => vec![obj],
                _ => Vec::new(),
            };
            for a in acct_vals {
                let name = a.get("name").and_then(|x| x.as_str()).unwrap_or("").trim().to_string();
                if is_service_account(&name) || !seen.insert(name.to_ascii_lowercase()) {
                    continue;
                }
                let disabled = a.get("disabled").and_then(|x| x.as_bool()).unwrap_or(false);
                let signed_in = signed_set.contains(&name.to_ascii_lowercase());
                accounts.push(UserAccountInfo { name, disabled, signed_in });
            }
            for s in signed_vals {
                let name = s.trim().to_string();
                if !is_service_account(&name) && seen.insert(name.to_ascii_lowercase()) {
                    accounts.push(UserAccountInfo { name, disabled: false, signed_in: true });
                }
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.to_ascii_lowercase().cmp(&b.name.to_ascii_lowercase())));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(target_os = "linux")]
    {
        let mut signed_set = std::collections::HashSet::new();
        for l in super::run_capture("who", &[]).lines() {
            if let Some(u) = l.split_whitespace().next() {
                if !is_service_account(u) {
                    signed_set.insert(u.to_string());
                }
            }
        }
        let mut locked_set = std::collections::HashSet::new();
        if let Ok(shadow) = std::fs::read_to_string("/etc/shadow") {
            for line in shadow.lines() {
                let mut parts = line.split(':');
                if let (Some(u), Some(pw)) = (parts.next(), parts.next()) {
                    if pw.starts_with('!') || pw.starts_with('*') {
                        locked_set.insert(u.to_string());
                    }
                }
            }
        }
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        if let Ok(passwd) = std::fs::read_to_string("/etc/passwd") {
            for line in passwd.lines() {
                let parts: Vec<&str> = line.split(':').collect();
                if parts.len() < 7 {
                    continue;
                }
                let name = parts[0];
                let uid: u32 = match parts[2].parse() {
                    Ok(v) => v,
                    Err(_) => continue,
                };
                let shell = parts[6];
                let nologin = shell.ends_with("/nologin") || shell.ends_with("/false") || shell.ends_with("/sync");
                if is_service_account(name) {
                    continue;
                }
                let is_human = uid >= 1000 && uid < 65000;
                let is_signed = signed_set.contains(name);
                if (is_human || is_signed) && seen.insert(name.to_ascii_lowercase()) {
                    let disabled = !is_signed && (nologin || locked_set.contains(name));
                    accounts.push(UserAccountInfo {
                        name: name.to_string(),
                        disabled,
                        signed_in: is_signed,
                    });
                }
            }
        }
        for u in &signed_set {
            if seen.insert(u.to_ascii_lowercase()) {
                accounts.push(UserAccountInfo { name: u.clone(), disabled: false, signed_in: true });
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.cmp(&b.name)));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(target_os = "macos")]
    {
        let mut signed_set = std::collections::HashSet::new();
        for l in super::run_capture("who", &[]).lines() {
            if let Some(u) = l.split_whitespace().next() {
                if !is_service_account(u) {
                    signed_set.insert(u.to_string());
                }
            }
        }
        let mut accounts: Vec<UserAccountInfo> = Vec::new();
        let mut seen = std::collections::HashSet::new();
        for line in super::run_capture("dscl", &[".", "-list", "/Users", "UniqueID"]).lines() {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() < 2 {
                continue;
            }
            let name = parts[0];
            let uid: i32 = match parts[1].parse() {
                Ok(v) => v,
                Err(_) => continue,
            };
            if name.starts_with('_') || uid < 500 || is_service_account(name) {
                continue;
            }
            if seen.insert(name.to_ascii_lowercase()) {
                let is_signed = signed_set.contains(name);
                let shell = super::run_capture("dscl", &[".", "-read", &format!("/Users/{}", name), "UserShell"]);
                let auth = super::run_capture("dscl", &[".", "-read", &format!("/Users/{}", name), "AuthenticationAuthority"]);
                let disabled = !is_signed && (shell.contains("/usr/bin/false") || auth.contains("DisabledUser"));
                accounts.push(UserAccountInfo {
                    name: name.to_string(),
                    disabled,
                    signed_in: is_signed,
                });
            }
        }
        for u in &signed_set {
            if seen.insert(u.to_ascii_lowercase()) {
                accounts.push(UserAccountInfo { name: u.clone(), disabled: false, signed_in: true });
            }
        }
        accounts.sort_by(|a, b| b.signed_in.cmp(&a.signed_in).then(a.disabled.cmp(&b.disabled)).then(a.name.cmp(&b.name)));
        accounts.truncate(24);
        let names: Vec<String> = accounts.iter().map(|a| a.name.clone()).take(16).collect();
        return (names, accounts);
    }
    #[cfg(not(any(target_os = "windows", target_os = "linux", target_os = "macos")))]
    {
        (Vec::new(), Vec::new())
    }
}

#[cfg(test)]
mod tests {
    use super::is_service_account;

    #[test]
    fn service_accounts_are_filtered_out() {
        assert!(is_service_account("SYSTEM"));
        assert!(is_service_account("DWM-1"));
        assert!(is_service_account("SERVER$"));
        assert!(is_service_account("nobody"));
        assert!(!is_service_account("alice"));
    }
}
