package fi.z9.companion.ui

import android.text.SpannableString
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R

/** Asks before anything goes to M-Lab, which publishes the address of whoever tests. Its terms ask for this too. */
object MlabConsent {
    /** [useZ9] starts the test with a paired server instead. It is missing in the settings, where the server is chosen next to this. */
    fun ask(activity: AppCompatActivity, agreeText: Int, useZ9: (() -> Unit)? = null, onRefuse: () -> Unit = {}, onAgree: () -> Unit) {
        val withoutMlab = when {
            useZ9 != null -> R.string.speed_consent_z9
            InstanceStore.list(activity).any { !it.revoked } -> R.string.speed_consent_z9_settings
            else -> R.string.speed_consent_no_z9
        }
        val text = SpannableString(activity.getString(R.string.speed_consent_text, activity.getString(withoutMlab)))
        Linkify.addLinks(text, Linkify.WEB_URLS)
        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.speed_consent_title)
            .setMessage(text)
            .setPositiveButton(agreeText) { _, _ -> onAgree() }
            .setNegativeButton(android.R.string.cancel) { _, _ -> onRefuse() }
            .setOnCancelListener { onRefuse() }
        if (useZ9 != null) dialog.setNeutralButton(R.string.speed_use_z9) { _, _ -> useZ9() }
        dialog.show().findViewById<TextView>(android.R.id.message)?.movementMethod = LinkMovementMethod.getInstance()
    }
}
