package fi.z9.companion.scan

/** Visual device category for the Scan tab list, guessed from role, open ports, hostname, and optional Z9 map info. */
enum class HostKind {
    PHONE,
    TABLET,
    COMPUTER,
    LAPTOP,
    SERVER,
    NAS,
    RASPBERRY_PI,
    ROUTER,
    ACCESS_POINT,
    SWITCH,
    PRINTER,
    PRINTER_3D,
    CAMERA,
    MEDIA,
    SPEAKER,
    GAME_CONSOLE,
    SMART_HOME,
    LIGHT,
    PLUG,
    SENSOR,
    UPS,
    DEVICE;

    companion object {
        private val PI_WORDS = listOf("raspberry", "raspi", "raspbian", "rpi")
        private val PI_NAME = Regex("(^|[^a-z0-9])pi(\\d|-?zero)")
        private val PRINTER_3D_WORDS = listOf("bambu", "prusa", "octoprint", "octopi", "klipper", "mainsail", "creality", "3dprinter", "3d-printer", "3d printer")
        private val PRINTER_WORDS = listOf(
            "printer", "brother", "epson", "canon", "laserjet", "deskjet", "officejet", "kyocera", "ricoh", "xerox", "lexmark"
        )
        private val CONSOLE_WORDS = listOf("playstation", "ps4", "ps5", "xbox", "nintendo", "steamdeck", "steam deck")
        private val CAMERA_WORDS = listOf(
            "camera", "webcam", "hikvision", "dahua", "reolink", "axis", "amcrest", "wyze", "tapo", "ring", "nestcam", "ipcam", "doorbell"
        )
        private val NAS_WORDS = listOf(
            "nas", "truenas", "freenas", "synology", "diskstation", "qnap", "unraid", "asustor", "terramaster", "readynas", "openmediavault", "mycloud"
        )
        private val LIGHT_WORDS = listOf("bulb", "light", "lamp", "nanoleaf", "lifx", "wled")
        private val PLUG_WORDS = listOf("plug", "smartplug", "shellyplug")
        private val SENSOR_WORDS = listOf("sensor", "thermostat", "thermometer", "tado")
        private val SMART_HOME_WORDS = listOf(
            "homeassistant", "home-assistant", "hassio", "hue", "dirigera", "homey", "shelly",
            "tasmota", "esphome", "zigbee", "tuya", "airthings", "aqara", "sonoff", "esp32", "esp8266", "hub"
        )
        private val SPEAKER_WORDS = listOf(
            "sonos", "homepod", "echo", "speaker", "soundbar", "bose", "yamaha", "denon", "marantz", "spotify",
            "nest mini", "nest-mini", "nest audio", "nest-audio", "google home", "google-home"
        )
        private val MEDIA_WORDS = listOf(
            "appletv", "apple-tv", "chromecast", "roku", "shield", "kodi", "plex", "bravia", "webos", "mediarenderer", "mediaserver", "tv"
        )
        private val UPS_WORDS = listOf("ups", "apc", "eaton", "cyberpower")
        private val SWITCH_WORDS = listOf(
            "switch", "usw", "crs", "css", "aruba", "zyxel", "netgear", "cisco", "juniper", "brocade", "mikrotik-sw"
        )
        private val ACCESS_POINT_WORDS = listOf("access point", "access-point", "accesspoint", "wap", "uap", "mesh", "deco", "orbi", "eero")
        private val ROUTER_WORDS = listOf(
            "router", "gateway", "opnsense", "pfsense", "mikrotik", "unifi", "udm", "usg", "uxg",
            "fritz", "tp-link", "tplink", "asus", "openwrt", "dd-wrt",
            "wifi", "wi-fi", "ubiquiti", "sagemcom", "huawei", "zte"
        )
        private val TABLET_WORDS = listOf("ipad", "tablet", "galaxy tab", "galaxy-tab")
        private val PHONE_WORDS = listOf(
            "iphone", "pixel", "galaxy", "oneplus", "xiaomi", "redmi", "poco",
            "oppo", "vivo", "realme", "motorola", "nokia", "fairphone", "android", "phone", "fold", "flip"
        )
        private val PHONE_PREFIXES = listOf("cph", "sm-", "rmx", "v2")
        private val LAPTOP_WORDS = listOf("macbook", "laptop", "notebook", "chromebook", "thinkpad", "ideapad", "surface")
        private val SERVER_WORDS = listOf(
            "server", "proxmox", "pve", "esxi", "docker", "k3s", "k8s", "worker", "master", "node", "orangepi",
            "ubuntu", "debian", "fedora", "centos", "rocky", "almalinux", "linux", "ilo", "idrac", "bmc", "ipmi"
        )
        private val COMPUTER_WORDS = listOf(
            "imac", "macmini", "mac-mini", "macstudio", "desktop", "workstation", "dell", "lenovo", "hp-", "pc-", "win10", "win11"
        )

        /** The first list with a match decides, so the more exact ones stand first. */
        private val BY_TEXT = listOf(
            PRINTER_3D to PRINTER_3D_WORDS,
            PRINTER to PRINTER_WORDS,
            GAME_CONSOLE to CONSOLE_WORDS,
            CAMERA to CAMERA_WORDS,
            NAS to NAS_WORDS,
            LIGHT to LIGHT_WORDS,
            PLUG to PLUG_WORDS,
            SENSOR to SENSOR_WORDS,
            SMART_HOME to SMART_HOME_WORDS,
            SPEAKER to SPEAKER_WORDS,
            MEDIA to MEDIA_WORDS,
            UPS to UPS_WORDS,
            SWITCH to SWITCH_WORDS,
            ACCESS_POINT to ACCESS_POINT_WORDS,
            ROUTER to ROUTER_WORDS,
            TABLET to TABLET_WORDS,
            PHONE to PHONE_WORDS,
            LAPTOP to LAPTOP_WORDS,
            SERVER to SERVER_WORDS,
            COMPUTER to COMPUTER_WORDS,
        )

        /** What a name says more exactly than an open port or a category of the map. */
        private val CLOSER = mapOf(
            PHONE to setOf(TABLET),
            COMPUTER to setOf(LAPTOP, RASPBERRY_PI),
            SERVER to setOf(NAS, RASPBERRY_PI),
            ROUTER to setOf(ACCESS_POINT),
            PRINTER to setOf(PRINTER_3D),
            MEDIA to setOf(SPEAKER, GAME_CONSOLE),
            SPEAKER to setOf(MEDIA, CAMERA, ACCESS_POINT),
            SMART_HOME to setOf(LIGHT, PLUG, SENSOR, CAMERA, SPEAKER),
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

        private fun fromText(text: String): HostKind? {
            if (text.isBlank()) return null
            if (hasAny(text, PI_WORDS) || PI_NAME.containsMatchIn(text)) return RASPBERRY_PI
            return BY_TEXT.firstOrNull { (kind, words) ->
                hasAny(text, words) || kind == PHONE && hasPrefixToken(text, PHONE_PREFIXES)
            }?.first
        }

        /** The categories of the Z9 map, and words that other tools use for them. */
        fun fromMapCategory(category: String): HostKind? = when (category.trim().lowercase()) {
            "router", "gateway", "firewall", "modem" -> ROUTER
            "ap", "wifi", "mesh" -> ACCESS_POINT
            "switch", "unmanaged_switch" -> SWITCH
            "server", "storage", "hypervisor", "proxmox", "vm", "container", "probe" -> SERVER
            "nas" -> NAS
            "cluster" -> RASPBERRY_PI
            "ups" -> UPS
            "printer" -> PRINTER
            "3dprinter" -> PRINTER_3D
            "camera", "nvr" -> CAMERA
            "iot", "smart_home", "smarthome", "hub" -> SMART_HOME
            "sensor" -> SENSOR
            "plug" -> PLUG
            "light" -> LIGHT
            "media", "tv" -> MEDIA
            "google", "speaker", "audio" -> SPEAKER
            "console", "gaming" -> GAME_CONSOLE
            "phone", "mobile" -> PHONE
            "tablet" -> TABLET
            "laptop" -> LAPTOP
            "desktop", "workstation", "pc", "computer", "mac" -> COMPUTER
            else -> null
        }

        private fun fromPorts(ports: Set<Int>): HostKind? = when {
            62078 in ports -> PHONE
            9100 in ports || 631 in ports -> PRINTER
            554 in ports -> CAMERA
            32400 in ports || 8009 in ports || 8008 in ports -> MEDIA
            8123 in ports || 1883 in ports -> SMART_HOME
            8006 in ports -> SERVER
            else -> null
        }

        fun classify(host: LanHost, mapInfo: MapInfo? = null, override: HostKind? = null): HostKind {
            if (override != null) return override
            if (host.role == LanHost.Role.THIS_PHONE) return PHONE
            if (host.role == LanHost.Role.ROUTER) return ROUTER

            val ports = host.ports
            val said = fromText(
                listOf(mapInfo?.name.orEmpty(), host.name, mapInfo?.maker.orEmpty(), host.vendor, host.model, host.deviceHint)
                    .joinToString(" ").lowercase()
            )
            fun closer(kind: HostKind): HostKind = if (said != null && said in CLOSER[kind].orEmpty()) said else kind

            fromMapCategory(mapInfo?.category.orEmpty())?.let { return closer(it) }
            // It says so itself. Its name is often that of its Wi-Fi, such as "Access Point".
            if (host.deviceHint.contains("InternetGatewayDevice", ignoreCase = true)) return ROUTER
            // These run services of all kinds, so their name counts more than their ports.
            if (said == RASPBERRY_PI || said == NAS || said == PRINTER_3D || said == GAME_CONSOLE) return said
            fromPorts(ports)?.let { return closer(it) }
            if (said != null) return said

            // Weaker port signals when the name gave no clue
            if (3389 in ports || 548 in ports || 5900 in ports) return COMPUTER
            if (53 in ports && (80 in ports || 443 in ports)) return ROUTER
            if (22 in ports) return SERVER
            if (445 in ports) return COMPUTER
            return DEVICE
        }
    }
}
