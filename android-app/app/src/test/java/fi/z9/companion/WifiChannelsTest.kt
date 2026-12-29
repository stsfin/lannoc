package fi.z9.companion

import fi.z9.companion.scan.HeardWifi
import fi.z9.companion.scan.WifiBand
import fi.z9.companion.scan.WifiChannels
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class WifiChannelsTest {
    private fun wifi(mhz: Int, dbm: Int, width: Int = 20, center: Int = 0) = HeardWifi("Synthetic", "02:00:00:00:00:01", mhz, dbm, width, center)

    @Test
    fun frequenciesGiveBandAndChannel() {
        val expected = mapOf(2412 to 1, 2437 to 6, 2472 to 13, 2484 to 14, 5180 to 36, 5500 to 100, 5745 to 149, 5935 to 2, 5955 to 1, 6435 to 97)
        for ((mhz, channel) in expected) assertEquals("$mhz", channel, wifi(mhz, -50).channel)
        assertEquals(listOf(WifiBand.GHZ24, WifiBand.GHZ5, WifiBand.GHZ6), listOf(2484, 5895, 5935).map { WifiBand.of(it) })
        assertNull(WifiBand.of(60480))
        assertEquals(0, wifi(60480, -50).channel)
    }

    @Test
    fun signalInPercent() {
        assertEquals(listOf(100, 100, 60, 0, 0), listOf(-30, -50, -70, -100, -120).map(WifiChannels::percent))
    }

    @Test
    fun aNetworkReachesIntoTheChannelsBesideIt() {
        val load = WifiChannels.load(WifiBand.GHZ24, listOf(wifi(2437, -50)))
        assertEquals(listOf(0, 0, 25, 50, 75, 100, 75, 50, 25, 0), (1..10).map { load[it] })
    }

    @Test
    fun aWideNetworkFillsAllItsChannels() {
        val load = WifiChannels.load(WifiBand.GHZ5, listOf(wifi(5180, -50, 80, 5210)))
        assertEquals(listOf(100, 100, 100, 100, 0), listOf(36, 40, 44, 48, 52).map { load[it] })
    }

    @Test
    fun theGraphShowsWhereNetworksAre() {
        assertEquals(2397..2487, WifiChannels.span(WifiBand.GHZ24, listOf(wifi(2437, -50))))
        assertEquals(5110..5310, WifiChannels.span(WifiBand.GHZ5, listOf(wifi(5180, -50, 80, 5210))))
        assertEquals(5160..5765, WifiChannels.span(WifiBand.GHZ5, listOf(wifi(5180, -50), wifi(5745, -50))))
        assertEquals(5170..5190, wifi(5180, -50, 20, 5210).usedMhz)
    }

    @Test
    fun theQuietestChannelIsProposed() {
        assertNull(WifiChannels.best(WifiBand.GHZ24, listOf(wifi(5180, -50))))
        assertEquals(11, WifiChannels.best(WifiBand.GHZ24, listOf(wifi(2412, -50), wifi(2437, -80))))
        val low = listOf(36, 40, 44, 48).map { wifi(5000 + it * 5, -60) }
        assertEquals(36, WifiChannels.best(WifiBand.GHZ5, low))
        assertEquals(153, WifiChannels.best(WifiBand.GHZ5, low + wifi(5745, -60)))
        assertEquals(21, WifiChannels.best(WifiBand.GHZ6, listOf(wifi(5975, -50))))
    }
}
