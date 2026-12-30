package fi.z9.companion.scan

import android.os.Handler
import android.os.Looper
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/** One M-Lab NDT7 server returned by https://locate.measurementlab.net/v2/nearest/ndt/ndt7. */
data class MlabServer(
    val downloadUrl: String,
    val uploadUrl: String,
    val location: String,
    val machine: String,
)

/** Live state of an M-Lab NDT7 speed test. */
data class SpeedState(
    val phase: Phase = Phase.IDLE,
    val server: String = "",
    val downloadMbps: Double? = null,
    val uploadMbps: Double? = null,
    val latencyMs: Double? = null,
    val error: String = "",
) {
    enum class Phase { IDLE, LOCATING, DOWNLOAD, UPLOAD, DONE, STOPPED, FAILED }
    val running get() = phase == Phase.LOCATING || phase == Phase.DOWNLOAD || phase == Phase.UPLOAD
}

/** Pure-Kotlin M-Lab Locate v2 and NDT7 measurement parser (tested on the JVM without Android). */
object MlabLogic {
    const val LOCATE_URL = "https://locate.measurementlab.net/v2/nearest/ndt/ndt7"
    const val SUBPROTOCOL = "net.measurementlab.ndt.v7"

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

/** Runs an on-demand M-Lab NDT7 speed test (Download + Upload + Latency) over OkHttp WebSockets. */
object MlabSpeedTest {
    private const val UPLOAD_DURATION_MS = 10_000L
    private const val CHUNK_BYTES = 65_536
    private const val MAX_QUEUE_BYTES = 524_288L

    private val main = Handler(Looper.getMainLooper())
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    private var stopFlag = AtomicBoolean(true)

    @Volatile
    var state = SpeedState()
        private set

    var onChange: (() -> Unit)? = null

    private fun update(change: (SpeedState) -> SpeedState) {
        state = change(state)
        main.post { onChange?.invoke() }
    }

    fun start() {
        if (state.running) return
        val mine = AtomicBoolean(false)
        stopFlag = mine
        update { SpeedState(phase = SpeedState.Phase.LOCATING) }
        Thread({ runTest(mine) }, "z9-mlab-ndt7").start()
    }

    fun stop() {
        stopFlag.set(true)
    }

    private fun runTest(stop: AtomicBoolean) {
        try {
            val req = Request.Builder()
                .url(MlabLogic.LOCATE_URL)
                .header("User-Agent", "Z9Companion-Android/1.0")
                .build()
            val bodyText = client.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) error("M-Lab locate HTTP ${resp.code}")
                resp.body?.string().orEmpty()
            }
            if (stop.get()) return update { it.copy(phase = SpeedState.Phase.STOPPED) }
            val srv = MlabLogic.parseLocate(bodyText) ?: error("No M-Lab NDT7 server available right now.")
            update { it.copy(phase = SpeedState.Phase.DOWNLOAD, server = srv.location) }

            runDownload(srv.downloadUrl, stop)
            if (stop.get()) return update { it.copy(phase = SpeedState.Phase.STOPPED) }

            update { it.copy(phase = SpeedState.Phase.UPLOAD) }
            runUpload(srv.uploadUrl, stop)
            if (stop.get()) return update { it.copy(phase = SpeedState.Phase.STOPPED) }

            update { it.copy(phase = SpeedState.Phase.DONE) }
        } catch (e: Exception) {
            if (stop.get()) {
                update { it.copy(phase = SpeedState.Phase.STOPPED) }
            } else {
                update { it.copy(phase = SpeedState.Phase.FAILED, error = e.message ?: e.javaClass.simpleName) }
            }
        }
    }

    private fun runDownload(url: String, stop: AtomicBoolean) {
        val done = CountDownLatch(1)
        val startedNs = System.nanoTime()
        var totalBytes = 0L
        var lastUiMs = 0L
        val wsReq = Request.Builder()
            .url(url)
            .header("Sec-WebSocket-Protocol", MlabLogic.SUBPROTOCOL)
            .build()
        val ws = client.newWebSocket(wsReq, object : WebSocketListener() {
            override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                if (stop.get()) {
                    webSocket.close(1000, "cancelled")
                    return
                }
                totalBytes += bytes.size
                val nowMs = System.currentTimeMillis()
                if (nowMs - lastUiMs >= 200L) {
                    lastUiMs = nowMs
                    val elapsedUs = (System.nanoTime() - startedNs) / 1_000L
                    val rate = MlabLogic.mbps(totalBytes, elapsedUs)
                    if (rate != null) update { it.copy(downloadMbps = rate) }
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (stop.get()) {
                    webSocket.close(1000, "cancelled")
                    return
                }
                val (rate, rtt) = MlabLogic.parseMeasurement(text, isDownload = true)
                if (rate != null || rtt != null) {
                    update { it.copy(downloadMbps = rate ?: it.downloadMbps, latencyMs = rtt ?: it.latencyMs) }
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                done.countDown()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                done.countDown()
            }
        })
        waitWithCancel(done, ws, stop, 14_000L)
    }

    private fun runUpload(url: String, stop: AtomicBoolean) {
        val done = CountDownLatch(1)
        val opened = CountDownLatch(1)
        val wsReq = Request.Builder()
            .url(url)
            .header("Sec-WebSocket-Protocol", MlabLogic.SUBPROTOCOL)
            .build()
        val ws = client.newWebSocket(wsReq, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                opened.countDown()
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (stop.get()) {
                    webSocket.close(1000, "cancelled")
                    return
                }
                val (rate, rtt) = MlabLogic.parseMeasurement(text, isDownload = false)
                if (rate != null || rtt != null) {
                    update { it.copy(uploadMbps = rate ?: it.uploadMbps, latencyMs = it.latencyMs ?: rtt) }
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                opened.countDown()
                done.countDown()
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                opened.countDown()
                done.countDown()
            }
        })
        if (!opened.await(6, TimeUnit.SECONDS)) {
            ws.cancel()
            return
        }
        val chunk = ByteArray(CHUNK_BYTES).toByteString()
        val startedNs = System.nanoTime()
        var sentBytes = 0L
        var lastUiMs = 0L
        val until = System.currentTimeMillis() + UPLOAD_DURATION_MS
        while (!stop.get() && done.count > 0 && System.currentTimeMillis() < until) {
            if (ws.queueSize() < MAX_QUEUE_BYTES) {
                if (!ws.send(chunk)) break
                sentBytes += CHUNK_BYTES
                val nowMs = System.currentTimeMillis()
                if (nowMs - lastUiMs >= 250L) {
                    lastUiMs = nowMs
                    val elapsedUs = (System.nanoTime() - startedNs) / 1_000L
                    val approx = MlabLogic.mbps(sentBytes - ws.queueSize(), elapsedUs)
                    if (approx != null && state.uploadMbps == null) update { it.copy(uploadMbps = approx) }
                }
            } else {
                try { Thread.sleep(10) } catch (_: InterruptedException) { break }
            }
        }
        ws.close(1000, "done")
        waitWithCancel(done, ws, stop, 3_000L)
    }

    private fun waitWithCancel(latch: CountDownLatch, ws: WebSocket, stop: AtomicBoolean, maxMs: Long) {
        val until = System.currentTimeMillis() + maxMs
        while (latch.count > 0 && System.currentTimeMillis() < until) {
            if (stop.get()) {
                ws.cancel()
                return
            }
            latch.await(150, TimeUnit.MILLISECONDS)
        }
        if (latch.count > 0) ws.cancel()
    }
}
