package fi.z9.companion.ui

import android.view.View
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.SpeedState.Phase
import fi.z9.companion.scan.SpeedTest

/** The page *Scan → Speed test*: measured by the phone with M-Lab, once the user has agreed, or by a paired Z9 server. */
class SpeedTestController(private val activity: AppCompatActivity, private val openSettings: () -> Unit) {
    private val panel: View = activity.findViewById(R.id.scanSpeed)
    private val button: Button = activity.findViewById(R.id.btnSpeedStart)
    private val status: TextView = activity.findViewById(R.id.txtSpeedStatus)
    private val down: TextView = activity.findViewById(R.id.txtSpeedDown)
    private val up: TextView = activity.findViewById(R.id.txtSpeedUp)
    private val latency: TextView = activity.findViewById(R.id.txtSpeedLatency)
    private val server: TextView = activity.findViewById(R.id.txtSpeedServer)
    private val note: TextView = activity.findViewById(R.id.txtSpeedNote)
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener { if (SpeedTest.state.running) SpeedTest.stop() else begin() }
        SpeedTest.onChange = redraw
        render()
    }

    fun show(visible: Boolean) {
        panel.visibility = if (visible) View.VISIBLE else View.GONE
        if (visible) render()
    }

    fun unbind() {
        if (SpeedTest.onChange === redraw) SpeedTest.onChange = null
    }

    private fun servers(): List<Z9Instance> = InstanceStore.list(activity).filter { !it.revoked }

    private fun begin() {
        val chosen = HostPrefsStore.getSpeedServer(activity)
        val server = servers().firstOrNull { it.id == chosen }
        when {
            server != null -> SpeedTest.start(server)
            chosen.isNotEmpty() -> { // never M-Lab instead without being told
                Toast.makeText(activity, R.string.speed_server_gone, Toast.LENGTH_LONG).show()
                openSettings()
            }
            HostPrefsStore.isMlabAllowed(activity) -> SpeedTest.start(null)
            else -> MlabConsent.ask(
                activity,
                R.string.speed_consent_yes,
                other = if (servers().isEmpty()) null else R.string.speed_use_z9 to { chooseServer() },
            ) {
                HostPrefsStore.setMlabAllowed(activity, true)
                SpeedTest.start(null)
            }
        }
    }

    private fun chooseServer() {
        val servers = servers()
        fun use(server: Z9Instance) {
            HostPrefsStore.setSpeedServer(activity, server.id)
            SpeedTest.start(server)
        }
        if (servers.size == 1) return use(servers.first())
        AlertDialog.Builder(activity)
            .setTitle(R.string.map_which)
            .setItems(servers.map { it.name }.toTypedArray()) { _, i -> use(servers[i]) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun render() {
        val s = SpeedTest.state
        val chosen = HostPrefsStore.getSpeedServer(activity)
        val via = if (s.phase != Phase.IDLE) s.via else servers().firstOrNull { it.id == chosen }?.name.orEmpty()
        button.setText(if (s.running) R.string.scan_stop else R.string.speed_start)
        status.text = when (s.phase) {
            Phase.IDLE -> if (via.isEmpty()) activity.getString(R.string.speed_intro) else activity.getString(R.string.speed_intro_z9, via)
            Phase.LOCATING -> activity.getString(R.string.speed_locating)
            Phase.SERVER -> activity.getString(R.string.speed_testing_z9, via)
            Phase.DOWNLOAD -> activity.getString(R.string.speed_testing_down)
            Phase.UPLOAD -> activity.getString(R.string.speed_testing_up)
            Phase.DONE -> activity.getString(R.string.speed_done)
            Phase.STOPPED -> activity.getString(if (via.isEmpty()) R.string.speed_stopped else R.string.speed_stopped_z9)
            Phase.FAILED -> activity.getString(R.string.speed_failed, s.error)
        }
        down.text = s.downloadMbps?.let { String.format("%.1f", it) } ?: "—"
        up.text = s.uploadMbps?.let { String.format("%.1f", it) } ?: "—"
        latency.text = s.latencyMs?.let { String.format("%.1f ms", it) } ?: "—"
        server.text = s.server.ifEmpty { "—" }
        note.text = if (via.isEmpty()) activity.getString(R.string.speed_mlab_note) else activity.getString(R.string.speed_z9_note, via)
    }
}
