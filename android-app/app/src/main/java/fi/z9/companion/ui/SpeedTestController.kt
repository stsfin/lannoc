package fi.z9.companion.ui

import android.text.format.DateUtils
import android.view.View
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.SpeedHistory
import fi.z9.companion.scan.SpeedNet
import fi.z9.companion.scan.SpeedResult
import fi.z9.companion.scan.SpeedState.Phase
import fi.z9.companion.scan.SpeedTest
import java.text.DateFormat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** *Scan → Speed*: measured by the phone with M-Lab, once the user has agreed, or by a paired Z9 server. Shows the last results too. */
class SpeedTestController(private val activity: AppCompatActivity, private val openSettings: () -> Unit) {
    private val panel: View = activity.findViewById(R.id.scanSpeed)
    private val button: Button = activity.findViewById(R.id.btnSpeedStart)
    private val status: TextView = activity.findViewById(R.id.txtSpeedStatus)
    private val down: TextView = activity.findViewById(R.id.txtSpeedDown)
    private val up: TextView = activity.findViewById(R.id.txtSpeedUp)
    private val netRow: View = activity.findViewById(R.id.rowSpeedNet)
    private val netIcon: ImageView = activity.findViewById(R.id.imgSpeedNet)
    private val netText: TextView = activity.findViewById(R.id.txtSpeedNet)
    private val historyBox: View = activity.findViewById(R.id.speedHistory)
    private val historyList: LinearLayout = activity.findViewById(R.id.speedList)
    private val note: TextView = activity.findViewById(R.id.txtSpeedNote)
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener { if (SpeedTest.state.running) SpeedTest.stop() else begin() }
        activity.findViewById<View>(R.id.btnSpeedChange).setOnClickListener { openSettings() }
        activity.findViewById<View>(R.id.btnSpeedClear).setOnClickListener { askClear() }
        SpeedTest.onChange = redraw
        render()
    }

    fun show(visible: Boolean) {
        panel.showIf(visible)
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
            server != null -> SpeedTest.start(activity, server)
            chosen.isNotEmpty() -> { // never M-Lab instead without being told
                Toast.makeText(activity, R.string.speed_server_gone, Toast.LENGTH_LONG).show()
                openSettings()
            }
            HostPrefsStore.isMlabAllowed(activity) -> SpeedTest.start(activity, null)
            else -> MlabConsent.ask(
                activity,
                R.string.speed_consent_yes,
                useZ9 = if (servers().isEmpty()) null else ({ chooseServer() }),
            ) {
                HostPrefsStore.setMlabAllowed(activity, true)
                SpeedTest.start(activity, null)
            }
        }
    }

    private fun chooseServer() {
        val servers = servers()
        fun use(server: Z9Instance) {
            HostPrefsStore.setSpeedServer(activity, server.id)
            SpeedTest.start(activity, server)
        }
        if (servers.size == 1) return use(servers.first())
        AlertDialog.Builder(activity)
            .setTitle(R.string.map_which)
            .setItems(servers.map { it.name }.toTypedArray()) { _, i -> use(servers[i]) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun askClear() {
        AlertDialog.Builder(activity)
            .setMessage(R.string.speed_history_clear_ask)
            .setPositiveButton(R.string.speed_history_clear) { _, _ ->
                SpeedHistory.clear(activity)
                SpeedTest.forget()
                render()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun number(value: Double?): String = value?.let { String.format("%.1f", it) } ?: "—"

    private fun latency(value: Double?): String =
        value?.let { activity.getString(R.string.speed_ms, String.format(if (it < 10) "%.1f" else "%.0f", it)) } ?: "—"

    private fun time(at: Long): String {
        val clock = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(at))
        return if (DateUtils.isToday(at)) activity.getString(R.string.speed_today, clock)
        else SimpleDateFormat("d MMM", Locale.getDefault()).format(Date(at)) + " " + clock
    }

    private fun render() {
        val s = SpeedTest.state
        val results = SpeedHistory.list(activity)
        val last = results.firstOrNull().takeIf { s.phase == Phase.IDLE } // after a start of the app: what was measured last
        val chosen = HostPrefsStore.getSpeedServer(activity)
        val via = if (s.phase != Phase.IDLE) s.via else servers().firstOrNull { it.id == chosen }?.name.orEmpty()
        button.setText(if (s.running) R.string.scan_stop else if (results.isEmpty()) R.string.speed_start else R.string.speed_again)
        status.text = when (s.phase) {
            Phase.IDLE -> if (last == null) activity.getString(R.string.speed_intro) else ""
            Phase.LOCATING -> activity.getString(R.string.speed_locating)
            Phase.SERVER -> activity.getString(R.string.speed_testing_z9, via)
            Phase.DOWNLOAD -> activity.getString(R.string.speed_testing_down)
            Phase.UPLOAD -> activity.getString(R.string.speed_testing_up)
            Phase.DONE -> ""
            Phase.STOPPED -> activity.getString(if (via.isEmpty()) R.string.speed_stopped else R.string.speed_stopped_z9)
            Phase.FAILED -> activity.getString(R.string.speed_failed, s.error)
        }
        status.showIf(status.text.isNotEmpty())
        down.text = number(last?.downloadMbps ?: s.downloadMbps)
        up.text = number(last?.uploadMbps ?: s.uploadMbps)
        netRow.showIf(last != null || s.phase == Phase.DONE)
        if (last != null) showNet(last.net, last.by, listOf(latency(last.latencyMs), time(last.at)))
        else showNet(s.net, s.via, listOf(latency(s.latencyMs), s.server))
        note.text = if (via.isEmpty()) activity.getString(R.string.speed_note_mlab) else activity.getString(R.string.speed_note_z9, via)
        renderHistory(results)
    }

    private fun showNet(net: SpeedNet, by: String, details: List<String>) {
        netIcon.setImageResource(icon(net))
        val where = when (net) {
            SpeedNet.WIFI -> activity.getString(R.string.speed_on_wifi)
            SpeedNet.MOBILE -> activity.getString(R.string.speed_on_mobile)
            SpeedNet.CABLE -> activity.getString(R.string.speed_on_cable)
            SpeedNet.SERVER -> activity.getString(R.string.speed_on_server, by)
            SpeedNet.OTHER -> activity.getString(R.string.speed_on_other)
        }
        netText.text = (listOf(where) + details).filter { it.isNotEmpty() && it != "—" }.joinToString(" · ")
    }

    private fun icon(net: SpeedNet): Int = when (net) {
        SpeedNet.WIFI -> R.drawable.ic_z9_wifi
        SpeedNet.MOBILE -> R.drawable.ic_z9_phone
        SpeedNet.CABLE -> R.drawable.ic_z9_cable
        SpeedNet.SERVER -> R.drawable.ic_z9_server
        SpeedNet.OTHER -> R.drawable.ic_z9_globe
    }

    private fun netName(net: SpeedNet): Int = when (net) {
        SpeedNet.WIFI -> R.string.speed_net_wifi
        SpeedNet.MOBILE -> R.string.speed_net_mobile
        SpeedNet.CABLE -> R.string.speed_net_cable
        SpeedNet.SERVER -> R.string.speed_net_server
        SpeedNet.OTHER -> R.string.speed_net_other
    }

    private fun renderHistory(results: List<SpeedResult>) {
        historyBox.showIf(results.isNotEmpty())
        historyList.removeAllViews()
        val fastest = results.mapNotNull { it.downloadMbps }.maxOrNull()?.coerceAtLeast(0.1) ?: 1.0
        results.forEachIndexed { i, r ->
            val line = historyList.addLine(R.layout.item_speed)
            line.findViewById<ImageView>(R.id.speedNet).apply {
                setImageResource(icon(r.net))
                contentDescription = activity.getString(netName(r.net))
                importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
            }
            line.findViewById<TextView>(R.id.speedWhen).text = time(r.at)
            line.findViewById<TextView>(R.id.speedDown).text = number(r.downloadMbps)
            line.findViewById<TextView>(R.id.speedUp).text = number(r.uploadMbps)
            line.findViewById<TextView>(R.id.speedMs).text = latency(r.latencyMs)
            line.findViewById<MeterView>(R.id.speedMeter)
                .show((r.downloadMbps ?: 0.0) / fastest, activity.getColor(if (i == 0) R.color.z9_accent else R.color.z9_cell), track = false)
        }
    }
}
