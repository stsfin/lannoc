package fi.z9.companion

import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import fi.z9.companion.service.NotificationHelper
import fi.z9.companion.service.SseParser
import okhttp3.Request
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

class CompanionService : Service() {

    companion object {
        const val CH_SERVICE = "z9_service"
        const val CH_ALERTS = "z9_alerts"
        const val CH_APPROVALS = "z9_approvals"
        const val NOTIF_SERVICE_ID = 1001
        const val ACTION_RELOAD = "fi.z9.companion.RELOAD"
        const val BROADCAST_STATUS = "fi.z9.companion.STATUS"
        const val BROADCAST_ALERTS = "fi.z9.companion.ALERTS"

        fun startOrReload(ctx: Context) {
            val active = InstanceStore.list(ctx).any { !it.revoked }
            val intent = Intent(ctx, CompanionService::class.java).apply { action = ACTION_RELOAD }
            if (!active) {
                ctx.stopService(intent)
                return
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                ctx.startForegroundService(intent)
            } else {
                ctx.startService(intent)
            }
        }
    }

    private data class WorkerHandle(val thread: Thread, val stop: AtomicBoolean, val signature: String)

    private val running = AtomicBoolean(false)
    private val workers = ConcurrentHashMap<String, WorkerHandle>()

    private fun instanceSignature(inst: Z9Instance): String =
        "${inst.url}|${inst.certSha256}|${inst.token}"

    override fun onCreate() {
        super.onCreate()
        NotificationHelper.createChannels(this)
        running.set(true)
        promoteForeground()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        NotificationHelper.createChannels(this) // again: the language may have changed
        syncWorkers()
        return START_STICKY
    }

    override fun onDestroy() {
        running.set(false)
        for ((_, w) in workers) {
            w.stop.set(true)
            w.thread.interrupt()
        }
        workers.clear()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun promoteForeground() {
        val notif = NotificationHelper.buildServiceNotification(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_SERVICE_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_SERVICE_ID, notif)
        }
    }

