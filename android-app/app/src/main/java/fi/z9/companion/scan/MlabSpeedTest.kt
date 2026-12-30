package fi.z9.companion.scan

import fi.z9.companion.R
import fi.z9.companion.TextError
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject

/** One M-Lab NDT7 server returned by https://locate.measurementlab.net/v2/nearest/ndt/ndt7. */
data class MlabServer(
    val downloadUrl: String,
    val uploadUrl: String,
    val location: String,
    val machine: String,
)

/** Pure-Kotlin M-Lab Locate v2 and NDT7 measurement parser (tested on the JVM without Android). */
object MlabLogic {
    const val LOCATE_URL = "https://locate.measurementlab.net/v2/nearest/ndt/ndt7"
    const val SUBPROTOCOL = "net.measurementlab.ndt.v7"

    /** Why M-Lab gives no server, or null when it does. */
    fun refusal(code: Int): TextError? = when (code) {
        200 -> null
        204, 429 -> TextError(R.string.error_mlab_limit)
        else -> TextError(R.string.error_mlab_code, code)
    }

    fun parseLocate(jsonText: String): MlabServer? {
        val root = try { JSONObject(jsonText) } catch (_: Exception) { return null }
        val results = root.optJSONArray("results") ?: return null
        for (i in 0 until results.length()) {
            val item = results.optJSONObject(i) ?: continue
            val urls = item.optJSONObject("urls") ?: continue
            val dl = urls.optString("wss:///ndt/v7/download").trim()
            val ul = urls.optString("wss:///ndt/v7/upload").trim()
            if (dl.startsWith("wss://") && ul.startsWith("wss://")) {
                val loc = item.optJSONObject("location")
                val city = loc?.optString("city").orEmpty().trim()
                val country = loc?.optString("country").orEmpty().trim()
                val place = listOf(city, country).filter { it.isNotEmpty() }.joinToString(", ")
                val machine = item.optString("machine").trim()
                return MlabServer(dl, ul, place.ifEmpty { machine }, machine)
            }
        }
        return null
    }

    /** Computes throughput in Mbps from bytes and elapsed microseconds (or null if elapsed <= 0). */
    fun mbps(bytes: Long, elapsedUs: Long): Double? {
        if (bytes <= 0L || elapsedUs <= 0L) return null
        return (bytes.toDouble() * 8.0) / elapsedUs.toDouble()
    }

    /** Parses an NDT7 JSON message from the server and returns Pair(mbps, minRttMs). */
    fun parseMeasurement(jsonText: String, isDownload: Boolean): Pair<Double?, Double?> {
        val obj = try { JSONObject(jsonText) } catch (_: Exception) { return null to null }
        val tcp = obj.optJSONObject("TCPInfo")
        val app = obj.optJSONObject("AppInfo")
        val minRttMs = tcp?.optLong("MinRTT", 0L)?.takeIf { it > 0L }?.let { it / 1000.0 }
        val rate = if (isDownload) {
            val bytes = tcp?.optLong("BytesAcked", 0L)?.takeIf { it > 0L }
                ?: app?.optLong("NumBytes", 0L) ?: 0L
            val elapsed = tcp?.optLong("ElapsedTime", 0L)?.takeIf { it > 0L }
                ?: app?.optLong("ElapsedTime", 0L) ?: 0L
            mbps(bytes, elapsed)
        } else {
            val bytes = tcp?.optLong("BytesReceived", 0L)?.takeIf { it > 0L }
                ?: app?.optLong("NumBytes", 0L) ?: 0L
            val elapsed = tcp?.optLong("ElapsedTime", 0L)?.takeIf { it > 0L }
                ?: app?.optLong("ElapsedTime", 0L) ?: 0L
            mbps(bytes, elapsed)
        }
        return rate to minRttMs
    }
}

/** Measures the phone's own connection with M-Lab: download, upload and latency over OkHttp WebSockets. */
object MlabSpeedTest {
    private const val UPLOAD_DURATION_MS = 10_000L
    private const val CHUNK_BYTES = 65_536
    private const val MAX_QUEUE_BYTES = 524_288L

    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    /** Raises when nothing could be measured. Returns early when the job was stopped. */
    fun run(job: SpeedJob, show: ((SpeedState) -> SpeedState) -> Unit) {
        val req = Request.Builder().url(MlabLogic.LOCATE_URL).header("User-Agent", "Z9Companion-Android/1.0").build()
        val body = client.newCall(req).also(job::hold).execute().use { resp ->
            MlabLogic.refusal(resp.code)?.let { throw it }
            resp.body?.string().orEmpty()
        }
        val srv = MlabLogic.parseLocate(body) ?: throw TextError(R.string.error_mlab_none)
        if (job.isStopped) return
        show { it.copy(phase = SpeedState.Phase.DOWNLOAD, server = srv.location) }
        download(srv.downloadUrl, job, show)
        if (job.isStopped) return
        show { it.copy(phase = SpeedState.Phase.UPLOAD) }
        upload(srv.uploadUrl, job, show)
    }

