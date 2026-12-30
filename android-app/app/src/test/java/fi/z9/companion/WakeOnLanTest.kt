package fi.z9.companion

import fi.z9.companion.scan.WakeEntry
import fi.z9.companion.scan.WakeLogic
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
    fun readsEveryWayToWriteAnAddress() {
        for (mac in listOf("00:00:5e:00:53:77", "00-00-5E-00-53-77", "00005e005377", " 0000.5e00.5377 ")) {
            assertEquals("00:00:5E:00:53:77", WakeOnLan.normalize(mac))
        }
    }

    @Test
    fun keepsWhoWasWokenLastFirst() {
        var list = WakeLogic.add(emptyList(), "00:00:5E:00:53:01", "nas-office")
        list = WakeLogic.add(list, "00:00:5E:00:53:02")
        list = WakeLogic.add(list, "00:00:5E:00:53:01")
        assertEquals(listOf(WakeEntry("00:00:5E:00:53:01", "nas-office"), WakeEntry("00:00:5E:00:53:02")), list)
        assertEquals(list, WakeLogic.read(WakeLogic.write(list)))
    }

    @Test
    fun rejectsMalformedMacs() {
        assertNull(WakeOnLan.magicPacket(""))
        assertNull(WakeOnLan.magicPacket("AA:BB:CC"))
        assertNull(WakeOnLan.magicPacket("GG:HH:II:JJ:KK:LL"))
    }
}
