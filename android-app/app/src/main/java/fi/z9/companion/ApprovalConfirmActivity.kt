package fi.z9.companion

import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import org.json.JSONObject

/**
 * Requires the phone lock (biometrics or device PIN/pattern/password) before sending an
 * Approve decision to the paired Z9 server.
 */
class ApprovalConfirmActivity : AppCompatActivity() {

    private var instanceId = ""
    private var instanceName = ""
    private var kind = "flow_approval"
    private var approvalId = ""
    private var notifId = 0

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

        if (instanceId.isEmpty() || approvalId.isEmpty()) {
            finish()
            return
        }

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

    private fun sendApprove() {
        val inst = InstanceStore.get(this, instanceId)
        if (inst == null) {
            finish()
            return
        }
        Thread {
            val ok = try {
                val payload = JSONObject()
                    .put("id", approvalId)
                    .put("kind", kind)
                    .put("decision", "approve")
                val (code, res) = PinnedHttp.postJson(
                    "${inst.url}/api/v64/android-companion/action",
                    inst.certSha256,
                    payload,
                    inst.token
                )
                code in 200..299 && res.optBoolean("ok", false)
            } catch (_: Exception) {
                false
            }
            runOnUiThread {
                if (ok) {
                    if (notifId != 0) getSystemService(NotificationManager::class.java).cancel(notifId)
                    AlertStore.markDecision(this, approvalId, "approved")
                    sendBroadcast(Intent(CompanionService.BROADCAST_ALERTS).setPackage(packageName))
                }
                Toast.makeText(
                    this,
                    if (ok) "Approved on ${inst.name}" else "Could not send approval to ${inst.name}",
                    Toast.LENGTH_SHORT
                ).show()
                finish()
            }
        }.start()
    }
}
