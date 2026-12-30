package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import java.io.IOException
import java.net.InetSocketAddress
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.SocketFactory

/** One open TCP port discovered by a Deep Scan, with its service label and optional grabbed banner. */
data class DeepPort(val port: Int, val service: String, val banner: String = "")

/** Result of a per-device Deep Scan. */
data class DeepScanResult(
    val ip: String,
    val running: Boolean = false,
    val scanned: Int = 0,
    val total: Int = 0,
    val durationMs: Long = 0L,
    val ports: List<DeepPort> = emptyList(),
    val ttl: Int? = null,
    val osHint: String = "",
    val error: String = "",
)

/** Pure-Kotlin port catalog, banner cleaner, and OS hint estimator (tested on the JVM without Android). */
object DeepScanLogic {
    val PORTS: Map<Int, String> = linkedMapOf(
        21 to "FTP", 22 to "SSH", 23 to "Telnet", 25 to "SMTP", 53 to "DNS", 80 to "HTTP",
        110 to "POP3", 111 to "RPC", 135 to "MSRPC", 139 to "NetBIOS", 143 to "IMAP",
        443 to "HTTPS", 445 to "SMB", 515 to "LPD", 548 to "AFP", 554 to "RTSP",
        631 to "IPP", 636 to "LDAPS", 873 to "rsync", 993 to "IMAPS", 995 to "POP3S",
        1433 to "MSSQL", 1723 to "PPTP", 1883 to "MQTT", 2049 to "NFS", 2375 to "Docker",
        3000 to "HTTP", 3306 to "MySQL", 3389 to "RDP", 5000 to "HTTP / UPnP",
        5001 to "Synology HTTPS", 5357 to "WSDAPI", 5432 to "PostgreSQL", 5900 to "VNC",
        6379 to "Redis", 6443 to "Kubernetes", 7000 to "AirPlay", 8000 to "HTTP",
        8006 to "Proxmox", 8008 to "Google Cast", 8009 to "Google Cast", 8080 to "HTTP-Alt", 8081 to "HTTP", 8123 to "Home Assistant",
        8291 to "Winbox", 8443 to "HTTPS-Alt", 8765 to "Z9 Control Center", 8883 to "MQTTS",
        9000 to "HTTP", 9090 to "Cockpit / Web", 9100 to "Printer", 9443 to "Portainer",
        32400 to "Plex", 62078 to "iPhone / iPad",
    )

    val HTTP_PORTS = setOf(80, 3000, 5000, 8000, 8080, 8081, 8123, 8765, 9000, 9090, 32400)
    val HTTPS_PORTS = setOf(443, 5001, 6443, 8006, 8443, 9443)
    val BANNER_PORTS = setOf(21, 22, 23, 25, 110, 143, 554, 3306, 5900, 6379)

    fun serviceName(port: Int): String = PORTS[port] ?: Ports.COMMON[port] ?: "TCP"

    fun webUrl(ip: String, port: Int): String? = when (port) {
        80 -> "http://$ip"
        443 -> "https://$ip"
        in HTTP_PORTS -> "http://$ip:$port"
        in HTTPS_PORTS -> "https://$ip:$port"
        else -> null
    }

    /** Strips control bytes and trims a raw banner or HTTP response head to a single readable summary. */
    fun cleanBanner(raw: String, isHttp: Boolean): String {
        val printable = buildString {
            for (ch in raw) {
                if (ch == '\n' || ch == '\r' || ch in ' '..'~') append(ch)
            }
        }
        val lines = printable.split('\n').map { it.trim() }.filter { it.isNotEmpty() }
        if (lines.isEmpty()) return ""
        if (isHttp) {
            val status = lines.first().take(72)
            val server = lines.firstOrNull { it.startsWith("Server:", ignoreCase = true) }?.substringAfter(":")?.trim()?.take(60)
            return listOfNotNull(status, server?.let { "Server: $it" }).joinToString(" · ")
        }
        return lines.first().take(120)
    }

    /** Extracts the IPv4 TTL from `/system/bin/ping` output (e.g. `ttl=64`), or null if absent. */
    fun parsePingTtl(output: String): Int? {
        val m = Regex("\\bttl\\s*=\\s*(\\d{1,3})\\b", RegexOption.IGNORE_CASE).find(output) ?: return null
        return m.groupValues[1].toIntOrNull()?.takeIf { it in 1..255 }
    }

