package fi.z9.companion.pairing

import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import org.json.JSONObject

/** Validated QR pairing payload scanned or pasted from Z9 Control Center. */
data class QrPairingPayload(
    val url: String,
    val name: String,
    val pin: String,
    val code: String,
)

/**
 * Pure-Kotlin parser and validator for Z9 Android Companion pairing QR JSON.
 * Kept free of Android framework types so it can be unit-tested on the JVM.
 */
object QrPairingParser {
    sealed class Result {
        data class Ok(val payload: QrPairingPayload) : Result()
        data class Error(val textRes: Int) : Result()
    }

    fun parse(raw: String): Result {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return Result.Error(R.string.qr_invalid)
        val obj = try {
            JSONObject(trimmed)
        } catch (_: Exception) {
            return Result.Error(R.string.qr_invalid)
        }
        val url = obj.optString("u", "").trim().trimEnd('/')
        val name = obj.optString("n", "Z9 Control Center").trim().ifEmpty { "Z9 Control Center" }
        val rawPin = obj.optString("p", "").trim()
        val pin = PinnedHttp.normalizePin(rawPin)
        val code = obj.optString("c", "").trim()

        if (url.isEmpty() || code.isEmpty()) {
            return Result.Error(R.string.qr_incomplete)
        }
        if (!url.startsWith("http://", ignoreCase = true) && !url.startsWith("https://", ignoreCase = true)) {
            return Result.Error(R.string.qr_bad_address)
        }
        if (pin.isNotEmpty() && (pin.length != 64 || !pin.all { it in "0123456789abcdef" })) {
            return Result.Error(R.string.qr_bad_pin)
        }
        return Result.Ok(QrPairingPayload(url = url, name = name, pin = pin, code = code))
    }
}
