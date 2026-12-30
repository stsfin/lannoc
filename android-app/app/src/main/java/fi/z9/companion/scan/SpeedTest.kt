package fi.z9.companion.scan

import android.content.Context
import android.os.Handler
import android.os.Looper
import fi.z9.companion.Z9Instance
import fi.z9.companion.explain
import java.util.concurrent.atomic.AtomicBoolean
import okhttp3.Call

/** What the speed test shows. [via] is the Z9 server that measures its own line, or "" when the phone measures with M-Lab. */
data class SpeedState(
    val phase: Phase = Phase.IDLE,
    val via: String = "",
    val net: SpeedNet = SpeedNet.OTHER,
    val server: String = "",
    val downloadMbps: Double? = null,
    val uploadMbps: Double? = null,
    val latencyMs: Double? = null,
    val error: String = "",
) {
    enum class Phase { IDLE, LOCATING, SERVER, DOWNLOAD, UPLOAD, DONE, STOPPED, FAILED }
    val running get() = phase == Phase.LOCATING || phase == Phase.SERVER || phase == Phase.DOWNLOAD || phase == Phase.UPLOAD
}

/** One running test: whether it was stopped, and the question that waits for an answer. */
class SpeedJob {
    private val stopped = AtomicBoolean(false)
    @Volatile private var call: Call? = null
    val isStopped get() = stopped.get()

    fun hold(next: Call) {
        call = next
        if (isStopped) next.cancel()
    }

    fun stop() {
        stopped.set(true)
        call?.cancel()
    }
}

/** Runs one speed test at a time and keeps its result in [SpeedHistory]. M-Lab must only be asked after the user has agreed (HostPrefsStore.isMlabAllowed). */
object SpeedTest {
    private val main = Handler(Looper.getMainLooper())
    private var job: SpeedJob? = null

    @Volatile
    var state = SpeedState()
        private set
    var onChange: (() -> Unit)? = null

    @Synchronized
    private fun update(mine: SpeedJob, change: (SpeedState) -> SpeedState) {
        if (job !== mine || !state.running) return // too late: this test is over
        state = change(state)
        main.post { onChange?.invoke() }
    }

    /** Measures with [server], or with M-Lab when it is null. */
    @Synchronized
    fun start(ctx: Context, server: Z9Instance?) {
        if (state.running) return
        val app = ctx.applicationContext
        val net = if (server == null) SpeedHistory.currentNet(app) else SpeedNet.SERVER
        val mine = SpeedJob()
        job = mine
        state = SpeedState(phase = if (server == null) SpeedState.Phase.LOCATING else SpeedState.Phase.SERVER, via = server?.name.orEmpty(), net = net)
        onChange?.invoke()
        Thread({
            val show: ((SpeedState) -> SpeedState) -> Unit = { update(mine, it) }
            try {
                if (server == null) MlabSpeedTest.run(mine, show) else Z9SpeedTest.run(server, mine, show)
                val s = state
                if (!mine.isStopped && (s.downloadMbps != null || s.uploadMbps != null)) {
                    SpeedHistory.add(app, SpeedResult(System.currentTimeMillis(), net, s.downloadMbps, s.uploadMbps, s.latencyMs, s.via))
                }
                show { it.copy(phase = if (mine.isStopped) SpeedState.Phase.STOPPED else SpeedState.Phase.DONE) }
            } catch (e: Exception) {
                show {
                    if (mine.isStopped) it.copy(phase = SpeedState.Phase.STOPPED)
                    else it.copy(phase = SpeedState.Phase.FAILED, error = e.explain(app))
                }
            }
        }, "z9-speed-test").start()
    }

    @Synchronized
    fun stop() {
        job?.stop()
    }

    /** After another way to measure was chosen: the old numbers are not from there. */
    @Synchronized
    fun forget() {
        if (state.running) return
        state = SpeedState()
        onChange?.invoke()
    }
}
