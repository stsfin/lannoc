//! Hardware identity (serial, manufacturer, model, form factor) and local macOS warranty lookup.

#[derive(Debug, Clone, Default)]
pub(super) struct HardwareInfo {
    pub serial_number: String,
    pub manufacturer: String,
    pub model: String,
    pub form_factor: String,
}

static HARDWARE_INFO: std::sync::OnceLock<HardwareInfo> = std::sync::OnceLock::new();

pub(super) fn collect_local_warranty() -> (String, String) {
    #[cfg(target_os = "macos")]
    {
        let mut candidates: Vec<(std::time::SystemTime, std::path::PathBuf)> = Vec::new();
        let mut homes: Vec<std::path::PathBuf> = vec![std::path::PathBuf::from("/var/root")];
        if let Ok(rd) = std::fs::read_dir("/Users") {
            for ent in rd.flatten() {
                let p = ent.path();
                if p.is_dir() {
                    homes.push(p);
                }
            }
        }
        for home in homes {
            let dir = home.join("Library/Application Support/com.apple.NewDeviceOutreach");
            if let Ok(rd) = std::fs::read_dir(&dir) {
                for ent in rd.flatten() {
                    let name = ent.file_name().to_string_lossy().to_string();
                    if !name.contains("_Warranty") {
                        continue;
                    }
                    let path = ent.path();
                    if path.is_file() {
                        let mtime = ent.metadata().and_then(|m| m.modified()).unwrap_or(std::time::SystemTime::UNIX_EPOCH);
                        candidates.push((mtime, path));
                    }
                }
            }
        }
        candidates.sort_by(|a, b| b.0.cmp(&a.0));
        for (_, path) in candidates {
            let Some(p_str) = path.to_str() else { continue };
            let raw_end = super::run_capture("defaults", &["read", p_str, "coverageEndDate"]);
            let trimmed = raw_end.trim();
            if trimmed.is_empty() {
                continue;
            }
            let iso = if let Ok(epoch) = trimmed.parse::<f64>() {
                let secs = (epoch as i64).to_string();
                super::run_capture("date", &["-u", "-r", &secs, "+%Y-%m-%d"]).trim().to_string()
            } else if trimmed.len() >= 10 && trimmed.as_bytes()[4] == b'-' && trimmed.as_bytes()[7] == b'-' {
                trimmed[..10].to_string()
            } else {
                String::new()
            };
            if iso.len() == 10 {
                let label = super::run_capture("defaults", &["read", p_str, "coverageLocalizedLabel"]).trim().to_string();
                let tier = if !label.is_empty() { label } else { "AppleCare / Limited Warranty".to_string() };
                return (iso, tier);
            }
        }
        (String::new(), String::new())
    }
    #[cfg(not(target_os = "macos"))]
    {
        (String::new(), String::new())
    }
}

fn clean_hw_str(raw: &str) -> String {
    let s = raw.trim_matches(|c: char| c.is_whitespace() || c == '\0').trim().to_string();
    let low = s.to_ascii_lowercase();
    if s.is_empty()
        || matches!(
            low.as_str(),
            "to be filled by o.e.m."
                | "default string"
                | "system manufacturer"
                | "system product name"
                | "system version"
                | "not specified"
                | "not applicable"
                | "none"
                | "n/a"
                | "invalid"
                | "00000000"
                | "0"
                | "o.e.m."
        )
    {
        return String::new();
    }
    s
}

fn classify_form_factor(manufacturer: &str, model: &str, chassis_types: &[u32], has_battery: bool) -> String {
    let combo = format!("{} {}", manufacturer, model).to_ascii_lowercase();
    for vm_kw in [
        "vmware",
        "virtualbox",
        "qemu",
        "kvm",
        "bochs",
        "xen",
        "parallels",
        "virtual machine",
        "openstack",
        "google compute",
        "amazon ec2",
        "hvm domu",
        "bhyve",
        "proxmox",
    ] {
        if combo.contains(vm_kw) {
            return "VM".to_string();
        }
    }
    for &ct in chassis_types {
        match ct {
            8 | 9 | 10 | 11 | 12 | 14 | 18 | 21 | 30 | 31 | 32 => return "Laptop".to_string(),
            17 | 23 | 28 | 29 => return "Server".to_string(),
            3 | 4 | 5 | 6 | 7 | 13 | 15 | 16 | 24 | 34 | 35 | 36 => return "Desktop".to_string(),
            _ => {}
        }
    }
    if combo.contains("raspberry pi") || combo.contains("orange pi") || combo.contains("rock pi") || combo.contains("jetson") {
        return "Single-Board".to_string();
    }
    if has_battery
        || ["macbook", "thinkpad", "latitude", "elitebook", "probook", "zbook", "zenbook", "ideapad", "yoga", "laptop", "notebook", "surface book", "surface laptop"]
            .iter()
            .any(|kw| combo.contains(kw))
    {
        return "Laptop".to_string();
    }
    if ["poweredge", "proliant", "thinksystem", "thinkserver", "primergy", "rack", "server"]
        .iter()
        .any(|kw| combo.contains(kw))
    {
        return "Server".to_string();
    }
    if ["macmini", "imac", "macpro", "macstudio", "optiplex", "thinkcentre", "prodesk", "elitedesk", "nuc"]
        .iter()
        .any(|kw| combo.contains(kw))
    {
        return "Desktop".to_string();
    }
    String::new()
}

pub(super) fn collect_hardware_info() -> HardwareInfo {
    HARDWARE_INFO.get_or_init(query_hardware_info).clone()
}

