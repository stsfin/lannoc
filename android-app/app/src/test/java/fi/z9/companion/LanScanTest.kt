package fi.z9.companion

import fi.z9.companion.scan.Ipv4
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.PortState
import fi.z9.companion.scan.Ports
import fi.z9.companion.scan.ScanPackets
import fi.z9.companion.scan.probePort
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetAddress
import java.net.ServerSocket
import javax.net.SocketFactory

class LanScanTest {
    private fun bytes(vararg v: Int) = ByteArray(v.size) { v[it].toByte() }
    private fun label(s: String) = byteArrayOf(s.length.toByte()) + s.toByteArray()

    /** The answer to nameQuery: the question again, then a record that points back to its name. */
    private fun answer(ip: String, rdata: ByteArray): ByteArray {
        val q = ScanPackets.nameQuery(7, ip)
        q[2] = 0x84.toByte()
        q[7] = 1
        return q + bytes(0xC0, 12, 0, 12, 0, 1, 0, 0, 0, 60, 0, rdata.size) + rdata
    }

    @Test
    fun rangeIsTheNetworkWithoutThePhone() {
        val home = Ipv4.around("192.0.2.17", 24)
        assertEquals(253, home.hosts.size)
        assertEquals("192.0.2.1", home.hosts.first())
        assertEquals("192.0.2.254", home.hosts.last())
        assertFalse("192.0.2.17" in home.hosts)
        assertEquals("192.0.2.0/24" to false, home.label to home.narrowed)
        assertEquals(listOf("192.0.2.17"), Ipv4.around("192.0.2.18", 30).hosts)
        assertEquals(listOf("192.0.2.19"), Ipv4.around("192.0.2.18", 31).hosts)
        assertTrue(Ipv4.around("192.0.2.18", 32).hosts.isEmpty())
    }

    @Test
    fun aLargeNetworkIsCutToTheAddressesAroundThePhone() {
        val big = Ipv4.around("198.51.100.9", 16)
        assertEquals(253, big.hosts.size)
        assertEquals("198.51.100.0/24" to true, big.label to big.narrowed)
    }

    @Test
    fun hostsAreSortedByNumber() {
        val ips = listOf("203.0.113.10", "192.0.2.100", "192.0.2.9", "10.0.0.1").map { LanHost(it) }
        assertEquals(listOf("10.0.0.1", "192.0.2.9", "192.0.2.100", "203.0.113.10"), Ipv4.sorted(ips).map { it.ip })
        assertEquals("22 SSH · 80 HTTP · 4711", Ports.text(setOf(4711, 80, 22)))
    }

    @Test
    fun pingCarriesTheSequence() {
        val request = ScanPackets.echoRequest(0x0123)
        assertArrayEquals(bytes(8, 0, 0, 0, 0, 0, 1, 0x23), request.copyOf(8))
        assertNull(ScanPackets.echoReply(request, request.size))
        assertEquals(0x0123, ScanPackets.echoReply(request.also { it[0] = 0 }, request.size))
        assertNull(ScanPackets.echoReply(request, 7))
    }

    @Test
    fun namesAreReadFromAnswers() {
        val asked = "10.2.0.192.in-addr.arpa"
        val plain = label("synthetic-nas") + label("local") + bytes(0)
        assertEquals(mapOf(asked to "synthetic-nas"), ScanPackets.nameAnswers(answer("192.0.2.10", plain)))
        val pointer = label("printer") + bytes(0xC0, 12) // goes on with the name that was asked for
        assertEquals(mapOf(asked to "printer.$asked".take(60)), ScanPackets.nameAnswers(answer("192.0.2.10", pointer)))
    }

    @Test
    fun damagedAnswersGiveNothing() {
        val good = answer("192.0.2.10", label("synthetic-nas") + bytes(0))
        assertTrue(ScanPackets.nameAnswers(ScanPackets.nameQuery(1, "192.0.2.10")).isEmpty())
        for (cut in 0 until good.size - 1) assertTrue("cut at $cut", ScanPackets.nameAnswers(good.copyOf(cut)).isEmpty())
        val circle = answer("192.0.2.10", bytes(0xC0, 53)) // 53: where this pointer is
        assertEquals(53, circle.size - 2)
        assertTrue(ScanPackets.nameAnswers(circle).isEmpty())
        val controls = answer("192.0.2.10", label("a\u0007b") + bytes(0))
        assertEquals(listOf("ab"), ScanPackets.nameAnswers(controls).values.toList())
    }

    @Test
    fun netbiosGivesTheComputerName() {
        val query = ScanPackets.netbiosQuery(5)
        assertEquals(50, query.size)
        val head = query.copyOf(46).also { it[2] = 0x84.toByte() } + ByteArray(10)
        fun entry(name: String, suffix: Int, flags: Int) = name.padEnd(15).toByteArray() + bytes(suffix, flags, 0)
        val packet = head + bytes(3) + entry("WORKGROUP", 0, 0x84) + entry("SYN-PC", 0x20, 4) + entry("SYN-PC", 0, 4)
        assertEquals("SYN-PC", ScanPackets.netbiosName(packet))
        assertEquals("", ScanPackets.netbiosName(packet.copyOf(packet.size - 1)))
        assertEquals("", ScanPackets.netbiosName(query))
    }

    @Test
    fun aPortIsOpenOrRefused() {
        val port = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).use {
            assertEquals(PortState.OPEN, probePort(SocketFactory.getDefault(), "127.0.0.1", it.localPort, 2000))
            it.localPort
        }
        assertEquals(PortState.CLOSED, probePort(SocketFactory.getDefault(), "127.0.0.1", port, 2000))
    }
}
