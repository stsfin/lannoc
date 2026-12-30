package fi.z9.companion.ui

import android.view.View
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R
import fi.z9.companion.scan.MlabSpeedTest
import fi.z9.companion.scan.SpeedState.Phase

/** Controls the M-Lab NDT7 Speed Test sub-tab inside Scan. */
class SpeedTestController(private val activity: AppCompatActivity) {
    private val panel: View = activity.findViewById(R.id.scanSpeed)
    private val button: Button = activity.findViewById(R.id.btnSpeedStart)
    private val status: TextView = activity.findViewById(R.id.txtSpeedStatus)
    private val down: TextView = activity.findViewById(R.id.txtSpeedDown)
    private val up: TextView = activity.findViewById(R.id.txtSpeedUp)
    private val latency: TextView = activity.findViewById(R.id.txtSpeedLatency)
    private val server: TextView = activity.findViewById(R.id.txtSpeedServer)
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener {
            if (MlabSpeedTest.state.running) MlabSpeedTest.stop() else MlabSpeedTest.start()
        }
        MlabSpeedTest.onChange = redraw
        render()
    }

    fun show(visible: Boolean) {
        panel.visibility = if (visible) View.VISIBLE else View.GONE
        if (visible) render()
    }

    fun unbind() {
        if (MlabSpeedTest.onChange === redraw) MlabSpeedTest.onChange = null
    }

    private fun render() {
        val s = MlabSpeedTest.state
        button.setText(if (s.running) R.string.scan_stop else R.string.speed_start)
        status.text = when (s.phase) {
            Phase.IDLE -> activity.getString(R.string.speed_intro)
            Phase.LOCATING -> activity.getString(R.string.speed_locating)
            Phase.DOWNLOAD -> activity.getString(R.string.speed_testing_down)
            Phase.UPLOAD -> activity.getString(R.string.speed_testing_up)
            Phase.DONE -> activity.getString(R.string.speed_done)
            Phase.STOPPED -> activity.getString(R.string.speed_stopped)
            Phase.FAILED -> activity.getString(R.string.speed_failed, s.error)
        }
        down.text = s.downloadMbps?.let { String.format("%.1f", it) } ?: "—"
        up.text = s.uploadMbps?.let { String.format("%.1f", it) } ?: "—"
        latency.text = s.latencyMs?.let { String.format("%.1f ms", it) } ?: "—"
        server.text = s.server.ifEmpty { "—" }
    }
}
