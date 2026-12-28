package fi.z9.companion

import java.net.URI

/** True when both addresses have the same scheme, host and port. A comparison of the text would take
 *  `https://z9.example.evil.test` and `https://z9.example@evil.test` for a page of `https://z9.example`. */
fun sameOrigin(a: String, b: String): Boolean {
    val x = originOf(a) ?: return false
    return x == originOf(b)
}

private fun originOf(url: String): Triple<String, String, Int>? {
    val u = try { URI(url.trim().substringBefore('#').substringBefore('?')) } catch (_: Exception) { return null }
    val scheme = u.scheme?.lowercase() ?: return null
    val host = u.host?.lowercase() ?: return null
    val port = if (u.port >= 0) u.port else if (scheme == "https") 443 else 80
    return Triple(scheme, host, port)
}
