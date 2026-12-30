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

    fun open(ctx: Context, url: String) {
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(ctx, R.string.host_no_browser, Toast.LENGTH_LONG).show()
        }
    }
}
