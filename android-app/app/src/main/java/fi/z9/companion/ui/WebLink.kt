package fi.z9.companion.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import fi.z9.companion.R

/** Opens a page in the browser of the phone. */
object WebLink {
    const val PRIVACY_POLICY = "https://z9.fi/privacy.html#android"
    const val MANUAL = "https://github.com/stsfin/lannoc/blob/main/docs/manual/android-companion.md"
    const val DISCORD = "https://discord.gg/Cs68Wfebny"
    const val ISSUES = "https://github.com/stsfin/lannoc/issues"
    const val WEBSITE = "https://z9.fi"
    const val SOURCE = "https://github.com/stsfin/lannoc"

    fun open(ctx: Context, url: String) {
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(ctx, R.string.host_no_browser, Toast.LENGTH_LONG).show()
        }
    }
}
