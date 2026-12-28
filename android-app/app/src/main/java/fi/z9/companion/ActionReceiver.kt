package fi.z9.companion

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import fi.z9.companion.service.ApprovalClient

/** Handles one-tap Decline actions from approval notifications. Approvals always require ApprovalConfirmActivity. */
class ActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val instanceId = intent.getStringExtra("instanceId").orEmpty()
        val kind = intent.getStringExtra("kind") ?: "flow_approval"
        val approvalId = intent.getStringExtra("approvalId").orEmpty()
        val decision = intent.getStringExtra("decision") ?: "deny"
        if (decision != "deny" || approvalId.isEmpty()) return
        val notifId = intent.getIntExtra("notifId", 0)
        val inst = InstanceStore.get(context, instanceId) ?: return

        val pending = goAsync()
        Thread {
            try {
                ApprovalClient.sendDecision(
                    ctx = context,
                    inst = inst,
                    approvalId = approvalId,
                    kind = kind,
                    decision = "deny",
                    notifId = notifId,
                )
            } finally {
                pending.finish()
            }
        }.start()
    }
}
