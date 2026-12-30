package fi.z9.companion.ui

import android.os.Build
import android.text.SpannableString
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R

/** *Settings → Help and about*. */
object HelpPage {
    const val KEY = "help"

    fun open(activity: AppCompatActivity, pages: PageHost) {
        val view = pages.open(KEY, R.layout.page_rows)
        view.findViewById<TextView>(R.id.pageTitle).setText(R.string.help_title)
        val rows = Rows(view.findViewById(R.id.pageRows))
        fun web(titleRes: Int, text: String, url: String) = rows.line(activity.getString(titleRes), text, R.drawable.ic_z9_open) { WebLink.open(activity, url) }

        rows.heading(R.string.help_help)
        web(R.string.help_manual, activity.getString(R.string.help_in_browser), WebLink.MANUAL)
        web(R.string.help_discord, "", WebLink.DISCORD)
        web(R.string.help_report, activity.getString(R.string.help_on_github), WebLink.ISSUES)
        rows.line(activity.getString(R.string.help_need_title), activity.getString(R.string.help_need_text))

        rows.line(activity.getString(R.string.help_spelling), activity.getString(R.string.help_spelling_text), R.drawable.ic_z9_next) {
            SpellingPage.open(activity, pages)
        }

        rows.heading(R.string.help_about)
        val version = activity.packageManager.getPackageInfo(activity.packageName, 0).versionName.orEmpty()
        val name = activity.getString(R.string.app_name)
        rows.line(name, activity.getString(R.string.help_version, version), R.drawable.ic_z9_copy) {
            activity.copyText(activity.getString(R.string.help_copy), "$name $version, Android ${Build.VERSION.RELEASE}")
        }
        web(R.string.privacy_policy, activity.getString(R.string.help_privacy_text), WebLink.PRIVACY_POLICY)
        rows.line(activity.getString(R.string.help_licences), activity.getString(R.string.help_licences_text), R.drawable.ic_z9_next) { licences(activity) }
        web(R.string.help_website, "z9.fi", WebLink.WEBSITE)
        web(R.string.help_source, "GitHub", WebLink.SOURCE)
    }

    private fun licences(activity: AppCompatActivity) {
        val text = SpannableString(activity.getString(R.string.help_licences_full))
        Linkify.addLinks(text, Linkify.WEB_URLS)
        AlertDialog.Builder(activity)
            .setTitle(R.string.help_licences)
            .setMessage(text)
            .setPositiveButton(android.R.string.ok, null)
            .show()
            .findViewById<TextView>(android.R.id.message)?.movementMethod = LinkMovementMethod.getInstance()
    }
}
