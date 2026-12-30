package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import fi.z9.companion.explain
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.SocketTimeoutException
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Looks for devices in the Wi-Fi (or cable) network the phone is in. Everything goes out over that network, also while a VPN is on.
 * One scan at a time for the whole app, so that turning the phone does not end it.
 */
object LanScanner {
    enum class Step { IDLE, SEARCHING, PORTS, DONE, STOPPED, NO_NETWORK, FAILED }

    data class State(
        val step: Step = Step.IDLE,
        val network: String = "",
        val narrowed: Boolean = false,
        val pingRefused: Boolean = false,
        val hosts: List<LanHost> = emptyList(),
        val error: String = "",
    ) {
        val running get() = step == Step.SEARCHING || step == Step.PORTS
    }

    private const val THREADS = 48
    private const val WAKE_TIMEOUT_MS = 500
    private const val PORT_TIMEOUT_MS = 800
    private const val NAMES_WAIT_MS = 2000L
    private const val MDNS_GROUP = "224.0.0.251"

    private val main = Handler(Looper.getMainLooper())
    private val found = HashMap<String, LanHost>()
    private var stop = AtomicBoolean(true)

    @Volatile
    var state = State()
        private set

    /** Called on the main thread after each change. */
    var onChange: (() -> Unit)? = null

    private val tell = Runnable { onChange?.invoke() }

    fun start(ctx: Context) {
        if (state.running) return
        val app = ctx.applicationContext
        val mine = AtomicBoolean(false)
        stop = mine
        synchronized(found) { found.clear() }
        update { State(Step.SEARCHING) }
        Thread({
            try {
                scan(app, mine)
            } catch (e: Exception) {
                update { it.copy(step = Step.FAILED, error = e.explain(app)) }
            }
        }, "z9-lan-scan").start()
    }

    fun stop() = stop.set(true)

    @Synchronized
    private fun update(change: (State) -> State) {
        state = change(state)
        main.removeCallbacks(tell)
        main.post(tell)
    }

    private fun note(ip: String, change: (LanHost) -> LanHost) {
        synchronized(found) { // with the update: otherwise an older list could replace a newer one
            found[ip] = change(found[ip] ?: LanHost(ip))
            val all = Ipv4.sorted(found.values)
            update { it.copy(hosts = all) }
        }
    }

    @Suppress("DEPRECATION") // allNetworks: the replacement only tells about networks one after another
    private fun localNetwork(cm: ConnectivityManager): Pair<Network, LinkProperties>? = cm.allNetworks.firstNotNullOfOrNull { n ->
        val caps = cm.getNetworkCapabilities(n)
        val link = cm.getLinkProperties(n)
        val local = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN) &&
            (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
        if (local && link != null && link.linkAddresses.any { it.address is Inet4Address }) n to link else null
    }

    /** The network that a scan would look through, or null without one. */
    fun network(ctx: Context): String? {
        val link = localNetwork(ctx.getSystemService(ConnectivityManager::class.java))?.second ?: return null
        val own = link.linkAddresses.first { it.address is Inet4Address }
        return Ipv4.around(own.address.hostAddress.orEmpty(), own.prefixLength).label
    }

    private fun scan(app: Context, stop: AtomicBoolean) {
        val (network, link) = localNetwork(app.getSystemService(ConnectivityManager::class.java))
            ?: return update { it.copy(step = Step.NO_NETWORK) }
        val own = link.linkAddresses.first { it.address is Inet4Address }
        val ownIp = own.address.hostAddress.orEmpty()
        val range = Ipv4.around(ownIp, own.prefixLength)
        val router = link.routes.firstOrNull { it.isDefaultRoute && it.gateway is Inet4Address }?.gateway?.hostAddress
        fun seen(ip: String, ms: Int? = null) = note(ip) {
            it.copy(
                role = if (ip == router) LanHost.Role.ROUTER else it.role,
                latencyMs = it.latencyMs ?: ms,
            )
        }

        update { it.copy(network = range.label, narrowed = range.narrowed) }
        note(ownIp) { it.copy(role = LanHost.Role.THIS_PHONE, latencyMs = 0) }

        val pool = Executors.newFixedThreadPool(THREADS)
        try {
            val answered = try {
                ping(network, range.hosts, stop, ::seen)
            } catch (_: ErrnoException) { // some phones allow no ping sockets: the ports have to do, and the page says so
                update { it.copy(pingRefused = true) }
                emptySet()
            }
            val sockets = network.socketFactory
            pool.invokeAll((range.hosts - answered).map { ip ->
                Callable<Unit> {
                    for (port in Ports.WAKE) {
                        if (stop.get()) break
                        val t0 = System.nanoTime()
                        if (probePort(sockets, ip, port, WAKE_TIMEOUT_MS) != PortState.SILENT) {
                            val ms = ((System.nanoTime() - t0) / 1_000_000L).toInt().coerceAtLeast(1)
                            seen(ip, ms)
                            break
                        }
                    }
                }
            }).forEach { it.get() }
            if (!stop.get()) {
                update { it.copy(step = Step.PORTS) }
                val others = synchronized(found) { found.keys.filter { it != ownIp } }
                val names = pool.submit(Runnable { askNames(network, link, others) })
                val ssdp = pool.submit(Runnable {
                    SsdpDiscovery.discover(network, stop::get) { ip, info ->
                        if (ip != ownIp && !stop.get()) {
                            note(ip) {
                                it.copy(
                                    name = it.name.ifEmpty { info.friendlyName },
                                    vendor = it.vendor.ifEmpty { info.manufacturer },
                                    model = it.model.ifEmpty { info.model },
                                    deviceHint = it.deviceHint.ifEmpty { info.deviceType },
                                )
                            }
                        }
                    }
                })
                pool.invokeAll(others.flatMap { ip ->
                    Ports.COMMON.keys.map { port ->
                        Callable<Unit> {
                            if (!stop.get() && probePort(sockets, ip, port, PORT_TIMEOUT_MS) == PortState.OPEN) note(ip) { it.copy(ports = it.ports + port) }
                        }
                    }
                }).forEach { it.get() }
                names.get()
                ssdp.get()
            }
        } finally {
            pool.shutdownNow()
        }
        update { it.copy(step = if (stop.get()) Step.STOPPED else Step.DONE) }
    }

