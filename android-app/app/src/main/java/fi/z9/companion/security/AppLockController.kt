package fi.z9.companion.security

import android.app.KeyguardManager
import android.content.Intent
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
        btnUnlockPin.setOnClickListener {
            val entered = inputLockPin.text.toString()
            val wait = AppLockStore.waitSeconds(activity)
            if (wait > 0) {
                txtLockError.setTextColor(activity.getColor(R.color.z9_bad))
                txtLockError.text = activity.getString(R.string.lock_wait, wait)
                inputLockPin.setText("")
            } else if (AppLockStore.verifyPin(activity, entered)) {
                inputLockPin.setText("")
                onAppUnlocked()
            } else {
                txtLockError.setTextColor(activity.getColor(R.color.z9_bad))
                txtLockError.text = activity.getString(R.string.lock_wrong)
                inputLockPin.setText("")
            }
        }
        btnUnlockBio.setOnClickListener { promptBiometricUnlock() }
        hideFromRecents()
    }

    fun markBackgrounded() {
        lastBgAtMs = SystemClock.elapsedRealtime()
    }

    fun onAppUnlocked() {
        appUnlocked = true
        lastBgAtMs = 0L
        lockOverlay.visibility = View.GONE
    }

    /** With the lock on, the list of recent apps shows no picture of the content. */
    private fun hideFromRecents() {
        if (AppLockStore.isLockEnabled(activity)) activity.window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else activity.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
    }

    /** For the settings: whether it is on, and what opens it. */
    fun summary(): String {
        val hasPin = AppLockStore.hasPin(activity)
        return activity.getString(
            when {
                !AppLockStore.isLockEnabled(activity) -> R.string.lock_off
                hasPin && AppLockStore.isBiometricEnabled(activity) -> R.string.lock_pin_and_phone
                hasPin -> R.string.lock_pin
                else -> R.string.lock_phone
            }
        )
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
        txtLockError.text = activity.getString(R.string.lock_why)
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
                        txtLockError.setTextColor(activity.getColor(R.color.z9_warn))
                        txtLockError.text = errString
                    }
                }
            )
            val info = BiometricPrompt.PromptInfo.Builder()
                .setTitle(activity.getString(R.string.lock_unlock))
                .setSubtitle(activity.getString(R.string.lock_why))
                .setAllowedAuthenticators(authenticators)
                .build()
            prompt.authenticate(info)
            return
        }
        val km = activity.getSystemService(KeyguardManager::class.java)
        @Suppress("DEPRECATION")
        val lockIntent: Intent? = km?.createConfirmDeviceCredentialIntent(activity.getString(R.string.lock_unlock), activity.getString(R.string.lock_why))
        if (lockIntent != null) {
            launchLegacyUnlock(lockIntent)
        } else if (!AppLockStore.hasPin(activity)) {
            Toast.makeText(activity, activity.getString(R.string.lock_no_phone_lock), Toast.LENGTH_LONG).show()
            onAppUnlocked()
        }
    }

    fun showDialog(onSaved: () -> Unit) {
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 28, 48, 12)
        }
        val chkEnable = CheckBox(activity).apply {
            setText(R.string.lock_require)
            isChecked = AppLockStore.isLockEnabled(activity)
            setTextColor(activity.getColor(R.color.z9_text))
        }
        val chkBio = CheckBox(activity).apply {
            setText(R.string.lock_allow_phone)
            isChecked = AppLockStore.isBiometricEnabled(activity)
            setTextColor(activity.getColor(R.color.z9_text))
        }
        val pinInput = EditText(activity).apply {
            hint = activity.getString(if (AppLockStore.hasPin(activity)) R.string.lock_new_pin else R.string.lock_first_pin)
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(activity.getColor(R.color.z9_text))
            setHintTextColor(activity.getColor(R.color.z9_text_muted))
        }
        val pinConfirm = EditText(activity).apply {
            hint = activity.getString(R.string.lock_pin_again)
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(activity.getColor(R.color.z9_text))
            setHintTextColor(activity.getColor(R.color.z9_text_muted))
        }
        box.addView(chkEnable)
        box.addView(chkBio)
        box.addView(pinInput)
        box.addView(pinConfirm)

        val dlg = AlertDialog.Builder(activity)
            .setTitle(R.string.settings_lock)
            .setView(box)
            .setPositiveButton(R.string.save) { _, _ ->
                val p1 = pinInput.text.toString().trim()
                val p2 = pinConfirm.text.toString().trim()
                if (p1.isNotEmpty()) {
                    if (p1.length < 4) {
                        Toast.makeText(activity, activity.getString(R.string.lock_pin_short), Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    if (p1 != p2) {
                        Toast.makeText(activity, activity.getString(R.string.lock_pin_differs), Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    AppLockStore.setPin(activity, p1)
                }
                val wantOn = chkEnable.isChecked
                val wantBio = chkBio.isChecked
                if (wantOn && !wantBio && !AppLockStore.hasPin(activity)) {
                    Toast.makeText(activity, activity.getString(R.string.lock_needs_way), Toast.LENGTH_LONG).show()
                    return@setPositiveButton
                }
                AppLockStore.setBiometricEnabled(activity, wantBio)
                AppLockStore.setLockEnabled(activity, wantOn)
                appUnlocked = true
                hideFromRecents()
                onSaved()
                Toast.makeText(activity, if (wantOn) R.string.lock_now_on else R.string.lock_now_off, Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton(android.R.string.cancel, null)
        if (AppLockStore.hasPin(activity)) {
            dlg.setNeutralButton(activity.getString(R.string.lock_clear_pin)) { _, _ ->
                AppLockStore.clearPin(activity)
                if (!AppLockStore.isBiometricEnabled(activity)) AppLockStore.setLockEnabled(activity, false)
                hideFromRecents()
                onSaved()
                Toast.makeText(activity, activity.getString(R.string.lock_pin_cleared), Toast.LENGTH_SHORT).show()
            }
        }
        dlg.show()
    }
}