    private fun updateServiceNotification() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.notify(NOTIF_SERVICE_ID, NotificationHelper.buildServiceNotification(this))
        sendBroadcast(Intent(BROADCAST_STATUS).setPackage(packageName))
    }

    @Synchronized
    private fun syncWorkers() {
        val active = InstanceStore.list(this).filter { !it.revoked }
        if (active.isEmpty()) {
            stopSelf()
            return
        }
        val activeById = active.associateBy { it.id }
        // Stop workers for removed, revoked, or re-paired (changed URL/token/pin) instances
        for (id in workers.keys.toList()) {
            val cur = activeById[id]
            val existing = workers[id]
            if (cur == null || existing == null || existing.signature != instanceSignature(cur)) {
                workers.remove(id)?.let {
                    it.stop.set(true)
                    it.thread.interrupt()
                }
            }
        }
        // Start workers for newly added or updated instances
        for (inst in active) {
            if (!workers.containsKey(inst.id)) {
                val stopFlag = AtomicBoolean(false)
                val t = Thread({ runSseLoop(inst, stopFlag) }, "z9-sse-${inst.id}").apply {
                    isDaemon = true
                    start()
                }
                workers[inst.id] = WorkerHandle(t, stopFlag, instanceSignature(inst))
            }
        }
        updateServiceNotification()
    }

    private fun runSseLoop(inst: Z9Instance, stopFlag: AtomicBoolean) {
        var backoffMs = SseParser.INITIAL_BACKOFF_MS
        var lastEventId = ""
        while (running.get() && !stopFlag.get()) {
            InstanceStore.liveState[inst.id] = "connecting"
            updateServiceNotification()
            try {
                // The server sends ": ping" every 25 s. Longer silence means the connection is dead, for example
                // after a change from Wi-Fi to mobile data, which the phone is not told in any other way.
                val client = PinnedHttp.clientFor(inst.certSha256, readTimeoutSec = 80)
                val reqBuilder = Request.Builder()
                    .url("${inst.url}/api/v64/android-companion/stream")
                    .header("Authorization", "Bearer ${inst.token}")
                    .header("Accept", "text/event-stream")
                if (lastEventId.isNotEmpty()) {
                    reqBuilder.header("Last-Event-ID", lastEventId)
                }
                client.newCall(reqBuilder.build()).execute().use { resp ->
                    if (resp.code == 401) { // not 403: that also comes from a proxy or an address filter
                        noteRevoked(inst)
                        return
                    }
                    if (!resp.isSuccessful) {
                        throw IllegalStateException("HTTP ${resp.code}")
                    }
                    backoffMs = SseParser.INITIAL_BACKOFF_MS
                    InstanceStore.liveState[inst.id] = "connected"
                    updateServiceNotification()
                    val body = resp.body ?: return@use
                    BufferedReader(InputStreamReader(body.byteStream(), Charsets.UTF_8)).use { reader ->
                        SseParser.readStream(
                            reader = reader,
                            shouldContinue = { running.get() && !stopFlag.get() },
                            onEvent = { ev ->
                                if (ev.id.isNotEmpty()) lastEventId = ev.id
                                handleEvent(inst, ev.event, ev.data)
                            }
                        )
                    }
                }
            } catch (e: Exception) {
                InstanceStore.liveState[inst.id] = "offline: ${e.message?.take(48) ?: "error"}"
                updateServiceNotification()
            }
            if (running.get() && !stopFlag.get()) {
                try {
                    Thread.sleep(backoffMs)
                } catch (_: InterruptedException) {
                    break
                }
                backoffMs = SseParser.nextBackoffMs(backoffMs)
            }
        }
    }

    /** Told once: the server says it on the open connection, and refuses the next one. */
    private fun noteRevoked(inst: Z9Instance) {
        val first = InstanceStore.get(this, inst.id)?.revoked == false
        InstanceStore.markRevoked(this, inst.id)
        if (first) NotificationHelper.postAlert(this, inst, appText(R.string.revoked_title), appText(R.string.revoked_text, inst.name), alertId = "", tab = MainActivity.TAB_SERVERS)
        updateServiceNotification()
    }

    private fun handleEvent(inst: Z9Instance, eventName: String, rawJson: String): Boolean {
        val obj = try { JSONObject(rawJson) } catch (_: Exception) { return false }
        when (eventName) {
            "revoked" -> {
                noteRevoked(inst)
                return true
            }
            "hello" -> {
                val serverName = obj.optString("instanceName", "").trim()
                val saved = InstanceStore.get(this, inst.id) // null when it was removed meanwhile
                if (saved != null && serverName.isNotEmpty() && serverName != saved.name) {
                    InstanceStore.upsert(this, saved.copy(name = serverName))
                }
            }
            "alert" -> {
                val title = obj.optString("title", appText(R.string.alert_untitled))
                val body = obj.optString("body", "")
                val sev = obj.optString("severity", "info")
                val evId = obj.optString("id", "").ifBlank { "al_${System.currentTimeMillis()}" }
                if (AlertStore.has(this, "${inst.id}:$evId")) return false
                val nid = if (AlertStore.shouldMuteNow(this)) 0 else NotificationHelper.postAlert(this, inst, title, body, alertId = "${inst.id}:$evId")
                AlertStore.add(
                    this,
                    CompanionAlert(
                        id = "${inst.id}:$evId",
                        instanceId = inst.id,
                        instanceName = inst.name,
                        kind = "alert",
                        title = title,
                        body = body,
                        severity = sev,
                        ts = System.currentTimeMillis(),
                        notifId = nid,
                    )
                )
                sendBroadcast(Intent(BROADCAST_ALERTS).setPackage(packageName))
            }
            "flow_approval", "step_up", "sign_in" -> {
                val approvalId = obj.optString("approvalId", "")
                val defaultTitle = when (eventName) {
                    "sign_in" -> appText(R.string.ask_sign_in)
                    "step_up" -> appText(R.string.ask_step_up)
                    else -> appText(R.string.ask_flow)
                }
                val title = obj.optString("title", defaultTitle)
                val body = obj.optString("body", "")
                val optsArr = obj.optJSONArray("options")
                val opts = mutableListOf<String>()
                if (optsArr != null) {
                    for (i in 0 until optsArr.length()) {
                        val v = optsArr.optString(i, "").trim()
                        if (v.isNotEmpty()) opts.add(v)
                    }
                }
                if (approvalId.isNotEmpty() && !AlertStore.has(this, "${inst.id}:$approvalId")) {
                    // Always notify for your own step-up confirmations and sign-in approvals; respect off-call mute for flow approvals
                    val muted = eventName == "flow_approval" && AlertStore.shouldMuteNow(this)
                    val nid = if (muted) 0 else NotificationHelper.postApproval(this, inst, eventName, approvalId, title, body, opts)
                    AlertStore.add(
                        this,
                        CompanionAlert(
                            id = "${inst.id}:$approvalId",
                            instanceId = inst.id,
                            instanceName = inst.name,
                            kind = eventName,
                            title = title,
                            body = body,
                            severity = "critical",
                            ts = System.currentTimeMillis(),
                            approvalId = approvalId,
                            notifId = nid,
                            options = opts,
                        )
                    )
                    sendBroadcast(Intent(BROADCAST_ALERTS).setPackage(packageName))
                }
            }
        }
        return false
    }
}
