package fi.z9.companion.scan

/** Visual device category for the Scan tab list, guessed from role, open ports, hostname, and optional Z9 map info. */
enum class HostKind {
    PHONE,
    ROUTER,
    SWITCH,
    PRINTER,
    CAMERA,
    MEDIA,
    SMART_HOME,
    SERVER,
    COMPUTER,
    DEVICE;

    companion object {
        private val PHONE_WORDS = listOf(
            "iphone", "ipad", "pixel", "galaxy", "oneplus", "xiaomi", "redmi", "poco",
            "oppo", "vivo", "realme", "motorola", "nokia", "fairphone", "android", "phone", "tablet", "fold", "flip"
        )
        private val PHONE_PREFIXES = listOf("cph", "sm-", "rmx", "v2")
        private val ROUTER_WORDS = listOf(
            "router", "gateway", "opnsense", "pfsense", "mikrotik", "unifi", "udm", "usg", "uxg",
            "fritz", "tp-link", "tplink", "deco", "orbi", "eero", "asus", "openwrt", "dd-wrt",
            "access point", "wap", "mesh", "wifi", "wi-fi", "ubiquiti", "sagemcom", "huawei", "zte"
        )
        private val SWITCH_WORDS = listOf(
            "switch", "usw", "crs", "css", "aruba", "zyxel", "netgear", "cisco", "juniper", "brocade", "mikrotik-sw"
        )
        private val PRINTER_WORDS = listOf(
            "printer", "brother", "epson", "canon", "laserjet", "deskjet", "officejet",
            "kyocera", "ricoh", "xerox", "lexmark", "bambu", "prusa", "octoprint", "klipper"
        )
        private val CAMERA_WORDS = listOf(
            "camera", "webcam", "hikvision", "dahua", "reolink", "axis", "amcrest", "wyze", "tapo", "ring", "nestcam", "ipcam"
        )
        private val MEDIA_WORDS = listOf(
            "appletv", "apple-tv", "chromecast", "roku", "shield", "sonos", "homepod", "echo",
            "speaker", "bose", "yamaha", "denon", "marantz", "kodi", "plex", "bravia", "webos",
            "playstation", "ps4", "ps5", "xbox", "nintendo", "spotify", "tv"
        )
        private val SMART_HOME_WORDS = listOf(
            "homeassistant", "home-assistant", "hassio", "hue", "dirigera", "homey", "shelly",
            "tasmota", "esphome", "zigbee", "tuya", "airthings", "aqara", "sonoff", "esp32",
            "esp8266", "smartplug", "plug", "bulb", "light", "lamp", "thermostat", "sensor", "hub"
        )
        private val SERVER_WORDS = listOf(
            "server", "nas", "truenas", "freenas", "synology", "qnap", "proxmox", "pve", "esxi",
            "unraid", "docker", "k3s", "k8s", "worker", "master", "node", "raspberry", "orangepi",
            "ubuntu", "debian", "fedora", "centos", "rocky", "almalinux", "linux", "ilo", "idrac", "bmc", "ipmi"
        )
        private val COMPUTER_WORDS = listOf(
            "macbook", "imac", "macmini", "mac-mini", "macstudio", "desktop", "laptop",
            "workstation", "thinkpad", "ideapad", "surface", "dell", "lenovo", "hp-", "pc-", "win10", "win11"
        )

        /** Up to 3 letters count as a whole word only, 4 or 5 only at the start of one: "ring" is not in "monitoring". */
        private fun hasAny(text: String, words: List<String>): Boolean = words.any { w ->
            generateSequence(text.indexOf(w).takeIf { it >= 0 }) { at -> text.indexOf(w, at + 1).takeIf { it >= 0 } }.any { at ->
                val starts = at == 0 || !text[at - 1].isLetterOrDigit()
                val ends = text.getOrNull(at + w.length)?.isLetterOrDigit() != true
                w.length > 5 || starts && (ends || w.length > 3)
            }
        }

        private fun hasPrefixToken(text: String, prefixes: List<String>): Boolean =
            text.split(Regex("[^a-z0-9-]+")).any { tok -> prefixes.any { p -> tok.startsWith(p) && tok.length > p.length } }

        fun fromMapCategory(category: String): HostKind? = when (category.trim().lowercase()) {
            "router", "gateway", "firewall", "ap", "wifi", "mesh", "modem" -> ROUTER
            "switch" -> SWITCH
            "server", "nas", "storage", "hypervisor", "proxmox", "vm", "container", "probe" -> SERVER
            "printer", "3dprinter" -> PRINTER
            "camera", "nvr" -> CAMERA
            "iot", "smart_home", "smarthome", "hub", "sensor", "plug", "light" -> SMART_HOME
            "media", "tv", "speaker", "audio", "console", "gaming" -> MEDIA
            "phone", "mobile", "tablet" -> PHONE
            "desktop", "laptop", "workstation", "pc", "computer", "mac" -> COMPUTER
            else -> null
        }

        fun classify(host: LanHost, mapInfo: MapInfo? = null, override: HostKind? = null): HostKind {
            if (override != null) return override
            if (host.role == LanHost.Role.THIS_PHONE) return PHONE
            if (host.role == LanHost.Role.ROUTER) return ROUTER
            mapInfo?.category?.takeIf { it.isNotBlank() }?.let { fromMapCategory(it)?.let { kind -> return kind } }

            val ports = host.ports
            val text = listOf(
                mapInfo?.name.orEmpty(),
                host.name,
                mapInfo?.maker.orEmpty(),
                host.vendor,
                host.model,
                host.deviceHint,
            ).joinToString(" ").lowercase()

            // Strong port signals first
            if (62078 in ports) return PHONE
            if (9100 in ports || 631 in ports) return PRINTER
            if (554 in ports) return CAMERA
            if (32400 in ports || 8009 in ports || 8008 in ports) return MEDIA
            if (8123 in ports || 1883 in ports) return SMART_HOME
            if (8006 in ports) return SERVER

            // Hostname / map name / vendor signals
            if (text.isNotBlank()) {
                if (hasAny(text, PRINTER_WORDS)) return PRINTER
                if (hasAny(text, CAMERA_WORDS)) return CAMERA
                if (hasAny(text, SMART_HOME_WORDS)) return SMART_HOME
                if (hasAny(text, MEDIA_WORDS)) return MEDIA
                if (hasAny(text, SWITCH_WORDS)) return SWITCH
                if (hasAny(text, ROUTER_WORDS)) return ROUTER
                if (hasAny(text, PHONE_WORDS) || hasPrefixToken(text, PHONE_PREFIXES)) return PHONE
                if (hasAny(text, SERVER_WORDS) || Regex("(^|[^a-z0-9])pi\\d").containsMatchIn(text)) return SERVER
                if (hasAny(text, COMPUTER_WORDS)) return COMPUTER
            }

            // Secondary port signals when name gave no clue
            if (3389 in ports || 548 in ports || 5900 in ports) return COMPUTER
            if (53 in ports && (80 in ports || 443 in ports)) return ROUTER
            if (22 in ports) return SERVER
            if (445 in ports) return COMPUTER

            return DEVICE
        }
    }
}
