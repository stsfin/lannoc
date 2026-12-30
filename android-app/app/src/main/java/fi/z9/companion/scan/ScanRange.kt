package fi.z9.companion.scan

/** One device that answered. */
data class LanHost(
    val ip: String,
    val name: String = "",
    val ports: Set<Int> = emptySet(),
    val role: Role = Role.NONE,
    val latencyMs: Int? = null,
    val vendor: String = "",
    val model: String = "",
    val deviceHint: String = "",
) {
    enum class Role { NONE, THIS_PHONE, ROUTER }
}

/** The addresses to try, and whether that is only a part of the network. */
data class ScanRange(val hosts: List<String>, val label: String, val narrowed: Boolean)

/** IPv4 arithmetic of the scan, without Android. */
object Ipv4 {
    private const val SMALLEST_PREFIX = 24 // 254 addresses: more would take minutes and look like an attack

    fun number(ip: String): Int = ip.split(".").fold(0) { sum, part -> (sum shl 8) or part.toInt() }

    fun text(number: Int): String = listOf(24, 16, 8, 0).joinToString(".") { ((number ushr it) and 255).toString() }

    /** Every other address in the network of this phone. In a larger network only the 254 around the phone. */
    fun around(ip: String, prefix: Int): ScanRange {
        val used = maxOf(prefix, SMALLEST_PREFIX)
        if (used >= 32) return ScanRange(emptyList(), "$ip/32", false)
        val own = number(ip)
        val size = 1 shl (32 - used)
        val first = own and (-1 shl (32 - used))
        val usable = if (used == 31) 0..1 else 1..size - 2 // without the network and the broadcast address
        return ScanRange(usable.map { first + it }.filter { it != own }.map(::text), "${text(first)}/$used", prefix < SMALLEST_PREFIX)
    }

    fun sorted(hosts: Collection<LanHost>): List<LanHost> = hosts.sortedBy { number(it.ip).toUInt() }
}

object Ports {
    /** Tried at addresses that don't answer a ping. A refused connection shows a device too. */
    val WAKE = listOf(80, 443, 22, 445, 62078)

    /** Looked for on every device that was found. */
    val COMMON: Map<Int, String> = linkedMapOf(
        21 to "FTP", 22 to "SSH", 23 to "Telnet", 53 to "DNS", 80 to "HTTP", 443 to "HTTPS", 445 to "SMB", 548 to "AFP", 554 to "RTSP",
        631 to "IPP", 1883 to "MQTT", 3389 to "RDP", 5000 to "HTTP", 5900 to "VNC", 8006 to "Proxmox", 8009 to "Google Cast", 8080 to "HTTP", 8123 to "Home Assistant",
        8443 to "HTTPS", 9100 to "Printer", 32400 to "Plex", 62078 to "iPhone / iPad"
    )

    fun text(ports: Set<Int>): String = ports.sorted().joinToString(" · ") { p -> COMMON[p]?.let { "$p $it" } ?: "$p" }
}
