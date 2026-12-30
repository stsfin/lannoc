package fi.z9.companion

import fi.z9.companion.scan.WakeOnLan
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class WakeOnLanTest {
    @Test
    fun buildsValid102ByteMagicPacket() {
        val pkt = WakeOnLan.magicPacket("AA:BB:CC:11:22:33")
        assertNotNull(pkt)
        assertEquals(102, pkt!!.size)
        for (i in 0 until 6) assertEquals(0xFF.toByte(), pkt[i])
        val expected = byteArrayOf(0xAA.toByte(), 0xBB.toByte(), 0xCC.toByte(), 0x11, 0x22, 0x33)
        for (rep in 0 until 16) {
            for (b in 0 until 6) {
                assertEquals(expected[b], pkt[6 + rep * 6 + b])
            }
        }
        assertNotNull(WakeOnLan.magicPacket("aa-bb-cc-11-22-33"))
    }

    @Test
    fun rejectsMalformedMacs() {
        assertNull(WakeOnLan.magicPacket(""))
        assertNull(WakeOnLan.magicPacket("AA:BB:CC"))
        assertNull(WakeOnLan.magicPacket("GG:HH:II:JJ:KK:LL"))
    }
}
