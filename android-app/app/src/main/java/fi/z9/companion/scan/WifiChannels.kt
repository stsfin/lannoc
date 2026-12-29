package fi.z9.companion.scan

/** One Wi-Fi network as the phone hears it. [centerMhz] is the middle of all channels it uses, 0 when unknown. */
data class HeardWifi(val name: String, val bssid: String, val mhz: Int, val dbm: Int, val widthMhz: Int = 20, val centerMhz: Int = 0) {
    val band: WifiBand? get() = WifiBand.of(mhz)
    val channel: Int get() = band?.channel(mhz) ?: 0

    /** From where to where it sends. */
    val usedMhz: IntRange
        get() {
            val middle = if (widthMhz > 20 && centerMhz > 0) centerMhz else mhz
            return middle - widthMhz / 2..middle + widthMhz / 2
        }
}

enum class WifiBand(val label: String, private val zeroMhz: Int, private val range: IntRange) {
    GHZ24("2.4 GHz", 2407, 2412..2484),
    GHZ5("5 GHz", 5000, 5160..5895),
    GHZ6("6 GHz", 5950, 5935..7115);

    fun channel(mhz: Int): Int = if (mhz == 2484) 14 else if (mhz == 5935) 2 else (mhz - zeroMhz) / 5
    fun mhz(channel: Int): Int = zeroMhz + channel * 5

    companion object {
        fun of(mhz: Int): WifiBand? = entries.firstOrNull { mhz in it.range }
    }
}

/** How busy the channels are, without Android. The same idea as the Wi-Fi radar of the server (modules/iot/z9_wifi_radar.py). */
object WifiChannels {
    private const val NARROWEST_MHZ = 200
    private val ALWAYS_5 = listOf(36, 40, 44, 48)
    private val NOT_EVERYWHERE_5 = listOf(149, 153, 157, 161) // not allowed in every country: only proposed where somebody uses them

    private val SHOWN = mapOf(
        WifiBand.GHZ24 to (1..13).toList(),
        WifiBand.GHZ5 to (36..64 step 4) + (100..144 step 4) + (149..165 step 4),
        WifiBand.GHZ6 to (1..233 step 4).toList(),
    )

    fun shown(band: WifiBand): List<Int> = SHOWN.getValue(band)

    /** The part of the band to draw, in MHz: all of 2.4 GHz, and of the wide bands only where networks are. */
    fun span(band: WifiBand, heard: List<HeardWifi>): IntRange {
        if (band == WifiBand.GHZ24 || heard.isEmpty()) return band.mhz(shown(band).first()) - 15..band.mhz(shown(band).last()) + 15
        val low = heard.minOf { it.usedMhz.first } - 10
        val high = heard.maxOf { it.usedMhz.last } + 10
        val more = maxOf(0, NARROWEST_MHZ - (high - low)) / 2
        return low - more..high + more
    }

    /** -50 dBm and better is 100 %, -100 dBm is 0 %. */
    fun percent(dbm: Int): Int = ((dbm + 100) * 2).coerceIn(0, 100)

    /** The load of each channel of the band: the signals of all networks that reach into it, added up. */
    fun load(band: WifiBand, heard: List<HeardWifi>): Map<Int, Int> {
        val inBand = heard.filter { it.band == band }
        return SHOWN.getValue(band).associateWith { channel -> inBand.sumOf { percent(it.dbm) * overlap(it, band.mhz(channel)) }.toInt() }
    }

    /** The part of a 20 MHz channel, from 0 to 1, that this network covers. */
    private fun overlap(wifi: HeardWifi, channelMhz: Int): Double {
        val low = maxOf(wifi.usedMhz.first, channelMhz - 10)
        val high = minOf(wifi.usedMhz.last, channelMhz + 10)
        return maxOf(0, high - low) / 20.0
    }

    /** The quietest of the channels that are worth choosing, or null where nothing was heard and nothing can be said. */
    fun best(band: WifiBand, heard: List<HeardWifi>): Int? {
        val used = heard.filter { it.band == band }
        if (used.isEmpty()) return null
        val load = load(band, heard)
        val choice = when (band) {
            WifiBand.GHZ24 -> listOf(1, 6, 11)
            WifiBand.GHZ5 -> ALWAYS_5 + if (used.any { it.channel >= 149 }) NOT_EVERYWHERE_5 else emptyList()
            WifiBand.GHZ6 -> (5..93 step 16).toList() // those that devices look for first, and that are open everywhere
        }
        return choice.minByOrNull { load.getValue(it) }
    }
}
