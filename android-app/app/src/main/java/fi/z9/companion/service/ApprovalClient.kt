package fi.z9.companion.service

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import fi.z9.companion.AlertStore
import fi.z9.companion.CompanionService
import fi.z9.companion.PinnedHttp
import fi.z9.companion.Z9Instance
import org.json.JSONObject

/**
 * Shared client for sending flow-approval, step-up confirmation, and 2FA sign-in decisions
 * to a paired Z9 server, cancelling the notification, and updating the local AlertStore.
 */
object ApprovalClient {

    data class Result(val ok: Boolean, val error: String = "")

    fun sendDecision(
        ctx: Context,
        inst: Z9Instance,
        approvalId: String,
        kind: String,
        decision: String,
        selectedNumber: String = "",
        notifId: Int = 0,
    ): Result {
        val result = try {
            val payload = JSONObject()
                .put("id", approvalId)
                .put("kind", kind)
                .put("decision", decision)
            if (kind == "sign_in" && selectedNumber.isNotEmpty()) {
                payload.put("number", selectedNumber)
            }
            val (code, res) = PinnedHttp.postJson(
                "${inst.url}/api/v64/android-companion/action",
                inst.certSha256,
                payload,
                inst.token
            )
            Result(code in 200..299 && res.optBoolean("ok", false), res.optString("error", ""))
        } catch (_: Exception) {
            Result(false, "")
        }

        if (result.ok) {
            if (notifId != 0) ctx.getSystemService(NotificationManager::class.java).cancel(notifId)
            AlertStore.markDecision(ctx, approvalId, if (decision == "approve") "approved" else "denied")
            ctx.sendBroadcast(Intent(CompanionService.BROADCAST_ALERTS).setPackage(ctx.packageName))
        }
        return result
    }
}
