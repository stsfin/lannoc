package fi.z9.companion.service

import android.webkit.CookieManager
import fi.z9.companion.PinnedHttp
import fi.z9.companion.Z9Instance
import org.json.JSONObject

/** Tells the server that its page inside the app is on this paired phone. The page then asks for the PIN of the account only. */
object PageSignIn {
    private const val COOKIE = "z9_browser"

    /** The page is known until the server says otherwise, so a page that used up its tries is not made known again. */
    fun isKnown(server: Z9Instance): Boolean = hasCookie(CookieManager.getInstance().getCookie(server.url))

    internal fun hasCookie(cookies: String?): Boolean =
        cookies.orEmpty().split(';').any { it.trim().startsWith("$COOKIE=") && it.trim().length > COOKIE.length + 1 }

    /** What the server gives for the page. "" when the account has no PIN, or the server is older than this. */
    fun cookieFor(server: Z9Instance): String {
        val (code, res) = PinnedHttp.postJson("${server.url}/api/v64/android-companion/page", server.certSha256, JSONObject(), server.token)
        return if (code == 200) res.optString("cookie").takeIf(::hasCookie).orEmpty() else ""
    }
}
