package fi.z9.companion

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import org.json.JSONObject

class ActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val instanceId = intent.getStringExtra("instanceId").orEmpty()
        val kind = intent.getStringExtra("kind") ?: "flow_approval"
        val approvalId = intent.getStringExtra("approvalId").orEmpty()
        val decision = intent.getStringExtra("decision") ?: "deny"
        val notifId = intent.getIntExtra("notifId", 0)
        val inst = InstanceStore.get(context, instanceId) ?: return

        val pending = goAsync()
        Thread {
            try {
                val payload = JSONObject()
                    .put("id", approvalId)
                    .put("kind", kind)
                    .put("decision", decision)
                val (code, res) = PinnedHttp.postJson(
                    "${inst.url}/api/v64/android-companion/action",
                    inst.certSha256,
                    payload,
                    inst.token
                )
                if (code in 200..299 && res.optBoolean("ok", false) && notifId != 0) {
                    context.getSystemService(NotificationManager::class.java).cancel(notifId)
                }
            } catch (_: Exception) {
                // Keep notification visible so the user can retry or open Z9
            } finally {
                pending.finish()
            }
        }.start()
    }
}
