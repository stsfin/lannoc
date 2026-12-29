//! The USB devices that are plugged in, without hubs.

use serde::Serialize;

#[derive(Debug, Clone, Default, Serialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct UsbDevice {
    /// Maker and product number, four hex digits each.
    pub vid: String,
    pub pid: String,
    pub serial: String,
    pub product: String,
    /// A drive or a card reader.
    pub storage: bool,
}

/// None when the system does not say.
pub fn devices() -> Option<Vec<UsbDevice>> {
    let mut all = system::list()?;
    all.sort();
    all.truncate(100);
    Some(all)
}

#[cfg(target_os = "linux")]
mod system {
    pub fn list() -> Option<Vec<super::UsbDevice>> {
        super::from_sysfs(std::path::Path::new("/sys/bus/usb/devices"))
    }
}

#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn from_sysfs(root: &std::path::Path) -> Option<Vec<UsbDevice>> {
    let entries: Vec<_> = std::fs::read_dir(root).ok()?.flatten().map(|e| e.path()).collect();
    let read = |p: &std::path::Path, name: &str| std::fs::read_to_string(p.join(name)).unwrap_or_default().trim().to_string();
    let mut out = Vec::new();
    for dev in &entries {
        let vid = read(dev, "idVendor");
        if vid.is_empty() || read(dev, "bDeviceClass") == "09" {
            continue;
        }
        let name = dev.file_name().unwrap_or_default().to_string_lossy().to_string();
        let storage = entries.iter().any(|i| {
            i.file_name().is_some_and(|n| n.to_string_lossy().starts_with(&format!("{name}:"))) && read(i, "bInterfaceClass") == "08"
        });
        let product = format!("{} {}", read(dev, "manufacturer"), read(dev, "product")).trim().to_string();
        out.push(UsbDevice { vid, pid: read(dev, "idProduct"), serial: read(dev, "serial"), product, storage });
    }
    Some(out)
}

#[cfg(target_os = "macos")]
mod system {
    pub fn list() -> Option<Vec<super::UsbDevice>> {
        let out = std::process::Command::new("/usr/sbin/ioreg").args(["-p", "IOUSB", "-l", "-w0"]).output().ok()?;
        out.status.success().then(|| super::from_ioreg(&String::from_utf8_lossy(&out.stdout)))
    }
}

/// `ioreg -p IOUSB -l -w0`: a line "+-o Name@..." for each device, then its values.
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
fn from_ioreg(text: &str) -> Vec<UsbDevice> {
    let mut out: Vec<(UsbDevice, bool)> = Vec::new();
    for line in text.lines() {
        if line.contains("+-o ") {
            out.push((UsbDevice::default(), false));
            continue;
        }
        let Some((dev, hub)) = out.last_mut() else { continue };
        let Some((key, value)) = line.trim_start_matches([' ', '|']).split_once(" = ") else { continue };
        let number = || value.trim().parse::<u16>().map(|n| format!("{n:04x}")).unwrap_or_default();
        let words = || value.trim().trim_matches('"').trim().to_string();
        match key.trim().trim_matches('"') {
            "idVendor" => dev.vid = number(),
            "idProduct" => dev.pid = number(),
            "bDeviceClass" => *hub = value.trim() == "9",
            "USB Product Name" | "kUSBProductString" => dev.product = words(),
            "USB Serial Number" | "kUSBSerialNumberString" => dev.serial = words(),
            _ => {}
        }
    }
    out.into_iter().filter(|(d, hub)| !d.vid.is_empty() && !hub).map(|(d, _)| d).collect()
}

/// "USB\VID_0781&PID_5581\4C530001" -> (vid, pid, serial). None for hubs of the computer and for the parts of one device.
#[cfg_attr(not(windows), allow(dead_code))]
fn from_instance_id(id: &str) -> Option<(String, String, String)> {
    let mut parts = id.split('\\');
    let (_, numbers, last) = (parts.next()?, parts.next()?.to_ascii_lowercase(), parts.next()?);
    if numbers.contains("&mi_") {
        return None;
    }
    let after = |key: &str| numbers.split('&').find_map(|p| p.strip_prefix(key)).map(str::to_string);
    // Windows makes up a name with "&" for a device without a serial number.
    let serial = if last.contains('&') { String::new() } else { last.to_string() };
    Some((after("vid_")?, after("pid_")?, serial))
}

