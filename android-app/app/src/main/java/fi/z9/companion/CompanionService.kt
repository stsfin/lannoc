package fi.z9.companion

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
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

    private val running = AtomicBoolean(false)
    private val workers = ConcurrentHashMap<String, Thread>()
    private val workerStops = ConcurrentHashMap<String, AtomicBoolean>()

    override fun onCreate() {
        super.onCreate()
        createChannels()
        running.set(true)
        promoteForeground()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        syncWorkers()
        return START_STICKY
    }

    override fun onDestroy() {
        running.set(false)
        for ((_, stop) in workerStops) stop.set(true)
        for ((_, t) in workers) t.interrupt()
        workers.clear()
        workerStops.clear()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun createChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CH_SERVICE, "Z9 Connection", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Persistent connection to paired Z9 servers"
                setShowBadge(false)
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CH_ALERTS, "Z9 Alerts", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Alerts from paired Z9 servers"
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CH_APPROVALS, "Z9 Approvals", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Flow approvals and step-up confirmations"
            }
        )
    }

    private fun buildServiceNotification(): Notification {
        val active = InstanceStore.list(this).filter { !it.revoked }
        val connected = active.count { InstanceStore.liveState[it.id] == "connected" }
        val manualMute = AlertStore.isAlertsMuted(this)
        val schedMute = !manualMute && AlertStore.shouldMuteNow(this)
        val text = when {
            active.isEmpty() -> "No Z9 servers paired"
            manualMute -> "$connected / ${active.size} server(s) · Alerts muted (off-call)"
            schedMute -> "$connected / ${active.size} server(s) · Quiet (${AlertStore.getActiveStart(this)}–${AlertStore.getActiveEnd(this)})"
            else -> "$connected / ${active.size} Z9 server(s) connected"
        }
        val pi = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        return NotificationCompat.Builder(this, CH_SERVICE)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle(getString(R.string.app_name))
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pi)
            .build()
    }

    private fun promoteForeground() {
        val notif = buildServiceNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_SERVICE_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_SERVICE_ID, notif)
        }
    }

    private fun updateServiceNotification() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.notify(NOTIF_SERVICE_ID, buildServiceNotification())
        sendBroadcast(Intent(BROADCAST_STATUS).setPackage(packageName))
    }

    @Synchronized
    private fun syncWorkers() {
        val active = InstanceStore.list(this).filter { !it.revoked }
        if (active.isEmpty()) {
            stopSelf()
            return
        }
        val activeIds = active.map { it.id }.toSet()
        // Stop removed or revoked workers
        for (id in workers.keys.toList()) {
            if (id !in activeIds) {
                workerStops.remove(id)?.set(true)
                workers.remove(id)?.interrupt()
            }
        }
        // Start workers for newly added instances
        for (inst in active) {
            if (!workers.containsKey(inst.id)) {
                val stopFlag = AtomicBoolean(false)
                workerStops[inst.id] = stopFlag
                val t = Thread({ runSseLoop(inst, stopFlag) }, "z9-sse-${inst.id}").apply {
                    isDaemon = true
                    start()
                }
                workers[inst.id] = t
            }
        }
        updateServiceNotification()
    }

    private fun runSseLoop(inst: Z9Instance, stopFlag: AtomicBoolean) {
        var backoffMs = 2000L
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
                    if (resp.code == 401) {  // not 403: that also comes from a proxy or an address filter
                        InstanceStore.markRevoked(this, inst.id)
                        postAlert(inst, "Device revoked", "This phone was revoked on ${inst.name}.")
                        updateServiceNotification()
                        return
                    }
                    if (!resp.isSuccessful) {
                        throw IllegalStateException("HTTP ${resp.code}")
                    }
                    backoffMs = 2000L
                    InstanceStore.liveState[inst.id] = "connected"
                    updateServiceNotification()
                    val body = resp.body ?: return@use
                    BufferedReader(InputStreamReader(body.byteStream(), Charsets.UTF_8)).use { reader ->
                        var evName = "message"
                        var evId = ""
                        val dataBuf = StringBuilder()
                        while (running.get() && !stopFlag.get()) {
                            val line = reader.readLine() ?: break
                            when {
                                line.startsWith(":") -> Unit
                                line.startsWith("event:") -> evName = line.removePrefix("event:").trim()
                                line.startsWith("id:") -> evId = line.removePrefix("id:").trim()
                                line.startsWith("data:") -> {
                                    if (dataBuf.isNotEmpty()) dataBuf.append('\n')
                                    dataBuf.append(line.removePrefix("data:").trim())
                                }
                                line.isEmpty() -> {
                                    if (dataBuf.isNotEmpty()) {
                                        if (evId.isNotEmpty()) lastEventId = evId
                                        val shouldStop = handleEvent(inst, evName, dataBuf.toString())
                                        if (shouldStop) return
                                    }
                                    evName = "message"
                                    evId = ""
                                    dataBuf.setLength(0)
                                }
                            }
                        }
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
                backoffMs = (backoffMs * 2).coerceAtMost(60_000L)
            }
        }
    }

    private fun handleEvent(inst: Z9Instance, eventName: String, rawJson: String): Boolean {
        val obj = try { JSONObject(rawJson) } catch (_: Exception) { return false }
        when (eventName) {
            "revoked" -> {
                InstanceStore.markRevoked(this, inst.id)
                postAlert(inst, "Device revoked", "Access was revoked on ${inst.name}.")
                updateServiceNotification()
                return true
            }
            "hello" -> {
                val serverName = obj.optString("instanceName", "").trim()
                val saved = InstanceStore.get(this, inst.id)  // null when it was removed meanwhile
                if (saved != null && serverName.isNotEmpty() && serverName != saved.name) {
                    InstanceStore.upsert(this, saved.copy(name = serverName))
                }
            }
            "alert" -> {
                val title = obj.optString("title", "Alert")
                val body = obj.optString("body", "")
                val sev = obj.optString("severity", "info")
                val evId = obj.optString("id", "").ifBlank { "al_${System.currentTimeMillis()}" }
                if (AlertStore.has(this, "${inst.id}:$evId")) return false
                val nid = if (AlertStore.shouldMuteNow(this)) 0 else postAlert(inst, title, body)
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
                    "sign_in" -> "Approve this sign-in?"
                    "step_up" -> "Confirm action"
                    else -> "Flow approval"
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
                    val nid = if (muted) 0 else postApproval(inst, eventName, approvalId, title, body, opts)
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

    private fun postAlert(inst: Z9Instance, title: String, body: String): Int {
        val nm = getSystemService(NotificationManager::class.java)
        val nid = 2000 + ((("${inst.id}:$title:$body").hashCode() and 0x7fffffff) % 100000)
        val notif = NotificationCompat.Builder(this, CH_ALERTS)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle("[${inst.name}] $title")
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .build()
        nm.notify(nid, notif)
        return nid
    }

    private fun postApproval(inst: Z9Instance, kind: String, approvalId: String, title: String, body: String, options: List<String> = emptyList()): Int {
        val nm = getSystemService(NotificationManager::class.java)
        val nid = 200000 + (("${inst.id}:$approvalId").hashCode() and 0x7ffff)

        val approveIntent = Intent(this, ApprovalConfirmActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra("instanceId", inst.id)
            putExtra("instanceName", inst.name)
            putExtra("kind", kind)
            putExtra("approvalId", approvalId)
            putExtra("title", title)
            putExtra("body", body)
            putExtra("notifId", nid)
            if (options.isNotEmpty()) putStringArrayListExtra("options", ArrayList(options))
        }
        val approvePi = PendingIntent.getActivity(
            this,
            nid * 2,
            approveIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val denyIntent = Intent(this, ActionReceiver::class.java).apply {
            putExtra("instanceId", inst.id)
            putExtra("kind", kind)
            putExtra("approvalId", approvalId)
            putExtra("decision", "deny")
            putExtra("notifId", nid)
        }
        val denyPi = PendingIntent.getBroadcast(
            this,
            nid * 2 + 1,
            denyIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val builder = NotificationCompat.Builder(this, CH_APPROVALS)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle("[${inst.name}] $title")
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(false)
            .addAction(0, getString(R.string.approve), approvePi)
            .addAction(0, getString(R.string.decline), denyPi)
        if (kind == "step_up" || kind == "sign_in") builder.setTimeoutAfter(120_000L)  // Z9 waits no longer for an answer
        nm.notify(nid, builder.build())
        return nid
    }
}
