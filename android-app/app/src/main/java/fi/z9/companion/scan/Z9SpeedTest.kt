package fi.z9.companion.scan

import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import fi.z9.companion.TextError
import fi.z9.companion.Z9Instance
import org.json.JSONObject

/** Reads the answer of a Z9 server to a speed test (tested on the JVM without Android). */
object Z9SpeedLogic {
    /** The numbers, or an exception with what the server says. */
    fun answer(code: Int, res: JSONObject, before: SpeedState): SpeedState {
        // a server that does not know this address asks for a sign-in
        if (code == 404 || res.optBoolean("requireLogin")) throw TextError(R.string.error_server_old)
        if (code !in 200..299 || !res.optBoolean("ok", false)) error(res.optString("error").ifBlank { "HTTP $code" })
        fun number(key: String) = res.optDouble(key).takeIf { !it.isNaN() && it >= 0 }
        return before.copy(
            server = if (res.optString("source") == "speedtest-tracker") "Speedtest Tracker" else "Cloudflare",
            downloadMbps = number("downMbps"),
            uploadMbps = number("upMbps"),
            latencyMs = number("latencyMs"),
        )
    }
}

/** Lets a paired Z9 server measure its internet line. The phone only asks and shows the answer. */
object Z9SpeedTest {
    /** The Speedtest Tracker of the server may take up to 150 seconds. */
    private const val WAIT_SEC = 190L

    fun run(server: Z9Instance, job: SpeedJob, show: ((SpeedState) -> SpeedState) -> Unit) {
        val (code, res) = PinnedHttp.postJson(
            "${server.url}/api/v64/android-companion/speedtest", server.certSha256, JSONObject(), server.token,
            readTimeoutSec = WAIT_SEC, started = job::hold,
        )
        val got = Z9SpeedLogic.answer(code, res, SpeedState())
        show { it.copy(server = got.server, downloadMbps = got.downloadMbps, uploadMbps = got.uploadMbps, latencyMs = got.latencyMs) }
    }
}