#[cfg(windows)]
mod system {
    use super::UsbDevice;
    use std::ffi::c_void;

    #[repr(C)]
    struct PropertyKey {
        d1: u32,
        d2: u16,
        d3: u16,
        d4: [u8; 8],
        pid: u32,
    }
    /// DEVPKEY_Device_BusReportedDeviceDesc: the name the device itself gives.
    static NAME: PropertyKey = PropertyKey { d1: 0x540b_947e, d2: 0x8b40, d3: 0x45bc, d4: [0xa8, 0xa2, 0x6a, 0x0b, 0x89, 0x4c, 0xbd, 0xa2], pid: 4 };
    const ONE_BUS: u32 = 0x1;
    const PRESENT: u32 = 0x100;
    const SERVICE: u32 = 0x5;

    #[link(name = "cfgmgr32")]
    extern "system" {
        fn CM_Get_Device_ID_List_SizeW(len: *mut u32, filter: *const u16, flags: u32) -> u32;
        fn CM_Get_Device_ID_ListW(filter: *const u16, buf: *mut u16, len: u32, flags: u32) -> u32;
        fn CM_Locate_DevNodeW(node: *mut u32, id: *const u16, flags: u32) -> u32;
        fn CM_Get_DevNode_PropertyW(node: u32, key: *const PropertyKey, kind: *mut u32, buf: *mut c_void, bytes: *mut u32, flags: u32) -> u32;
        fn CM_Get_DevNode_Registry_PropertyW(node: u32, what: u32, kind: *mut u32, buf: *mut c_void, bytes: *mut u32, flags: u32) -> u32;
    }

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(Some(0)).collect()
    }

    fn text(buf: &[u16], bytes: u32) -> String {
        let used = &buf[..(bytes as usize / 2).min(buf.len())];
        String::from_utf16_lossy(used.split(|c| *c == 0).next().unwrap_or_default()).trim().to_string()
    }

    pub fn list() -> Option<Vec<UsbDevice>> {
        let bus = wide("USB");
        let mut len = 0u32;
        // SAFETY: every buffer is passed with its own length, and every string ends with 0.
        unsafe {
            if CM_Get_Device_ID_List_SizeW(&mut len, bus.as_ptr(), ONE_BUS | PRESENT) != 0 {
                return None;
            }
            let mut ids = vec![0u16; len as usize + 256];
            if CM_Get_Device_ID_ListW(bus.as_ptr(), ids.as_mut_ptr(), ids.len() as u32, ONE_BUS | PRESENT) != 0 {
                return None;
            }
            let mut out = Vec::new();
            for id in ids.split(|c| *c == 0).filter(|i| !i.is_empty()) {
                let id = String::from_utf16_lossy(id);
                let Some((vid, pid, serial)) = super::from_instance_id(&id) else { continue };
                let mut node = 0u32;
                if CM_Locate_DevNodeW(&mut node, wide(&id).as_ptr(), 0) != 0 {
                    continue; // taken out just now
                }
                let (mut kind, mut buf) = (0u32, [0u16; 256]);
                let mut bytes = 512u32;
                let product = match CM_Get_DevNode_PropertyW(node, &NAME, &mut kind, buf.as_mut_ptr().cast(), &mut bytes, 0) {
                    0 => text(&buf, bytes),
                    _ => String::new(),
                };
                let mut service = |what: u32| {
                    let mut bytes = 512u32;
                    match CM_Get_DevNode_Registry_PropertyW(node, what, &mut kind, buf.as_mut_ptr().cast(), &mut bytes, 0) {
                        0 => text(&buf, bytes).to_ascii_lowercase(),
                        _ => String::new(),
                    }
                };
                let service = service(SERVICE);
                if service.starts_with("usbhub") {
                    continue;
                }
                out.push(UsbDevice { vid, pid, serial, product, storage: matches!(service.as_str(), "usbstor" | "uaspstor") });
            }
            Some(out)
        }
    }
}

