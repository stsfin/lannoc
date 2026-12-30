package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import fi.z9.companion.R
import fi.z9.companion.explain
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

/** Pure-Kotlin Wake-on-LAN magic packet builder and local-network UDP broadcaster. */
object WakeOnLan {
    private val main by lazy { Handler(Looper.getMainLooper()) }

    /** `AA:BB:CC:DD:EE:FF` for an address with colons, dashes, dots, spaces or nothing in between, or null if it is none. */
    fun normalize(mac: String): String? {
        val hex = mac.filterNot { it in ":-. " }.uppercase()
        if (hex.length != 12 || !hex.all { it in '0'..'9' || it in 'A'..'F' }) return null
        return hex.chunked(2).joinToString(":")
    }

    /** The 102 bytes that wake the network card with this address, or null if it is no address. */
    fun magicPacket(mac: String): ByteArray? {
        val hex = normalize(mac)?.replace(":", "") ?: return null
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
            main.post { onDone(false, ctx.getString(R.string.wake_bad_mac)) }
            return
        }
        val app = ctx.applicationContext
        val net = localNetwork(app)
        if (net == null) { // over mobile data it would reach nothing
            main.post { onDone(false, ctx.getString(R.string.wake_no_wifi)) }
            return
        }
        Thread({
            try {
                DatagramSocket().use { sock ->
                    sock.broadcast = true
                    net.bindSocket(sock)
                    val bcast = InetAddress.getByName("255.255.255.255")
                    sock.send(DatagramPacket(pkt, pkt.size, bcast, 9))
                    sock.send(DatagramPacket(pkt, pkt.size, bcast, 7))
                }
                main.post { onDone(true, normalize(mac).orEmpty()) }
            } catch (e: Exception) {
                main.post { onDone(false, e.explain(app)) }
            }
        }, "z9-wol").start()
    }
}
