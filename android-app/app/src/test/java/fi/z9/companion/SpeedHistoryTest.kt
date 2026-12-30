package fi.z9.companion

import fi.z9.companion.scan.SpeedHistoryLogic
import fi.z9.companion.scan.SpeedNet
import fi.z9.companion.scan.SpeedResult
import org.junit.Assert.assertEquals
import org.junit.Test

class SpeedHistoryTest {
    @Test
    fun keepsTheLastTenNewestFirst() {
        var list = emptyList<SpeedResult>()
        for (i in 1L..12L) list = SpeedHistoryLogic.add(list, SpeedResult(i, SpeedNet.WIFI, 90.0, 40.0, 12.0))
        assertEquals((12L downTo 3L).toList(), list.map { it.at })
    }

    @Test
    fun readsWhatItWrote() {
        val list = listOf(
            SpeedResult(1798629481000, SpeedNet.MOBILE, 38.5, 39.2, 31.0),
            SpeedResult(1798629480000, SpeedNet.SERVER, 412.3, 98.1, null, "Head office"),
        )
        assertEquals(list, SpeedHistoryLogic.read(SpeedHistoryLogic.write(list)))
        assertEquals(emptyList<SpeedResult>(), SpeedHistoryLogic.read("[]"))
    }
}