    /** Human-readable OS family hint derived from an observed IPv4 TTL. */
    fun ttlOsHint(ttl: Int?): String = when (ttl) {
        null -> ""
        in 1..64 -> "$ttl (Linux / Android / macOS / iOS)"
        in 65..128 -> "$ttl (Windows)"
        in 129..255 -> "$ttl (Router / Network Gear / Printer)"
        else -> ""
    }

    /** Best-effort OS / firmware hint from open ports, captured banners, optional vendor/model, and ICMP TTL. */
    fun estimateOs(ports: List<DeepPort>, ttl: Int? = null, vendor: String = "", model: String = ""): String {
        val portSet = ports.map { it.port }.toSet()
        val banners = ports.joinToString("\n") { it.banner }.lowercase()
        val meta = "$vendor $model".lowercase()
        return when {
            "rosssh" in banners || "mikrotik" in banners || "mikrotik" in meta || 8291 in portSet -> "MikroTik RouterOS"
            "openwrt" in banners || "dropbear" in banners || "openwrt" in meta -> "Linux (OpenWrt / Embedded)"
            "opnsense" in banners || "opnsense" in meta -> "OPNsense (FreeBSD)"
            "pfsense" in banners || "pfsense" in meta -> "pfSense (FreeBSD)"
            "unifi" in banners || "ubiquiti" in meta -> "UniFi OS (Linux)"
            "tp-link" in meta || "archer" in meta || "deco" in meta -> "TP-Link Router Firmware"
            "asus" in meta && (53 in portSet || 80 in portSet || 443 in portSet) -> "Asuswrt (Linux)"
            "fritz" in meta || "avm" in meta -> "FRITZ!OS (Linux)"
            "ubuntu" in banners -> "Linux (Ubuntu)"
            "debian" in banners -> "Linux (Debian)"
            "raspbian" in banners -> "Linux (Raspberry Pi OS)"
            "freebsd" in banners -> "FreeBSD / TrueNAS / OPNsense"
            "synology" in banners || "synology" in meta || 5001 in portSet -> "Synology DSM (Linux)"
            8006 in portSet -> "Proxmox VE (Linux)"
            8123 in portSet -> "Home Assistant OS (Linux)"
            62078 in portSet -> "iOS / iPadOS"
            548 in portSet || 7000 in portSet -> "macOS / Apple"
            "microsoft-iis" in banners || "windows" in banners || (3389 in portSet && (445 in portSet || 135 in portSet)) -> "Windows"
            3389 in portSet || (135 in portSet && 445 in portSet) -> "Windows"
            9100 in portSet || 631 in portSet || listOf("brother", "epson", "canon", "kyocera", "xerox", "laserjet").any { it in meta } ->
                "Printer Firmware"
            554 in portSet && 22 !in portSet && 445 !in portSet -> "IP Camera / Embedded Linux"
            "openssh" in banners || 22 in portSet -> if (ttl != null && ttl in 65..128) "Windows (OpenSSH)" else "Linux / Unix"
            ttl != null && ttl in 65..128 -> "Windows (TTL $ttl)"
            ttl != null && ttl in 129..255 -> "Router / Network Gear (TTL $ttl)"
            ttl != null && ttl in 1..64 -> "Linux / macOS / Android (TTL $ttl)"
            else -> ""
        }
    }
}

/** Runs an on-demand TCP deep port + service banner scan against a single LAN host over the phone's local Wi-Fi/Ethernet network. */
object DeepScanner {
    private const val CONNECT_TIMEOUT_MS = 650
    private const val READ_TIMEOUT_MS = 700
    private const val THREADS = 20

    private val main = Handler(Looper.getMainLooper())

    @Suppress("DEPRECATION")
    private fun localSocketFactory(ctx: Context): SocketFactory {
        val cm = ctx.getSystemService(ConnectivityManager::class.java)
        val local: Network? = cm?.allNetworks?.firstOrNull { n ->
            val caps = cm.getNetworkCapabilities(n)
            caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN) &&
                (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
        }
        return local?.socketFactory ?: SocketFactory.getDefault()
    }

    private val IPV4_RE = Regex("^\\d{1,3}(\\.\\d{1,3}){3}$")

    /** Runs a single 1-second `/system/bin/ping` to read the peer's IPv4 TTL for OS fingerprinting. */
    private fun probeTtl(ip: String): Int? {
        if (!IPV4_RE.matches(ip)) return null
        return try {
            val proc = ProcessBuilder("/system/bin/ping", "-c", "1", "-W", "1", ip)
                .redirectErrorStream(true)
                .start()
            val text = proc.inputStream.bufferedReader().use { it.readText() }
            proc.waitFor()
            DeepScanLogic.parsePingTtl(text)
        } catch (_: Exception) {
            null
        }
    }

