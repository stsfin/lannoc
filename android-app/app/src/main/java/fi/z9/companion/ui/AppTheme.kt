package fi.z9.companion.ui

import android.content.Context
import android.webkit.WebView
import androidx.appcompat.app.AppCompatDelegate
import fi.z9.companion.scan.HostPrefsStore

/** Dark, light, or as the phone. Every window calls this in attachBaseContext, before super: its colours are decided there. */
object AppTheme {
    private var webViewLoaded = false

    fun apply(ctx: Context) = AppCompatDelegate.setDefaultNightMode(HostPrefsStore.getThemeMode(ctx).nightMode)

    /**
     * For the window with the Mobile tab. The first WebView of an app puts the colours back to those of the phone
     * (https://issuetracker.google.com/issues/37124582): with the dark app on a light phone, everything built or drawn
     * after that tab was light on a dark page. So the first one is made here, before the window has any colours.
     */
    fun applyWithWebView(ctx: Context) {
        if (!webViewLoaded) {
            WebView(ctx.applicationContext).destroy()
            webViewLoaded = true
        }
        apply(ctx)
    }
}