    /** What one direction has measured. The numbers of the server are better than those counted here, once it sends some. */
    private class Meter {
        val opened = CountDownLatch(1)
        val done = CountDownLatch(1)
        val startedNs = AtomicLong(0L)
        val measured = AtomicBoolean(false)
        val fromServer = AtomicBoolean(false)
        val failure = AtomicReference<String>("")

        fun elapsedUs(): Long = (System.nanoTime() - startedNs.get()) / 1_000L

        fun open() {
            startedNs.set(System.nanoTime())
            opened.countDown()
        }

        fun end() {
            opened.countDown()
            done.countDown()
        }

        fun orFail(job: SpeedJob) {
            if (!job.isStopped && !measured.get()) throw failure.get().let { if (it.isEmpty()) TextError(R.string.error_mlab_silent) else IllegalStateException(it) }
        }
    }

    private abstract class Listener(private val job: SpeedJob, protected val meter: Meter) : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) = meter.open()

        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            if (!cancelled(webSocket)) counted(bytes.size)
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            if (!cancelled(webSocket)) reported(text)
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(1000, null)
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = meter.end()

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            meter.failure.set(response?.let { "HTTP ${it.code}" } ?: t.message ?: t.javaClass.simpleName)
            meter.end()
        }

        open fun counted(bytes: Int) {}
        abstract fun reported(text: String)

        private fun cancelled(webSocket: WebSocket): Boolean {
            if (job.isStopped) webSocket.cancel()
            return job.isStopped
        }
    }

    private fun connect(url: String, listener: WebSocketListener): WebSocket =
        client.newWebSocket(Request.Builder().url(url).header("Sec-WebSocket-Protocol", MlabLogic.SUBPROTOCOL).build(), listener)

    private fun download(url: String, job: SpeedJob, show: ((SpeedState) -> SpeedState) -> Unit) {
        val meter = Meter()
        val ws = connect(url, object : Listener(job, meter) {
            private var total = 0L
            private var shownAt = 0L

            override fun counted(bytes: Int) {
                total += bytes
                val now = System.currentTimeMillis()
                if (now - shownAt < 200L || meter.fromServer.get()) return
                shownAt = now
                val rate = MlabLogic.mbps(total, meter.elapsedUs()) ?: return
                meter.measured.set(true)
                show { it.copy(downloadMbps = rate) }
            }

            override fun reported(text: String) {
                val (rate, rtt) = MlabLogic.parseMeasurement(text, isDownload = true)
                if (rate != null) {
                    meter.fromServer.set(true)
                    meter.measured.set(true)
                }
                if (rate != null || rtt != null) show { it.copy(downloadMbps = rate ?: it.downloadMbps, latencyMs = rtt ?: it.latencyMs) }
            }
        })
        waitWithCancel(meter.done, ws, job, 14_000L)
        meter.orFail(job)
    }

    private fun upload(url: String, job: SpeedJob, show: ((SpeedState) -> SpeedState) -> Unit) {
        val meter = Meter()
        val ws = connect(url, object : Listener(job, meter) {
            override fun reported(text: String) {
                val (rate, rtt) = MlabLogic.parseMeasurement(text, isDownload = false)
                if (rate != null) {
                    meter.fromServer.set(true)
                    meter.measured.set(true)
                }
                if (rate != null || rtt != null) show { it.copy(uploadMbps = rate ?: it.uploadMbps, latencyMs = it.latencyMs ?: rtt) }
            }
        })
        waitWithCancel(meter.opened, ws, job, 6_000L)
        val chunk = ByteArray(CHUNK_BYTES).toByteString()
        var sent = 0L
        var shownAt = 0L
        val until = System.currentTimeMillis() + UPLOAD_DURATION_MS
        while (!job.isStopped && meter.startedNs.get() != 0L && meter.done.count > 0 && System.currentTimeMillis() < until) {
            if (ws.queueSize() >= MAX_QUEUE_BYTES) {
                Thread.sleep(10)
            } else {
                if (!ws.send(chunk)) break
                sent += CHUNK_BYTES
            }
            val now = System.currentTimeMillis()
            if (now - shownAt < 250L || meter.fromServer.get()) continue
            shownAt = now
            val rate = MlabLogic.mbps(sent - ws.queueSize(), meter.elapsedUs()) ?: continue
            meter.measured.set(true)
            show { it.copy(uploadMbps = rate) }
        }
        ws.close(1000, "done")
        waitWithCancel(meter.done, ws, job, 3_000L)
        meter.orFail(job)
    }

    private fun waitWithCancel(latch: CountDownLatch, ws: WebSocket, job: SpeedJob, maxMs: Long) {
        val until = System.currentTimeMillis() + maxMs
        while (latch.count > 0 && System.currentTimeMillis() < until) {
            if (job.isStopped) {
                ws.cancel()
                return
            }
            latch.await(150, TimeUnit.MILLISECONDS)
        }
        if (latch.count > 0) ws.cancel()
    }
}
