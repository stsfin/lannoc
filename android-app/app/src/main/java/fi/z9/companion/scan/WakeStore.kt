package fi.z9.companion.scan

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** A computer that was woken before. */
data class WakeEntry(val mac: String, val name: String = "")

/** The list *Used before* as text, without Android. */
object WakeLogic {
    const val KEEP = 20

    /** Puts [mac] first. An empty [name] keeps the one it had. */
    fun add(entries: List<WakeEntry>, mac: String, name: String = ""): List<WakeEntry> {
        val old = entries.firstOrNull { it.mac == mac }
        return (listOf(WakeEntry(mac, name.trim().ifEmpty { old?.name.orEmpty() })) + entries.filter { it.mac != mac }).take(KEEP)
    }

    fun write(entries: List<WakeEntry>): String =
        JSONArray().apply { entries.forEach { put(JSONObject().put("mac", it.mac).put("name", it.name)) } }.toString()

    fun read(text: String): List<WakeEntry> {
        val list = JSONArray(text)
        return (0 until list.length()).map { list.getJSONObject(it) }.map { WakeEntry(it.getString("mac"), it.optString("name")) }
    }
}

/** Keeps the addresses on this phone, nowhere else. */
object WakeStore {
    private const val PREFS = "z9_scan_prefs"
    private const val KEY = "wake_used_json"

    fun list(ctx: Context): List<WakeEntry> =
        WakeLogic.read(ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null) ?: "[]")

    fun add(ctx: Context, mac: String, name: String = "") = save(ctx, WakeLogic.add(list(ctx), mac, name))

    /** Stays at its place in the list. */
    fun rename(ctx: Context, mac: String, name: String) = save(ctx, list(ctx).map { if (it.mac == mac) it.copy(name = name.trim()) else it })

    fun remove(ctx: Context, mac: String) = save(ctx, list(ctx).filter { it.mac != mac })

    private fun save(ctx: Context, entries: List<WakeEntry>) =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, WakeLogic.write(entries)).apply()
}
