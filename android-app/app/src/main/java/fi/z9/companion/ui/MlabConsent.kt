package fi.z9.companion.ui

import android.text.SpannableString
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R

/** Asks before anything goes to M-Lab, which publishes the address of whoever tests. Its terms ask for this too. */
object MlabConsent {
    /** [other] is a second way out, such as the own Z9 server: its text and what it does. */
    fun ask(activity: AppCompatActivity, agreeText: Int, other: Pair<Int, () -> Unit>? = null, onRefuse: () -> Unit = {}, onAgree: () -> Unit) {
        val text = SpannableString(activity.getString(R.string.speed_consent_text))
        Linkify.addLinks(text, Linkify.WEB_URLS)
        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.speed_consent_title)
            .setMessage(text)
            .setPositiveButton(agreeText) { _, _ -> onAgree() }
            .setNegativeButton(android.R.string.cancel) { _, _ -> onRefuse() }
            .setOnCancelListener { onRefuse() }
        if (other != null) dialog.setNeutralButton(other.first) { _, _ -> other.second() }
        dialog.show().findViewById<TextView>(android.R.id.message)?.movementMethod = LinkMovementMethod.getInstance()
    }
}