    /** Starts a deep scan for [ip]; returns a cancel handle. [onUpdate] is always invoked on the main thread. */
    fun start(
        ctx: Context,
        ip: String,
        extraPorts: Set<Int> = emptySet(),
        vendor: String = "",
        model: String = "",
        onUpdate: (DeepScanResult) -> Unit,
    ): AtomicBoolean {
        val cancelled = AtomicBoolean(false)
        val app = ctx.applicationContext
        val allPorts = (DeepScanLogic.PORTS.keys + extraPorts).filter { it in 1..65535 }.distinct().sorted()
        val startedNs = System.nanoTime()
        main.post { onUpdate(DeepScanResult(ip = ip, running = true, scanned = 0, total = allPorts.size)) }

        Thread({
            val factory = localSocketFactory(app)
            val found = mutableListOf<DeepPort>()
            var scanned = 0
            var ttl: Int? = null
            val lock = Any()
            val pool = Executors.newFixedThreadPool(THREADS)
            try {
                val ttlTask = pool.submit(Callable { probeTtl(ip) })
                pool.invokeAll(allPorts.map { port ->
                    Callable<Unit> {
                        if (cancelled.get()) return@Callable
                        val open = probeWithBanner(factory, ip, port)
                        val snap = synchronized(lock) {
                            scanned++
                            if (open != null) found.add(open)
                            if (open != null || scanned % 8 == 0 || scanned == allPorts.size) {
                                val sorted = found.sortedBy { it.port }
                                DeepScanResult(
                                    ip = ip,
                                    running = true,
                                    scanned = scanned,
                                    total = allPorts.size,
                                    durationMs = (System.nanoTime() - startedNs) / 1_000_000L,
                                    ports = sorted,
                                    ttl = ttl,
                                    osHint = DeepScanLogic.estimateOs(sorted, ttl, vendor, model),
                                )
                            } else null
                        }
                        if (snap != null && !cancelled.get()) main.post { onUpdate(snap) }
                    }
                }).forEach { it.get() }
                ttl = try { ttlTask.get() } catch (_: Exception) { null }
                val finalSorted = synchronized(lock) { found.sortedBy { it.port } }
                val result = DeepScanResult(
                    ip = ip,
                    running = false,
                    scanned = scanned,
                    total = allPorts.size,
                    durationMs = (System.nanoTime() - startedNs) / 1_000_000L,
                    ports = finalSorted,
                    ttl = ttl,
                    osHint = DeepScanLogic.estimateOs(finalSorted, ttl, vendor, model),
                )
                if (!cancelled.get()) main.post { onUpdate(result) }
            } catch (e: Exception) {
                if (!cancelled.get()) {
                    main.post {
                        onUpdate(
                            DeepScanResult(
                                ip = ip,
                                running = false,
                                scanned = scanned,
                                total = allPorts.size,
                                durationMs = (System.nanoTime() - startedNs) / 1_000_000L,
                                ports = synchronized(lock) { found.sortedBy { it.port } },
                                error = e.message ?: e.javaClass.simpleName,
                            )
                        )
                    }
                }
            } finally {
                pool.shutdownNow()
            }
        }, "z9-deep-scan").start()
        return cancelled
    }

    private fun probeWithBanner(factory: SocketFactory, ip: String, port: Int): DeepPort? {
        val sock = try {
            factory.createSocket()
        } catch (_: IOException) {
            return null
        }
        return try {
            sock.connect(InetSocketAddress(ip, port), CONNECT_TIMEOUT_MS)
            var banner = ""
            val isHttp = port in DeepScanLogic.HTTP_PORTS
            if (isHttp || port in DeepScanLogic.BANNER_PORTS) {
                try {
                    sock.soTimeout = READ_TIMEOUT_MS
                    if (isHttp) {
                        sock.getOutputStream().write("HEAD / HTTP/1.0\r\nHost: $ip\r\nConnection: close\r\n\r\n".toByteArray(Charsets.US_ASCII))
                        sock.getOutputStream().flush()
                    }
                    val buf = ByteArray(512)
                    val n = sock.getInputStream().read(buf)
                    if (n > 0) banner = DeepScanLogic.cleanBanner(String(buf, 0, n, Charsets.ISO_8859_1), isHttp)
                } catch (_: IOException) {
                    // Port is open even if the service sent no immediate banner.
                }
            }
            DeepPort(port = port, service = DeepScanLogic.serviceName(port), banner = banner)
        } catch (_: IOException) {
            null
        } finally {
            try { sock.close() } catch (_: IOException) {}
        }
    }
}
