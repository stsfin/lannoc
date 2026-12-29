package fi.z9.companion.scan

import java.io.IOException
import java.net.InetSocketAddress
import javax.net.SocketFactory

enum class PortState { OPEN, CLOSED, SILENT }

/** Tries to connect, and hangs up at once. CLOSED: a device is there, but refuses this port. */
fun probePort(sockets: SocketFactory, ip: String, port: Int, timeoutMs: Int): PortState = try {
    sockets.createSocket().use { it.connect(InetSocketAddress(ip, port), timeoutMs) }
    PortState.OPEN
} catch (e: IOException) {
    if (e.message.orEmpty().contains("refused", ignoreCase = true)) PortState.CLOSED else PortState.SILENT
}
