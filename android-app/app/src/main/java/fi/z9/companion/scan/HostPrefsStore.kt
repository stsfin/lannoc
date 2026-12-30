package fi.z9.companion.scan

import android.content.Context
import androidx.appcompat.app.AppCompatDelegate
import org.json.JSONObject

/** Offline local preferences for the Scan tab and app appearance. */
object HostPrefsStore {
    enum class ThemeMode(val nightMode: Int) {
        DARK(AppCompatDelegate.MODE_NIGHT_YES),
        LIGHT(AppCompatDelegate.MODE_NIGHT_NO),
        SYSTEM(AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM),
    }

    private const val PREFS = "z9_scan_prefs"
    private const val KEY_ICONS = "host_icons_json"
    private const val KEY_LABELS = "host_labels_json"
    private const val KEY_AUTO_SCAN = "auto_scan_on_open"
    private const val KEY_CUSTOM_PORTS = "custom_deep_ports"
    private const val KEY_MLAB_ALLOWED = "speed_mlab_allowed"
    private const val KEY_SPEED_SERVER = "speed_server_id"
    private const val KEY_THEME = "app_theme_mode"

    private fun readMap(ctx: Context, key: String): MutableMap<String, String> {
        val raw = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(key, null) ?: return mutableMapOf()
        return try {
            val obj = JSONObject(raw)
            val out = mutableMapOf<String, String>()
            val it = obj.keys()
            while (it.hasNext()) {
                val k = it.next()
                out[k] = obj.optString(k)
            }
            out
        } catch (_: Exception) {
            mutableMapOf()
        }
    }

    private fun writeMap(ctx: Context, key: String, map: Map<String, String>) {
        val obj = JSONObject()
        for ((k, v) in map) if (v.isNotBlank()) obj.put(k, v)
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(key, obj.toString()).apply()
    }

    fun getIcon(ctx: Context, ip: String): HostKind? {
        val name = readMap(ctx, KEY_ICONS)[ip] ?: return null
        return try { HostKind.valueOf(name) } catch (_: Exception) { null }
    }

    fun setIcon(ctx: Context, ip: String, kind: HostKind?) {
        val m = readMap(ctx, KEY_ICONS)
        if (kind == null) m.remove(ip) else m[ip] = kind.name
        writeMap(ctx, KEY_ICONS, m)
    }

    fun getLabel(ctx: Context, ip: String): String = readMap(ctx, KEY_LABELS)[ip].orEmpty()

    fun setLabel(ctx: Context, ip: String, label: String) {
        val m = readMap(ctx, KEY_LABELS)
        val clean = label.trim().take(80)
        if (clean.isEmpty()) m.remove(ip) else m[ip] = clean
        writeMap(ctx, KEY_LABELS, m)
    }

    fun isAutoScanEnabled(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_AUTO_SCAN, false)

    fun setAutoScanEnabled(ctx: Context, enabled: Boolean) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY_AUTO_SCAN, enabled).apply()
    }

    fun parsePorts(raw: String): Set<Int> =
        raw.split(Regex("[^0-9]+")).mapNotNull { it.toIntOrNull() }.filter { it in 1..65535 }.toSet()

    fun getCustomPortsRaw(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_CUSTOM_PORTS, "").orEmpty()

    fun getCustomPorts(ctx: Context): Set<Int> = parsePorts(getCustomPortsRaw(ctx))

    fun setCustomPortsRaw(ctx: Context, raw: String) {
        val clean = parsePorts(raw).sorted().joinToString(", ")
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_CUSTOM_PORTS, clean).apply()
    }

    /** The user has agreed that a speed test sends data to M-Lab, which publishes it. Off until then. */
    fun isMlabAllowed(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_MLAB_ALLOWED, false)

    fun setMlabAllowed(ctx: Context, allowed: Boolean) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(KEY_MLAB_ALLOWED, allowed).apply()
    }

    /** The id of the paired Z9 server that makes the speed test, or "" for M-Lab. */
    fun getSpeedServer(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_SPEED_SERVER, "").orEmpty()

    fun setSpeedServer(ctx: Context, id: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_SPEED_SERVER, id).apply()
    }

    fun getThemeMode(ctx: Context): ThemeMode {
        val raw = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_THEME, null) ?: return ThemeMode.DARK
        return try { ThemeMode.valueOf(raw) } catch (_: Exception) { ThemeMode.DARK }
    }

    fun setThemeMode(ctx: Context, mode: ThemeMode) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_THEME, mode.name).apply()
        AppCompatDelegate.setDefaultNightMode(mode.nightMode)
    }
}
