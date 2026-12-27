package fi.z9.companion

import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import org.json.JSONObject

/**
 * Requires the phone lock (biometrics or device PIN/pattern/password) before sending an
 * Approve decision to the paired Z9 server. For sign-in approvals (`kind == "sign_in"`),
 * first prompts the user to tap the 2-digit number matching the sign-in screen.
 */
class ApprovalConfirmActivity : AppCompatActivity() {

    private var instanceId = ""
    private var instanceName = ""
    private var kind = "flow_approval"
    private var approvalId = ""
    private var notifId = 0
    private var selectedNumber = ""
    private var promptTitle = "Approve Z9 action"
    private var promptBody = ""

    private val legacyLockLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == RESULT_OK) {
            sendApprove()
        } else {
            finish()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        instanceId = intent.getStringExtra("instanceId").orEmpty()
        instanceName = intent.getStringExtra("instanceName").orEmpty()
        kind = intent.getStringExtra("kind") ?: "flow_approval"
        approvalId = intent.getStringExtra("approvalId").orEmpty()
        notifId = intent.getIntExtra("notifId", 0)
        val title = intent.getStringExtra("title") ?: "Approve Z9 action"
        val body = intent.getStringExtra("body").orEmpty()
        val options = intent.getStringArrayListExtra("options") ?: arrayListOf()
        promptTitle = title
        promptBody = body

        if (instanceId.isEmpty() || approvalId.isEmpty()) {
            finish()
            return
        }

        if (kind == "sign_in" && options.isNotEmpty()) {
            showNumberMatchDialog(options)
            return
        }

        startPhoneLockPrompt()
    }

    private fun showNumberMatchDialog(options: List<String>) {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 36, 48, 24)
        }
        val hint = TextView(this).apply {
            text = if (promptBody.isNotBlank()) "$promptBody\n\nTap the number shown on your sign-in screen:"
                   else "Tap the number shown on your sign-in screen:"
            setTextColor(Color.parseColor("#CBD5E1"))
            textSize = 14f
            setPadding(0, 0, 0, 28)
        }
        box.addView(hint)

        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        val dlg = AlertDialog.Builder(this)
            .setTitle("[$instanceName] $promptTitle")
            .setView(box)
            .setNegativeButton(getString(R.string.decline)) { _, _ -> sendDecision("deny") }
            .setOnCancelListener { finish() }
            .create()

        for (num in options) {
            val btn = Button(this).apply {
                text = num
                textSize = 20f
                setTextColor(Color.parseColor("#F8FAFC"))
                setBackgroundResource(R.drawable.bg_z9_btn_primary)
                val lp = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                lp.setMargins(10, 0, 10, 0)
                layoutParams = lp
                setOnClickListener {
                    selectedNumber = num
                    dlg.dismiss()
                    startPhoneLockPrompt()
                }
            }
            row.addView(btn)
        }
        box.addView(row)
        dlg.show()
    }

    private fun startPhoneLockPrompt() {
        val title = promptTitle
        val body = promptBody

        val authenticators = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL
        } else {
            BiometricManager.Authenticators.BIOMETRIC_WEAK
        }

        val bm = BiometricManager.from(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && bm.canAuthenticate(authenticators) == BiometricManager.BIOMETRIC_SUCCESS) {
            val prompt = BiometricPrompt(
                this,
                ContextCompat.getMainExecutor(this),
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                        sendApprove()
                    }
                    override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                        Toast.makeText(this@ApprovalConfirmActivity, errString, Toast.LENGTH_SHORT).show()
                        finish()
                    }
                }
            )
            val info = BiometricPrompt.PromptInfo.Builder()
                .setTitle("[$instanceName] $title")
                .setSubtitle(body.ifBlank { "Unlock phone to approve" })
                .setAllowedAuthenticators(authenticators)
                .build()
            prompt.authenticate(info)
            return
        }

        // Fallback for Android 8–10 or devices without enrolled biometrics: system lock screen PIN/pattern
        val km = getSystemService(KeyguardManager::class.java)
        @Suppress("DEPRECATION")
        val lockIntent: Intent? = km?.createConfirmDeviceCredentialIntent("[$instanceName] $title", body)
        if (lockIntent != null) {
            legacyLockLauncher.launch(lockIntent)
        } else {
            Toast.makeText(this, "Set a phone screen lock before approving Z9 actions.", Toast.LENGTH_LONG).show()
            finish()
        }
    }

    private fun sendApprove() = sendDecision("approve")

    private fun sendDecision(decision: String) {
        val inst = InstanceStore.get(this, instanceId)
        if (inst == null) {
            finish()
            return
        }
        Thread {
            val (ok, errMsg) = try {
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
                Pair(code in 200..299 && res.optBoolean("ok", false), res.optString("error", ""))
            } catch (_: Exception) {
                Pair(false, "")
            }
            runOnUiThread {
                if (ok) {
                    if (notifId != 0) getSystemService(NotificationManager::class.java).cancel(notifId)
                    AlertStore.markDecision(this, approvalId, if (decision == "approve") "approved" else "denied")
                    sendBroadcast(Intent(CompanionService.BROADCAST_ALERTS).setPackage(packageName))
                }
                val toastMsg = when {
                    ok && decision == "approve" -> "Approved on ${inst.name}"
                    ok -> "Declined on ${inst.name}"
                    errMsg.isNotBlank() -> errMsg
                    else -> "Could not send response to ${inst.name}"
                }
                Toast.makeText(this, toastMsg, Toast.LENGTH_SHORT).show()
                finish()
            }
        }.start()
    }
}
