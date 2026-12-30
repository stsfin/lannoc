package fi.z9.companion.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import fi.z9.companion.ActionReceiver
import fi.z9.companion.AlertStore
import fi.z9.companion.ApprovalConfirmActivity
import fi.z9.companion.CompanionService
import fi.z9.companion.InstanceStore
import fi.z9.companion.MainActivity
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.appText

/** Creates notification channels and posts service, alert, and approval/sign-in notifications. */
object NotificationHelper {

    fun createChannels(ctx: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CompanionService.CH_SERVICE, ctx.appText(R.string.channel_connection), NotificationManager.IMPORTANCE_LOW).apply {
                description = ctx.appText(R.string.channel_connection_text)
                setShowBadge(false)
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CompanionService.CH_ALERTS, ctx.appText(R.string.tab_alerts), NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = ctx.appText(R.string.channel_alerts_text)
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CompanionService.CH_APPROVALS, ctx.appText(R.string.channel_approvals), NotificationManager.IMPORTANCE_HIGH).apply {
                description = ctx.appText(R.string.channel_approvals_text)
            }
        )
    }

    fun buildServiceNotification(ctx: Context): Notification {
        val active = InstanceStore.list(ctx).filter { !it.revoked }
        val connected = active.count { InstanceStore.liveState[it.id] == "connected" }
        val manualMute = AlertStore.isAlertsMuted(ctx)
        val schedMute = !manualMute && AlertStore.shouldMuteNow(ctx)
        val count = ctx.appText(R.string.service_count, connected, active.size)
        val text = when {
            active.isEmpty() -> ctx.appText(R.string.service_none)
            manualMute -> "$count · " + ctx.appText(R.string.alerts_muted)
            schedMute -> "$count · " + ctx.appText(R.string.alerts_on_hours, AlertStore.getActiveStart(ctx), AlertStore.getActiveEnd(ctx))
            else -> count
        }
        val pi = PendingIntent.getActivity(
            ctx,
            0,
            Intent(ctx, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        return NotificationCompat.Builder(ctx, CompanionService.CH_SERVICE)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle(ctx.getString(R.string.app_name))
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pi)
            .build()
    }

    /** What a tap on a notification does: opens the app on [tab], at the entry [alertId] of the list of alerts. */
    private fun openApp(ctx: Context, requestCode: Int, tab: Int, alertId: String): PendingIntent {
        val intent = Intent(ctx, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(MainActivity.EXTRA_OPEN_TAB, tab)
            putExtra(MainActivity.EXTRA_ALERT_ID, alertId)
        }
        return PendingIntent.getActivity(ctx, requestCode, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    /** [alertId] is its entry in [AlertStore]. */
    fun postAlert(ctx: Context, inst: Z9Instance, title: String, body: String, alertId: String, tab: Int = MainActivity.TAB_ALERTS): Int {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        val nid = 2000 + ((("${inst.id}:$title:$body").hashCode() and 0x7fffffff) % 100000)
        val notif = NotificationCompat.Builder(ctx, CompanionService.CH_ALERTS)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle("[${inst.name}] $title")
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(openApp(ctx, nid, tab, alertId))
            .setAutoCancel(true)
            .build()
        nm.notify(nid, notif)
        return nid
    }

    fun postApproval(
        ctx: Context,
        inst: Z9Instance,
        kind: String,
        approvalId: String,
        title: String,
        body: String,
        options: List<String> = emptyList(),
    ): Int {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        val nid = 200000 + (("${inst.id}:$approvalId").hashCode() and 0x7ffff)

        val approveIntent = Intent(ctx, ApprovalConfirmActivity::class.java).apply {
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
            ctx,
            nid * 2,
            approveIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val denyIntent = Intent(ctx, ActionReceiver::class.java).apply {
            putExtra("instanceId", inst.id)
            putExtra("kind", kind)
            putExtra("approvalId", approvalId)
            putExtra("decision", "deny")
            putExtra("notifId", nid)
        }
        val denyPi = PendingIntent.getBroadcast(
            ctx,
            nid * 2 + 1,
            denyIntent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val builder = NotificationCompat.Builder(ctx, CompanionService.CH_APPROVALS)
            .setSmallIcon(R.drawable.ic_stat_z9)
            .setColor(0xFF22D3EE.toInt())
            .setContentTitle("[${inst.name}] $title")
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(openApp(ctx, nid, MainActivity.TAB_ALERTS, "${inst.id}:$approvalId"))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(false)
            .addAction(0, ctx.appText(R.string.approve), approvePi)
            .addAction(0, ctx.appText(R.string.decline), denyPi)
        if (kind == "step_up" || kind == "sign_in") builder.setTimeoutAfter(120_000L) // Z9 waits no longer for an answer
        nm.notify(nid, builder.build())
        return nid
    }
}
