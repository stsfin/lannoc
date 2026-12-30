package fi.z9.companion.scan

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import org.json.JSONArray
import org.json.JSONObject

/** What the test went over. SERVER: a Z9 server measured its own line. */
enum class SpeedNet { WIFI, MOBILE, CABLE, SERVER, OTHER }

/** One finished speed test. [by] is the name of the Z9 server that measured, or "". */
data class SpeedResult(
    val at: Long,
    val net: SpeedNet,
    val downloadMbps: Double?,
    val uploadMbps: Double?,
    val latencyMs: Double?,
    val by: String = "",
)

/** The list of the last results as text, without Android. */
object SpeedHistoryLogic {
    const val KEEP = 10

    fun add(results: List<SpeedResult>, next: SpeedResult): List<SpeedResult> = (listOf(next) + results).take(KEEP)

    fun write(results: List<SpeedResult>): String {
        val list = JSONArray()
        for (r in results) {
            list.put(JSONObject().put("at", r.at).put("net", r.net.name).put("down", r.downloadMbps).put("up", r.uploadMbps).put("ms", r.latencyMs).put("by", r.by))
        }
        return list.toString()
    }

    fun read(text: String): List<SpeedResult> {
        val list = JSONArray(text)
        return (0 until list.length()).map { list.getJSONObject(it) }.map { o ->
            fun number(key: String) = o.optDouble(key).takeIf { !it.isNaN() }
            SpeedResult(
                at = o.getLong("at"),
                net = SpeedNet.entries.firstOrNull { it.name == o.optString("net") } ?: SpeedNet.OTHER,
                downloadMbps = number("down"),
                uploadMbps = number("up"),
                latencyMs = number("ms"),
                by = o.optString("by"),
            )
        }
    }
}

/** Keeps the last results on this phone, nowhere else. */
object SpeedHistory {
    private const val PREFS = "z9_scan_prefs"
    private const val KEY = "speed_history_json"

    fun list(ctx: Context): List<SpeedResult> =
        SpeedHistoryLogic.read(ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null) ?: "[]")

    fun add(ctx: Context, result: SpeedResult) {
        val text = SpeedHistoryLogic.write(SpeedHistoryLogic.add(list(ctx), result))
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, text).apply()
    }

    fun clear(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(KEY).apply()

    /** The network that the phone uses now, also below a VPN. */
    fun currentNet(ctx: Context): SpeedNet {
        val cm = ctx.getSystemService(ConnectivityManager::class.java)
        val caps = cm.getNetworkCapabilities(cm.activeNetwork) ?: return SpeedNet.OTHER
        return when {
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> SpeedNet.WIFI
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> SpeedNet.MOBILE
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> SpeedNet.CABLE
            else -> SpeedNet.OTHER
        }
    }
}
