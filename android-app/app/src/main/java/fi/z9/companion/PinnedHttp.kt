package fi.z9.companion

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

    fun sha256Hex(cert: X509Certificate): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(cert.encoded)
        return digest.joinToString("") { "%02x".format(it) }
    }

    /**
     * Builds an OkHttpClient that strictly pins [certSha256] when non-empty.
     * Any other certificate presented at the same URL is rejected with CertificateException.
     */
    fun clientFor(certSha256: String, readTimeoutSec: Long = 30): OkHttpClient {
        val pin = certSha256.trim().lowercase()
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
                    val actual = sha256Hex(chain[0])
                    if (!actual.equals(pin, ignoreCase = true)) {
                        throw CertificateException(
                            "Pinned certificate mismatch: expected ${pin.take(12)}…, got ${actual.take(12)}…"
                        )
                    }
                }
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            }
            val ssl = SSLContext.getInstance("TLS")
            ssl.init(null, arrayOf(tm), SecureRandom())
            builder.sslSocketFactory(ssl.socketFactory, tm)
            // Certificate identity is already strictly pinned by SHA-256 leaf fingerprint,
            // allowing self-signed LAN/VPN Z9 servers while refusing any other certificate.
            builder.hostnameVerifier { _, session ->
                val certs = session.peerCertificates
                val leaf = certs.firstOrNull() as? X509Certificate ?: return@hostnameVerifier false
                sha256Hex(leaf).equals(pin, ignoreCase = true)
            }
        }
        return builder.build()
    }

    fun postJson(
        url: String,
        certSha256: String,
        body: JSONObject,
        bearerToken: String? = null,
    ): Pair<Int, JSONObject> {
        val client = clientFor(certSha256, readTimeoutSec = 20)
        val reqBuilder = Request.Builder()
            .url(url)
            .post(body.toString().toRequestBody(JSON_MEDIA))
        if (!bearerToken.isNullOrBlank()) {
            reqBuilder.header("Authorization", "Bearer $bearerToken")
        }
        client.newCall(reqBuilder.build()).execute().use { resp ->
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
