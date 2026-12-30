package fi.z9.companion.scan

import android.content.Context
import java.util.concurrent.atomic.AtomicBoolean

/** The Deep Scans of the devices in the list, one at a time. Kept outside of the page, so that turning the phone does not end one. Main thread only. */
object DeepScans {
    private val last = HashMap<String, DeepScanResult>()
    private var running: AtomicBoolean? = null

    var onChange: (() -> Unit)? = null

    fun of(ip: String): DeepScanResult? = last[ip]

    fun start(ctx: Context, host: LanHost, vendor: String, model: String) {
        stop()
        running = DeepScanner.start(ctx, host.ip, host.ports + HostPrefsStore.getCustomPorts(ctx), vendor, model) { res ->
            last[res.ip] = res
            if (!res.running) running = null
            onChange?.invoke()
        }
    }

    fun stop() {
        running?.set(true)
        running = null
        for ((ip, res) in last.toMap()) if (res.running) last[ip] = res.copy(running = false)
        onChange?.invoke()
    }

    /** For a new scan: in another network, the same address is another device. */
    fun forget() {
        stop()
        last.clear()
    }
}