#[cfg(not(any(windows, target_os = "linux", target_os = "macos")))]
mod system {
    pub fn list() -> Option<Vec<super::UsbDevice>> {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn windows_names_tell_maker_product_and_serial() {
        let ids = |s: &str| from_instance_id(s).map(|(a, b, c)| format!("{a} {b} {c}"));
        assert_eq!(ids(r"USB\VID_0781&PID_5581\4C530001").as_deref(), Some("0781 5581 4C530001"));
        assert_eq!(ids(r"USB\VID_046D&PID_C52B\5&2AB3&0&3").as_deref(), Some("046d c52b "));
        assert_eq!(ids(r"USB\VID_046D&PID_C52B&MI_01\6&1&0&1"), None);
        assert_eq!(ids(r"USB\ROOT_HUB30\4&1&0&0"), None);
        assert_eq!(ids("USB"), None);
    }

    #[test]
    fn ioreg_lists_devices_without_hubs() {
        let text = r#"+-o Root  <class IORegistryEntry, id 0x100000100, retain 11>
  +-o AppleT8103USBXHCI@00000000  <class AppleT8103USBXHCI, id 0x1>
  | +-o USB2.0 Hub@00100000  <class IOUSBHostDevice, id 0x2>
  | | {
  | |   "bDeviceClass" = 9
  | |   "idVendor" = 1507
  | | }
  | | +-o Syn Stick@00110000  <class IOUSBHostDevice, id 0x3>
  | |     {
  | |       "bDeviceClass" = 0
  | |       "idProduct" = 21889
  | |       "USB Product Name" = "Syn Stick"
  | |       "USB Serial Number" = "SYN0001"
  | |       "idVendor" = 1921
  | |     }"#;
        let want = UsbDevice { vid: "0781".into(), pid: "5581".into(), serial: "SYN0001".into(), product: "Syn Stick".into(), storage: false };
        assert_eq!(from_ioreg(text), [want]);
    }

    #[test]
    fn sysfs_tells_drives_from_other_devices() {
        let root = std::env::temp_dir().join(format!("z9-usb-{}", std::process::id()));
        let put = |dir: &str, files: &[(&str, &str)]| {
            std::fs::create_dir_all(root.join(dir)).unwrap();
            for (name, value) in files {
                std::fs::write(root.join(dir).join(name), format!("{value}\n")).unwrap();
            }
        };
        put("usb1", &[("idVendor", "1d6b"), ("bDeviceClass", "09")]);
        put("1-2", &[("idVendor", "0781"), ("idProduct", "5581"), ("bDeviceClass", "00"), ("manufacturer", "Syn"), ("product", "Stick"), ("serial", "S1")]);
        put("1-3", &[("idVendor", "046d"), ("idProduct", "c077"), ("bDeviceClass", "00")]);
        // Windows does not allow ":" in names.
        if !cfg!(windows) {
            put("1-2:1.0", &[("bInterfaceClass", "08")]);
            put("1-3:1.0", &[("bInterfaceClass", "03")]);
        }
        let mut all = from_sysfs(&root).unwrap();
        std::fs::remove_dir_all(&root).unwrap();
        all.sort();
        assert_eq!(all.iter().map(|d| (d.vid.as_str(), d.product.as_str(), d.storage)).collect::<Vec<_>>(), [("046d", "", false), ("0781", "Syn Stick", !cfg!(windows))]);
    }

    /// Asks the computer this runs on: no crash, and every device has its numbers.
    #[test]
    fn this_computer_answers() {
        if let Some(all) = devices() {
            assert!(all.iter().all(|d| d.vid.len() == 4), "{all:?}");
        }
    }
}
