package fi.z9.companion.security

import android.app.KeyguardManager
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.SystemClock
import android.text.InputType
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import fi.z9.companion.AppLockStore
import fi.z9.companion.R

/** Manages the App Lock overlay (PIN + Biometrics / Device Lock), 30 s background grace window, and settings dialog. */
class AppLockController(
    private val activity: AppCompatActivity,
    private val launchLegacyUnlock: (Intent) -> Unit,
) {
    private val btnAppLock: Button = activity.findViewById(R.id.btnAppLock)
    private val lockOverlay: View = activity.findViewById(R.id.lockOverlay)
    private val txtLockError: TextView = activity.findViewById(R.id.txtLockError)
    private val inputLockPin: EditText = activity.findViewById(R.id.inputLockPin)
    private val btnUnlockPin: Button = activity.findViewById(R.id.btnUnlockPin)
    private val btnUnlockBio: Button = activity.findViewById(R.id.btnUnlockBio)

    companion object {
        // Kept for as long as the app runs, so that turning the phone does not lock it.
        // The time is since the phone started: the clock of the phone can be set back.
        private var appUnlocked = false
        private var lastBgAtMs = 0L
        private const val GRACE_MS = 30_000L
    }

    fun bind() {
        btnAppLock.setOnClickListener { showAppLockDialog() }
        btnUnlockPin.setOnClickListener {
            val entered = inputLockPin.text.toString()
            val wait = AppLockStore.waitSeconds(activity)
            if (wait > 0) {
                txtLockError.setTextColor(Color.parseColor("#F87171"))
                txtLockError.text = "Too many wrong PINs. Try again in $wait seconds."
                inputLockPin.setText("")
            } else if (AppLockStore.verifyPin(activity, entered)) {
                inputLockPin.setText("")
                onAppUnlocked()
            } else {
                txtLockError.setTextColor(Color.parseColor("#F87171"))
                txtLockError.text = "Incorrect PIN. Try again."
                inputLockPin.setText("")
            }
        }
        btnUnlockBio.setOnClickListener { promptBiometricUnlock() }
        updateButton()
    }

    fun markBackgrounded() {
        lastBgAtMs = SystemClock.elapsedRealtime()
    }

    fun onAppUnlocked() {
        appUnlocked = true
        lastBgAtMs = 0L
        lockOverlay.visibility = View.GONE
    }

    fun updateButton() {
        val enabled = AppLockStore.isLockEnabled(activity)
        val hasPin = AppLockStore.hasPin(activity)
        val bio = AppLockStore.isBiometricEnabled(activity)
        // With the lock on, the list of recent apps shows no picture of the content.
        if (enabled) activity.window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if (!enabled) {
            btnAppLock.text = "App Lock: Off (Tap to Set PIN / Biometrics)"
            btnAppLock.setTextColor(activity.getColor(R.color.z9_text_muted))
        } else {
            val mode = when {
                hasPin && bio -> "PIN + Biometrics"
                hasPin -> "PIN only"
                else -> "Biometrics / Device Lock"
            }
            btnAppLock.text = "App Lock: ON ($mode)"
            btnAppLock.setTextColor(Color.parseColor("#10B981"))
        }
    }

    fun enforceIfNeeded() {
        if (!AppLockStore.isLockEnabled(activity)) {
            lockOverlay.visibility = View.GONE
            appUnlocked = true
            return
        }
        val bgElapsed = if (lastBgAtMs > 0L) (SystemClock.elapsedRealtime() - lastBgAtMs) else Long.MAX_VALUE
        if (!appUnlocked || bgElapsed > GRACE_MS) {
            appUnlocked = false
            showLockScreen()
        }
    }

    private fun showLockScreen() {
        val hasPin = AppLockStore.hasPin(activity)
        val bio = AppLockStore.isBiometricEnabled(activity)
        txtLockError.setTextColor(activity.getColor(R.color.z9_text_muted))
        txtLockError.text = "Unlock to view Z9 servers, alerts and /mobile."
        inputLockPin.setText("")
        inputLockPin.visibility = if (hasPin) View.VISIBLE else View.GONE
        btnUnlockPin.visibility = if (hasPin) View.VISIBLE else View.GONE
        btnUnlockBio.visibility = if (bio || !hasPin) View.VISIBLE else View.GONE
        lockOverlay.visibility = View.VISIBLE
        if (bio || !hasPin) {
            lockOverlay.post { promptBiometricUnlock() }
        }
    }

    private fun promptBiometricUnlock() {
        val authenticators = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL
        } else {
            BiometricManager.Authenticators.BIOMETRIC_WEAK
        }
        val bm = BiometricManager.from(activity)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && bm.canAuthenticate(authenticators) == BiometricManager.BIOMETRIC_SUCCESS) {
            val prompt = BiometricPrompt(
                activity,
                ContextCompat.getMainExecutor(activity),
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                        onAppUnlocked()
                    }
                    override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                        txtLockError.setTextColor(Color.parseColor("#FBBF24"))
                        txtLockError.text = errString
                    }
                }
            )
            val info = BiometricPrompt.PromptInfo.Builder()
                .setTitle("Unlock Z9 Companion")
                .setSubtitle("Authenticate to access Z9 servers, alerts and /mobile")
                .setAllowedAuthenticators(authenticators)
                .build()
            prompt.authenticate(info)
            return
        }
        val km = activity.getSystemService(KeyguardManager::class.java)
        @Suppress("DEPRECATION")
        val lockIntent: Intent? = km?.createConfirmDeviceCredentialIntent("Unlock Z9 Companion", "Authenticate to open Z9 Companion")
        if (lockIntent != null) {
            launchLegacyUnlock(lockIntent)
        } else if (!AppLockStore.hasPin(activity)) {
            Toast.makeText(activity, "No phone lock is set; set an App PIN instead.", Toast.LENGTH_LONG).show()
            onAppUnlocked()
        }
    }

    private fun showAppLockDialog() {
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 28, 48, 12)
        }
        val chkEnable = CheckBox(activity).apply {
            text = "Require App Lock when opening Z9 Companion"
            isChecked = AppLockStore.isLockEnabled(activity)
            setTextColor(activity.getColor(R.color.z9_text))
        }
        val chkBio = CheckBox(activity).apply {
            text = "Allow Biometrics / Phone Lock to unlock"
            isChecked = AppLockStore.isBiometricEnabled(activity)
            setTextColor(activity.getColor(R.color.z9_text))
        }
        val pinInput = EditText(activity).apply {
            hint = if (AppLockStore.hasPin(activity)) "New PIN (4–12 digits, leave blank to keep)" else "Optional App PIN (4–12 digits)"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(activity.getColor(R.color.z9_text))
            setHintTextColor(Color.parseColor("#64748B"))
        }
        val pinConfirm = EditText(activity).apply {
            hint = "Confirm PIN"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(activity.getColor(R.color.z9_text))
            setHintTextColor(Color.parseColor("#64748B"))
        }
        box.addView(chkEnable)
        box.addView(chkBio)
        box.addView(pinInput)
        box.addView(pinConfirm)

        val dlg = AlertDialog.Builder(activity)
            .setTitle("App Lock (PIN & Biometrics)")
            .setView(box)
            .setPositiveButton("Save") { _, _ ->
                val p1 = pinInput.text.toString().trim()
                val p2 = pinConfirm.text.toString().trim()
                if (p1.isNotEmpty()) {
                    if (p1.length < 4) {
                        Toast.makeText(activity, "PIN must be at least 4 digits.", Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    if (p1 != p2) {
                        Toast.makeText(activity, "PINs do not match.", Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    AppLockStore.setPin(activity, p1)
                }
                val wantOn = chkEnable.isChecked
                val wantBio = chkBio.isChecked
                if (wantOn && !wantBio && !AppLockStore.hasPin(activity)) {
                    Toast.makeText(activity, "Set a PIN or enable Biometrics before turning App Lock on.", Toast.LENGTH_LONG).show()
                    return@setPositiveButton
                }
                AppLockStore.setBiometricEnabled(activity, wantBio)
                AppLockStore.setLockEnabled(activity, wantOn)
                appUnlocked = true
                updateButton()
                Toast.makeText(activity, if (wantOn) "App Lock enabled" else "App Lock disabled", Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton(android.R.string.cancel, null)
        if (AppLockStore.hasPin(activity)) {
            dlg.setNeutralButton("Clear PIN") { _, _ ->
                AppLockStore.clearPin(activity)
                if (!AppLockStore.isBiometricEnabled(activity)) AppLockStore.setLockEnabled(activity, false)
                updateButton()
                Toast.makeText(activity, "App PIN cleared", Toast.LENGTH_SHORT).show()
            }
        }
        dlg.show()
    }
}