fn query_hardware_info() -> HardwareInfo {
    #[cfg(target_os = "windows")]
    {
        // Native Win32 SMBIOS + PowerStatus + Registry BIOS first (zero PowerShell, <2ms).
        if let Some((raw_serial, raw_mfr, raw_model, chassis, has_battery)) = crate::win_native::collect_hardware_native() {
            let serial_number = clean_hw_str(&raw_serial);
            let manufacturer = clean_hw_str(&raw_mfr);
            let model = clean_hw_str(&raw_model);
            let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
            return HardwareInfo { serial_number, manufacturer, model, form_factor };
        }
        let ps = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;\
                  $cs=Get-CimInstance Win32_ComputerSystem -EA SilentlyContinue;\
                  $enc=Get-CimInstance Win32_SystemEnclosure -EA SilentlyContinue|Select-Object -First 1;\
                  $bios=Get-CimInstance Win32_BIOS -EA SilentlyContinue;\
                  $bat=[bool](Get-CimInstance Win32_Battery -EA SilentlyContinue);\
                  [PSCustomObject]@{serial=[string]$bios.SerialNumber;manufacturer=[string]$cs.Manufacturer;model=[string]$cs.Model;chassis=@($enc.ChassisTypes);battery=$bat}|ConvertTo-Json -Compress";
        let out = super::run_capture("powershell", &["-NoProfile", "-Command", ps]);
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(out.trim()) {
            let serial_number = clean_hw_str(v.get("serial").and_then(|x| x.as_str()).unwrap_or(""));
            let manufacturer = clean_hw_str(v.get("manufacturer").and_then(|x| x.as_str()).unwrap_or(""));
            let model = clean_hw_str(v.get("model").and_then(|x| x.as_str()).unwrap_or(""));
            let chassis: Vec<u32> = match v.get("chassis") {
                Some(serde_json::Value::Array(arr)) => arr.iter().filter_map(|x| x.as_u64().map(|n| n as u32)).collect(),
                Some(serde_json::Value::Number(n)) => n.as_u64().map(|x| vec![x as u32]).unwrap_or_default(),
                _ => Vec::new(),
            };
            let has_battery = v.get("battery").and_then(|x| x.as_bool()).unwrap_or(false);
            let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
            return HardwareInfo { serial_number, manufacturer, model, form_factor };
        }
        return HardwareInfo::default();
    }
    #[cfg(target_os = "linux")]
    {
        let read_first = |paths: &[&str]| -> String {
            for p in paths {
                if let Ok(raw) = std::fs::read_to_string(p) {
                    let s = clean_hw_str(&raw);
                    if !s.is_empty() {
                        return s;
                    }
                }
            }
            String::new()
        };
        let serial_number = read_first(&["/sys/class/dmi/id/product_serial", "/proc/device-tree/serial-number"]);
        let mut manufacturer = read_first(&["/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/board_vendor"]);
        let model = read_first(&["/sys/class/dmi/id/product_name", "/sys/class/dmi/id/board_name", "/proc/device-tree/model"]);
        if manufacturer.is_empty() && model.to_ascii_lowercase().contains("raspberry pi") {
            manufacturer = "Raspberry Pi".to_string();
        }
        let mut chassis = Vec::new();
        if let Ok(raw) = std::fs::read_to_string("/sys/class/dmi/id/chassis_type") {
            if let Ok(ct) = raw.trim().parse::<u32>() {
                chassis.push(ct);
            }
        }
        let has_battery = std::fs::read_dir("/sys/class/power_supply")
            .ok()
            .map(|rd| {
                rd.filter_map(|e| e.ok())
                    .any(|e| e.file_name().to_string_lossy().starts_with("BAT"))
            })
            .unwrap_or(false);
        let form_factor = classify_form_factor(&manufacturer, &model, &chassis, has_battery);
        return HardwareInfo { serial_number, manufacturer, model, form_factor };
    }
    #[cfg(target_os = "macos")]
    {
        let mut serial_number = String::new();
        let out = super::run_capture("ioreg", &["-rd1", "-c", "IOPlatformExpertDevice"]);
        for line in out.lines() {
            if line.contains("IOPlatformSerialNumber") {
                if let Some(val) = line.split('"').nth(3) {
                    serial_number = clean_hw_str(val);
                    break;
                }
            }
        }
        let manufacturer = "Apple".to_string();
        let model = clean_hw_str(&super::run_capture("sysctl", &["-n", "hw.model"]));
        let has_battery = super::run_capture("ioreg", &["-rc", "AppleSmartBattery"]).contains("BatteryInstalled");
        let form_factor = classify_form_factor(&manufacturer, &model, &[], has_battery);
        return HardwareInfo { serial_number, manufacturer, model, form_factor };
    }
    #[cfg(not(any(target_os = "windows", target_os = "linux", target_os = "macos")))]
    {
        HardwareInfo::default()
    }
}

#[cfg(test)]
mod tests {
    use super::{classify_form_factor, clean_hw_str};

    #[test]
    fn clean_hw_str_filters_oem_placeholders() {
        assert_eq!(clean_hw_str("To Be Filled By O.E.M."), "");
        assert_eq!(clean_hw_str("  Default string\0 "), "");
        assert_eq!(clean_hw_str("  SN-12345  "), "SN-12345");
    }

    #[test]
    fn classify_form_factor_identifies_vm_laptop_server_desktop_sbc() {
        assert_eq!(classify_form_factor("QEMU", "Standard PC", &[], false), "VM");
        assert_eq!(classify_form_factor("Dell", "Latitude 7420", &[10], true), "Laptop");
        assert_eq!(classify_form_factor("Dell", "PowerEdge R640", &[23], false), "Server");
        assert_eq!(classify_form_factor("Raspberry Pi", "Raspberry Pi 5", &[], false), "Single-Board");
        assert_eq!(classify_form_factor("Apple", "Macmini9,1", &[], false), "Desktop");
    }
}
