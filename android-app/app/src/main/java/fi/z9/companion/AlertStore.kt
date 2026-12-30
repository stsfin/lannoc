package fi.z9.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar

data class CompanionAlert(
    val id: String,
    val instanceId: String,
    val instanceName: String,
    val kind: String,          // "alert" | "flow_approval" | "step_up" | "sign_in"
    val title: String,
    val body: String,
    val severity: String,
    val ts: Long,
    val approvalId: String = "",
    val notifId: Int = 0,
    val acknowledged: Boolean = false,
    val decision: String = "", // "" | "approved" | "denied"
    val options: List<String> = emptyList(),
) {
    /** Z9 waits two minutes for a confirmation or sign-in approval. */
    val expired: Boolean
        get() = (kind == "step_up" || kind == "sign_in") && decision.isEmpty() && System.currentTimeMillis() > expiresAt

    val expiresAt: Long get() = ts + 120_000L
}

object AlertStore {
    private const val PREFS = "z9_companion_alerts"
    private const val KEY_ALERTS = "alerts_json"
    private const val KEY_MUTED = "alerts_muted"
    private const val KEY_SCHED_ON = "alerts_sched_on"
    private const val KEY_SCHED_START = "alerts_sched_start"
    private const val KEY_SCHED_END = "alerts_sched_end"
    private const val MAX_ITEMS = 100

    fun isAlertsMuted(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_MUTED, false)

    fun setAlertsMuted(ctx: Context, muted: Boolean) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_MUTED, muted)
            .apply()
    }

    fun isScheduleEnabled(ctx: Context): Boolean =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_SCHED_ON, false)

    fun getActiveStart(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_SCHED_START, "08:00") ?: "08:00"

    fun getActiveEnd(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_SCHED_END, "18:00") ?: "18:00"

    fun setActiveSchedule(ctx: Context, enabled: Boolean, startHHMM: String, endHHMM: String) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_SCHED_ON, enabled)
            .putString(KEY_SCHED_START, startHHMM)
            .putString(KEY_SCHED_END, endHHMM)
            .apply()
    }

    private fun parseMinutes(hhmm: String, fallback: Int): Int {
        val parts = hhmm.trim().split(":")
        if (parts.size != 2) return fallback
        val h = parts[0].toIntOrNull() ?: return fallback
        val m = parts[1].toIntOrNull() ?: return fallback
        if (h !in 0..23 || m !in 0..59) return fallback
        return h * 60 + m
    }

    internal fun isMutedAt(
        manualMuted: Boolean,
        schedEnabled: Boolean,
        startHHMM: String,
        endHHMM: String,
        nowMinutes: Int,
    ): Boolean {
        if (manualMuted) return true
        if (!schedEnabled) return false
        val start = parseMinutes(startHHMM, 8 * 60)
        val end = parseMinutes(endHHMM, 18 * 60)
        if (start == end) return false
        val inActive = if (start < end) (nowMinutes in start until end) else (nowMinutes >= start || nowMinutes < end)
        return !inActive
    }

    /** True when push notifications should be silenced right now (manual mute OR outside active hours). */
    fun shouldMuteNow(ctx: Context): Boolean {
        val cal = Calendar.getInstance()
        val now = cal.get(Calendar.HOUR_OF_DAY) * 60 + cal.get(Calendar.MINUTE)
        return isMutedAt(
            manualMuted = isAlertsMuted(ctx),
            schedEnabled = isScheduleEnabled(ctx),
            startHHMM = getActiveStart(ctx),
            endHHMM = getActiveEnd(ctx),
            nowMinutes = now,
        )
    }

    @Synchronized
    fun list(ctx: Context): List<CompanionAlert> {
        val raw = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_ALERTS, "[]") ?: "[]"
        val arr = try { JSONArray(raw) } catch (_: Exception) { JSONArray() }
        val out = mutableListOf<CompanionAlert>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val id = o.optString("id", "").trim()
            if (id.isEmpty()) continue
            val optsArr = o.optJSONArray("options")
            val opts = mutableListOf<String>()
            if (optsArr != null) {
                for (j in 0 until optsArr.length()) {
                    val v = optsArr.optString(j, "").trim()
                    if (v.isNotEmpty()) opts.add(v)
                }
            }
            out.add(
                CompanionAlert(
                    id = id,
                    instanceId = o.optString("instanceId", ""),
                    instanceName = o.optString("instanceName", "Z9"),
                    kind = o.optString("kind", "alert"),
                    title = o.optString("title", "Alert"),
                    body = o.optString("body", ""),
                    severity = o.optString("severity", "info"),
                    ts = o.optLong("ts", System.currentTimeMillis()),
                    approvalId = o.optString("approvalId", ""),
                    notifId = o.optInt("notifId", 0),
                    acknowledged = o.optBoolean("acknowledged", false),
                    decision = o.optString("decision", ""),
                    options = opts,
                )
            )
        }
        return out
    }

    @Synchronized
    fun unackedCount(ctx: Context): Int = list(ctx).count { !it.acknowledged }

    /** Z9 sends the last 15 minutes again when the app was restarted. */
    @Synchronized
    fun has(ctx: Context, id: String): Boolean = list(ctx).any { it.id == id }

    @Synchronized
    fun add(ctx: Context, alert: CompanionAlert) {
        val cur = list(ctx).filterNot { it.id == alert.id }
        saveAll(ctx, (listOf(alert) + cur).take(MAX_ITEMS))
    }

    @Synchronized
    fun acknowledge(ctx: Context, id: String) {
        saveAll(ctx, list(ctx).map { if (it.id == id) it.copy(acknowledged = true) else it })
    }

    @Synchronized
    fun acknowledgeAll(ctx: Context) {
        saveAll(ctx, list(ctx).map { if (it.kind == "alert") it.copy(acknowledged = true) else it })
    }

    @Synchronized
    fun clearAcknowledged(ctx: Context) {
        saveAll(ctx, list(ctx).filterNot { it.acknowledged || it.expired })
    }

    @Synchronized
    fun markDecision(ctx: Context, approvalId: String, decision: String) {
        if (approvalId.isBlank()) return
        saveAll(ctx, list(ctx).map {
            if (it.approvalId == approvalId) it.copy(acknowledged = true, decision = decision) else it
        })
    }

    private fun saveAll(ctx: Context, items: List<CompanionAlert>) {
        val arr = JSONArray()
        for (a in items) {
            arr.put(
                JSONObject()
                    .put("id", a.id)
                    .put("instanceId", a.instanceId)
                    .put("instanceName", a.instanceName)
                    .put("kind", a.kind)
                    .put("title", a.title)
                    .put("body", a.body)
                    .put("severity", a.severity)
                    .put("ts", a.ts)
                    .put("approvalId", a.approvalId)
                    .put("notifId", a.notifId)
                    .put("acknowledged", a.acknowledged)
                    .put("decision", a.decision)
                    .put("options", JSONArray(a.options))
            )
        }
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_ALERTS, arr.toString())
            .apply()
    }
}
