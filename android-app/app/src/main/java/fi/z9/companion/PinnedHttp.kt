package fi.z9.companion

import okhttp3.Call
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

object PinnedHttp {
    private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()

    internal fun normalizePin(pin: String): String =
        pin.replace(":", "").trim().lowercase()

    internal fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    internal fun matchesRaw(spkiEncoded: ByteArray, certEncoded: ByteArray, pin: String): Boolean {
        val norm = normalizePin(pin)
        if (norm.length != 64 || !norm.all { it in "0123456789abcdef" }) return false
        val normBytes = norm.toByteArray(Charsets.UTF_8)
        return MessageDigest.isEqual(sha256Hex(spkiEncoded).toByteArray(Charsets.UTF_8), normBytes) ||
            MessageDigest.isEqual(sha256Hex(certEncoded).toByteArray(Charsets.UTF_8), normBytes)
    }

    /** The pin is of the public key, which stays when Z9 renews its certificate, or else of the certificate. */
    fun matches(cert: X509Certificate, pin: String): Boolean =
        matchesRaw(cert.publicKey.encoded, cert.encoded, pin)

    /**
     * Builds an OkHttpClient that strictly pins [certSha256] when non-empty: any other certificate at the same URL
     * is rejected with CertificateException. Without a pin the phone checks the certificate as a browser does.
     */
    fun clientFor(certSha256: String, readTimeoutSec: Long = 30): OkHttpClient {
        val pin = normalizePin(certSha256)
        val builder = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .writeTimeout(15, TimeUnit.SECONDS)
            .readTimeout(readTimeoutSec, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)

        if (pin.length == 64 && pin.all { it in "0123456789abcdef" }) {
            val tm = object : X509TrustManager {
                override fun checkClientTrusted(chain: Array<X509Certificate>?, authType: String?) {}
                override fun checkServerTrusted(chain: Array<X509Certificate>?, authType: String?) {
                    if (chain.isNullOrEmpty()) {
                        throw CertificateException("Server presented no TLS certificate")
                    }
                    if (!matches(chain[0], pin)) {
                        throw CertificateException("This is not the Z9 server that was paired: its certificate has another key")
                    }
                }
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            }
            val ssl = SSLContext.getInstance("TLS")
            ssl.init(null, arrayOf(tm), SecureRandom())
            builder.sslSocketFactory(ssl.socketFactory, tm)
            // Certificate identity is already strictly pinned by its fingerprint,
            // allowing self-signed LAN/VPN Z9 servers while refusing any other certificate.
            builder.hostnameVerifier { _, session ->
                val certs = session.peerCertificates
                val leaf = certs.firstOrNull() as? X509Certificate ?: return@hostnameVerifier false
                matches(leaf, pin)
            }
        }
        return builder.build()
    }

    fun postJson(
        url: String,
        certSha256: String,
        body: JSONObject,
        bearerToken: String? = null,
        readTimeoutSec: Long = 20,
        started: (Call) -> Unit = {},
    ): Pair<Int, JSONObject> {
        val client = clientFor(certSha256, readTimeoutSec)
        val reqBuilder = Request.Builder()
            .url(url)
            .post(body.toString().toRequestBody(JSON_MEDIA))
        if (!bearerToken.isNullOrBlank()) {
            reqBuilder.header("Authorization", "Bearer $bearerToken")
        }
        client.newCall(reqBuilder.build()).also(started).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            val json = try {
                JSONObject(raw)
            } catch (_: Exception) {
                JSONObject().put("ok", resp.isSuccessful).put("error", raw.ifBlank { "HTTP ${resp.code}" })
            }
            return resp.code to json
        }
    }
}
