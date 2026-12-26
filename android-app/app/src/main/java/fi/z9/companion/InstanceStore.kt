package fi.z9.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap

data class Z9Instance(
    val id: String,
    val name: String,
    val url: String,
    val certSha256: String,
    val token: String,
    val deviceId: String,
    val revoked: Boolean = false,
)

object InstanceStore {
    private const val PREFS = "z9_companion_prefs"
    private const val KEY_INSTANCES = "instances_json"

    val liveState = ConcurrentHashMap<String, String>()

    @Synchronized
    fun list(ctx: Context): List<Z9Instance> {
        val raw = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_INSTANCES, "[]") ?: "[]"
        val arr = try { JSONArray(raw) } catch (_: Exception) { JSONArray() }
        val out = mutableListOf<Z9Instance>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val id = o.optString("id", "").trim()
            val url = o.optString("url", "").trim()
            val token = o.optString("token", "").trim()
            if (id.isEmpty() || url.isEmpty() || token.isEmpty()) continue
            out.add(
                Z9Instance(
                    id = id,
                    name = o.optString("name", "Z9 Control Center"),
                    url = url.trimEnd('/'),
                    certSha256 = o.optString("certSha256", "").lowercase(),
                    token = token,
                    deviceId = o.optString("deviceId", id),
                    revoked = o.optBoolean("revoked", false),
                )
            )
        }
        return out
    }

    @Synchronized
    fun get(ctx: Context, id: String): Z9Instance? = list(ctx).firstOrNull { it.id == id }

    @Synchronized
    fun upsert(ctx: Context, inst: Z9Instance) {
        val items = list(ctx).filterNot { it.id == inst.id } + inst
        saveAll(ctx, items)
    }

    @Synchronized
    fun remove(ctx: Context, id: String) {
        liveState.remove(id)
        saveAll(ctx, list(ctx).filterNot { it.id == id })
    }

    @Synchronized
    fun markRevoked(ctx: Context, id: String) {
        val items = list(ctx).map { if (it.id == id) it.copy(revoked = true) else it }
        liveState[id] = "revoked"
        saveAll(ctx, items)
    }

    private fun saveAll(ctx: Context, items: List<Z9Instance>) {
        val arr = JSONArray()
        for (inst in items) {
            arr.put(
                JSONObject()
                    .put("id", inst.id)
                    .put("name", inst.name)
                    .put("url", inst.url)
                    .put("certSha256", inst.certSha256)
                    .put("token", inst.token)
                    .put("deviceId", inst.deviceId)
                    .put("revoked", inst.revoked)
            )
        }
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_INSTANCES, arr.toString())
            .apply()
    }
}