    /** Pings all addresses over one socket, twice. The sequence number says which address has answered. */
    private fun ping(network: Network, hosts: List<String>, stop: AtomicBoolean, seen: (String, Int?) -> Unit): Set<String> {
        val answered = HashSet<String>()
        val sentNs = LongArray(hosts.size)
        val socket = Os.socket(OsConstants.AF_INET, OsConstants.SOCK_DGRAM, OsConstants.IPPROTO_ICMP)
        try {
            network.bindSocket(socket)
            val buf = ByteArray(256)
            fun listen(untilMs: Long) {
                while (!stop.get()) {
                    val left = untilMs - System.currentTimeMillis()
                    val poll = StructPollfd().apply {
                        fd = socket
                        events = OsConstants.POLLIN.toShort()
                    }
                    if (Os.poll(arrayOf(poll), maxOf(0L, left).toInt()) == 0) return
                    try {
                        val sequence = ScanPackets.echoReply(buf, Os.recvfrom(socket, buf, 0, buf.size, 0, null))
                        val ip = sequence?.let(hosts::getOrNull)
                        if (ip != null && answered.add(ip)) {
                            val started = sentNs.getOrElse(sequence) { 0L }
                            val ms = if (started > 0L) ((System.nanoTime() - started) / 1_000_000L).toInt().coerceAtLeast(1) else null
                            seen(ip, ms)
                        }
                    } catch (_: ErrnoException) {
                        // the network reports that one of the addresses can't be reached: go on with the others
                    }
                    if (left <= 0) return
                }
            }
            for (wait in listOf(700L, 1200L)) {
                hosts.forEachIndexed { i, ip ->
                    if (stop.get() || ip in answered) return@forEachIndexed
                    val packet = ScanPackets.echoRequest(i)
                    try {
                        sentNs[i] = System.nanoTime()
                        Os.sendto(socket, packet, 0, packet.size, 0, InetAddress.getByName(ip), 0)
                    } catch (_: ErrnoException) {
                        // as above, or the queue is full: this address gets its second try
                    }
                    listen(System.currentTimeMillis() + 2) // not all at once: a home router drops a flood
                }
                listen(System.currentTimeMillis() + wait)
            }
        } finally {
            Os.close(socket)
        }
        return answered
    }

    /** Asks for names: the devices themselves (mDNS, NetBIOS) and the DNS server of the network, if that is a local one. */
    private fun askNames(network: Network, link: LinkProperties, hosts: List<String>) {
        val byReverse = hosts.associateBy(ScanPackets::reverseName)
        val servers = link.dnsServers.filter { it is Inet4Address && it.isSiteLocalAddress }.map { InetSocketAddress(it, 53) } +
            InetSocketAddress(InetAddress.getByName(MDNS_GROUP), 5353)
        DatagramSocket().use { socket ->
            network.bindSocket(socket)
            fun send(data: ByteArray, to: InetSocketAddress) {
                try {
                    socket.send(DatagramPacket(data, data.size, to))
                } catch (_: IOException) {
                    // a name is an extra: the device stays in the list with its address
                }
            }
            hosts.forEachIndexed { i, ip ->
                servers.forEach { send(ScanPackets.nameQuery(i + 1, ip), it) }
                send(ScanPackets.netbiosQuery(i + 1), InetSocketAddress(ip, 137))
            }
            val until = System.currentTimeMillis() + NAMES_WAIT_MS
            val buf = ByteArray(4096)
            while (true) {
                val left = until - System.currentTimeMillis()
                if (left <= 0) return
                socket.soTimeout = left.toInt()
                val packet = DatagramPacket(buf, buf.size)
                try {
                    socket.receive(packet)
                } catch (_: SocketTimeoutException) {
                    return
                } catch (_: IOException) {
                    continue // "port unreachable" of a device without names
                }
                val data = buf.copyOf(packet.length)
                val from = packet.address?.hostAddress.orEmpty()
                val names = if (packet.port == 137) mapOf(from to ScanPackets.netbiosName(data))
                else ScanPackets.nameAnswers(data).mapNotNull { (reverse, name) -> byReverse[reverse]?.let { it to name } }.toMap()
                for ((ip, name) in names) {
                    if (ip in hosts && name.isNotEmpty()) note(ip) { if (it.name.isEmpty()) it.copy(name = name) else it }
                }
            }
        }
    }
}
