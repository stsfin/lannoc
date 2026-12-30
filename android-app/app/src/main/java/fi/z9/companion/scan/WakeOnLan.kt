package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

/** Pure-Kotlin Wake-on-LAN magic packet builder and local-network UDP broadcaster. */
object WakeOnLan {
    private val main by lazy { Handler(Looper.getMainLooper()) }

    /** Parses a MAC address (e.g. `AA:BB:CC:DD:EE:FF` or `AA-BB-CC-DD-EE-FF`) into a 102-byte WoL magic packet, or null if invalid. */
    fun magicPacket(mac: String): ByteArray? {
        val hex = mac.trim().replace(":", "").replace("-", "").replace(".", "")
        if (hex.length != 12 || !hex.all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }) return null
        val macBytes = ByteArray(6) { i -> hex.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
        val pkt = ByteArray(6 + 16 * 6)
        for (i in 0 until 6) pkt[i] = 0xFF.toByte()
        for (rep in 0 until 16) {
            System.arraycopy(macBytes, 0, pkt, 6 + rep * 6, 6)
        }
        return pkt
    }

    @Suppress("DEPRECATION")
    private fun localNetwork(ctx: Context): Network? {
        val cm = ctx.getSystemService(ConnectivityManager::class.java) ?: return null
        return cm.allNetworks.firstOrNull { n ->
            val caps = cm.getNetworkCapabilities(n)
            caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN) &&
                (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
        }
    }

    /** Sends a WoL magic packet over the phone's local Wi-Fi/Ethernet network to 255.255.255.255:9 (and :7). */
    fun send(ctx: Context, mac: String, onDone: (ok: Boolean, detail: String) -> Unit) {
        val pkt = magicPacket(mac)
        if (pkt == null) {
            main.post { onDone(false, "Invalid MAC address") }
            return
        }
        val app = ctx.applicationContext
        Thread({
            try {
                val net = localNetwork(app)
                DatagramSocket().use { sock ->
                    sock.broadcast = true
                    net?.bindSocket(sock)
                    val bcast = InetAddress.getByName("255.255.255.255")
                    sock.send(DatagramPacket(pkt, pkt.size, bcast, 9))
                    sock.send(DatagramPacket(pkt, pkt.size, bcast, 7))
                }
                main.post { onDone(true, mac.uppercase()) }
            } catch (e: Exception) {
                main.post { onDone(false, e.message ?: e.javaClass.simpleName) }
            }
        }, "z9-wol").start()
    }
}
