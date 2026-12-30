package fi.z9.companion.scan

import android.net.Network
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.SocketTimeoutException
import java.net.URI
import javax.net.SocketFactory

/** Manufacturer, model, and friendly name learned from a device's UPnP/SSDP XML description (no MAC address needed). */
data class SsdpDeviceInfo(
    val friendlyName: String = "",
    val manufacturer: String = "",
    val model: String = "",
    val deviceType: String = "",
)

/** Pure-Kotlin SSDP M-SEARCH packet builder, response header parser, and UPnP XML extractor (tested on the JVM). */
object SsdpLogic {
    const val GROUP = "239.255.255.250"
    const val PORT = 1900

    val M_SEARCH: ByteArray = (
        "M-SEARCH * HTTP/1.1\r\n" +
            "HOST: 239.255.255.250:1900\r\n" +
            "MAN: \"ssdp:discover\"\r\n" +
            "MX: 2\r\n" +
            "ST: ssdp:all\r\n\r\n"
        ).toByteArray(Charsets.US_ASCII)

    /** Extracts the http:// LOCATION URL from an SSDP response packet, or null if absent/unsafe. */
    fun locationFromResponse(text: String): String? {
        for (line in text.split('\n')) {
            val idx = line.indexOf(':')
            if (idx <= 0) continue
            val key = line.substring(0, idx).trim()
            if (key.equals("LOCATION", ignoreCase = true)) {
                val url = line.substring(idx + 1).trim()
                if (url.startsWith("http://", ignoreCase = true)) return url
            }
        }
        return null
    }

    /** Extracts the first non-empty XML tag value from a UPnP device description document. */
    private fun xmlTag(xml: String, tag: String): String {
        val m = Regex("<$tag\\b[^>]*>([^<]{1,160})</$tag>", RegexOption.IGNORE_CASE).find(xml) ?: return ""
        return m.groupValues[1]
            .replace("&amp;", "&")
            .replace("&lt;", "<")
            .replace("&gt;", ">")
            .replace("&quot;", "\"")
            .replace("&#39;", "'")
            .trim()
    }

    fun parseDescriptionXml(xml: String): SsdpDeviceInfo {
        val rawType = xmlTag(xml, "deviceType")
        val shortType = rawType.split(':').getOrNull(3)?.trim().orEmpty()
        val modelName = xmlTag(xml, "modelName")
        val modelNum = xmlTag(xml, "modelNumber")
        val model = when {
            modelName.isNotEmpty() && modelNum.isNotEmpty() && !modelName.contains(modelNum, ignoreCase = true) ->
                "$modelName $modelNum".take(80)
            modelName.isNotEmpty() -> modelName.take(80)
            else -> modelNum.take(80)
        }
        return SsdpDeviceInfo(
            friendlyName = xmlTag(xml, "friendlyName").take(80),
            manufacturer = xmlTag(xml, "manufacturer").take(80),
            model = model,
            deviceType = shortType.take(60),
        )
    }

    /** Extracts an HTML <title> from a local HTTP response body (for routers, printers, Proxmox, etc.). */
    fun extractHtmlTitle(html: String): String {
        val m = Regex("<title\\b[^>]*>([^<]{1,120})</title>", RegexOption.IGNORE_CASE).find(html) ?: return ""
        return m.groupValues[1]
            .replace(Regex("\\s+"), " ")
            .replace("&amp;", "&")
            .replace("&ndash;", "-")
            .replace("&mdash;", "-")
            .trim()
            .take(80)
    }
}

/** Sends SSDP M-SEARCH over the phone's local Wi-Fi/Ethernet network and fetches tiny local UPnP XML descriptions. */
object SsdpDiscovery {
    private const val LISTEN_MS = 1800L
    private const val FETCH_TIMEOUT_MS = 900
    private const val MAX_XML_BYTES = 16384
    private const val ONE_DEVICE_MS = 3000L // a device that sends byte by byte must not hold the scan up

    fun discover(network: Network, stopped: () -> Boolean, onDevice: (ip: String, info: SsdpDeviceInfo) -> Unit) {
        val locations = LinkedHashMap<String, String>()
        try {
            DatagramSocket().use { socket ->
                network.bindSocket(socket)
                val dest = InetSocketAddress(InetAddress.getByName(SsdpLogic.GROUP), SsdpLogic.PORT)
                repeat(2) {
                    try {
                        socket.send(DatagramPacket(SsdpLogic.M_SEARCH, SsdpLogic.M_SEARCH.size, dest))
                    } catch (_: IOException) {}
                }
                val until = System.currentTimeMillis() + LISTEN_MS
                val buf = ByteArray(2048)
                while (!stopped()) {
                    val left = until - System.currentTimeMillis()
                    if (left <= 0) break
                    socket.soTimeout = left.coerceAtMost(300L).toInt() // looks at the stop button in between
                    val pkt = DatagramPacket(buf, buf.size)
                    try {
                        socket.receive(pkt)
                    } catch (_: SocketTimeoutException) {
                        continue
                    } catch (_: IOException) {
                        continue
                    }
                    val ip = pkt.address?.hostAddress.orEmpty()
                    if (ip.isEmpty() || ip in locations) continue
                    val loc = SsdpLogic.locationFromResponse(String(buf, 0, pkt.length, Charsets.ISO_8859_1))
                    if (loc != null) locations[ip] = loc
                }
            }
        } catch (_: Exception) {
            return
        }

        val factory = network.socketFactory
        for ((ip, url) in locations) {
            if (stopped()) return
            val xml = fetchLocalHttp(factory, ip, url) ?: continue
            val info = SsdpLogic.parseDescriptionXml(xml)
            if (info.friendlyName.isNotEmpty() || info.manufacturer.isNotEmpty() || info.model.isNotEmpty()) {
                onDevice(ip, info)
            }
        }
    }

    /** Fetches a small HTTP GET response only if the URL points back to [expectedIp] (never leaves the LAN). */
    private fun fetchLocalHttp(factory: SocketFactory, expectedIp: String, url: String): String? {
        val uri = try { URI(url) } catch (_: Exception) { return null }
        if (!uri.scheme.equals("http", ignoreCase = true) || uri.host != expectedIp) return null
        val port = if (uri.port > 0) uri.port else 80
        val path = (uri.rawPath?.ifEmpty { "/" } ?: "/") + (uri.rawQuery?.let { "?$it" } ?: "")
        val sock = try { factory.createSocket() } catch (_: IOException) { return null }
        return try {
            sock.connect(InetSocketAddress(expectedIp, port), FETCH_TIMEOUT_MS)
            sock.soTimeout = FETCH_TIMEOUT_MS
            sock.getOutputStream().write(
                "GET $path HTTP/1.0\r\nHost: $expectedIp:$port\r\nConnection: close\r\n\r\n".toByteArray(Charsets.US_ASCII)
            )
            sock.getOutputStream().flush()
            val input = sock.getInputStream()
            val out = ByteArray(MAX_XML_BYTES)
            var total = 0
            val until = System.currentTimeMillis() + ONE_DEVICE_MS
            while (total < MAX_XML_BYTES && System.currentTimeMillis() < until) {
                val n = input.read(out, total, MAX_XML_BYTES - total)
                if (n <= 0) break
                total += n
            }
            val raw = String(out, 0, total, Charsets.UTF_8)
            val bodyIdx = raw.indexOf("\r\n\r\n")
            if (bodyIdx >= 0) raw.substring(bodyIdx + 4) else raw
        } catch (_: IOException) {
            null
        } finally {
            try { sock.close() } catch (_: IOException) {}
        }
    }
}
