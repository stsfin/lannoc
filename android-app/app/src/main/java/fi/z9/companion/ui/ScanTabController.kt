package fi.z9.companion.ui

import android.graphics.Color
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R
import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.LanScanner.Step
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.Ports

/** Controls the Scan tab: the devices in the network the phone is in, and the Wi-Fi radar. Works without a paired server. */
class ScanTabController(private val activity: AppCompatActivity, askLocation: () -> Unit) {
    private val button: Button = activity.findViewById(R.id.btnLanScan)
    private val status: TextView = activity.findViewById(R.id.txtScanStatus)
    private val list: LinearLayout = activity.findViewById(R.id.scanList)
    private val devices: View = activity.findViewById(R.id.scanDevices)
    private val showDevices: Button = activity.findViewById(R.id.btnShowDevices)
    private val showRadar: Button = activity.findViewById(R.id.btnShowRadar)
    val radar = WifiRadarController(activity, askLocation)
    private val map = MapCompareController(activity)
    private var radarChosen = false
    private var open = false
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener {
            if (LanScanner.state.running) {
                LanScanner.stop()
            } else {
                MapCompare.forget()
                LanScanner.start(activity)
            }
        }
        LanScanner.onChange = redraw
        MapCompare.onChange = redraw
        radar.bind()
        showDevices.setOnClickListener { choose(false) }
        showRadar.setOnClickListener { choose(true) }
        render()
    }

    private fun choose(radarPage: Boolean) {
        radarChosen = radarPage
        devices.visibility = if (radarPage) View.GONE else View.VISIBLE
        for ((btn, on) in listOf(showDevices to !radarPage, showRadar to radarPage)) {
            btn.setBackgroundResource(if (on) R.drawable.bg_z9_btn_primary else R.drawable.bg_z9_btn_secondary)
            btn.setTextColor(Color.parseColor(if (on) "#F8FAFC" else "#94A3B8"))
        }
        radar.show(open && radarChosen)
    }

    /** The tab is on the screen, or no longer. The radar listens only while it is. */
    fun onVisible(visible: Boolean) {
        open = visible
        if (visible) render() // a server may have been paired or removed
        radar.show(open && radarChosen)
    }

    fun unbind() {
        if (LanScanner.onChange === redraw) LanScanner.onChange = null
        if (MapCompare.onChange === redraw) MapCompare.onChange = null
    }

    private fun render() {
        val s = LanScanner.state
        val count = s.hosts.size
        button.setText(if (s.running) R.string.scan_stop else R.string.scan_start)
        val lines = mutableListOf(
            when (s.step) {
                Step.IDLE -> activity.getString(R.string.scan_intro)
                Step.SEARCHING -> activity.getString(R.string.scan_searching, s.network)
                Step.PORTS -> activity.getString(R.string.scan_ports, count)
                Step.DONE -> activity.getString(R.string.scan_done, count, s.network)
                Step.STOPPED -> activity.getString(R.string.scan_stopped, count)
                Step.NO_NETWORK -> activity.getString(R.string.scan_no_network)
                Step.FAILED -> activity.getString(R.string.scan_failed, s.error)
            }
        )
        if (s.narrowed) lines += activity.getString(R.string.scan_narrowed)
        if (s.pingRefused) lines += activity.getString(R.string.scan_no_ping)
        map.status(s).takeIf { it.isNotEmpty() }?.let { lines += it }
        map.render(s)
        status.text = lines.joinToString("\n")

        list.removeAllViews()
        val inflater = LayoutInflater.from(activity)
        for (host in s.hosts) {
            val card = inflater.inflate(R.layout.item_host, list, false)
            val mapInfo = MapCompare.state.devices[host.ip]
            val role = when (host.role) {
                LanHost.Role.THIS_PHONE -> activity.getString(R.string.scan_this_phone)
                LanHost.Role.ROUTER -> activity.getString(R.string.scan_router)
                LanHost.Role.NONE -> ""
            }
            val localLabel = HostPrefsStore.getLabel(activity, host.ip)
            val kind = HostKind.classify(host, mapInfo, HostPrefsStore.getIcon(activity, host.ip))
            val title = localLabel.ifEmpty { mapInfo?.name.orEmpty().ifEmpty { host.name }.ifEmpty { role.ifEmpty { host.ip } } }
            card.findViewById<ImageView>(R.id.hostIcon).apply {
                setImageResource(HostKindUi.iconRes(kind))
                contentDescription = activity.getString(HostKindUi.labelRes(kind))
            }
            card.findViewById<TextView>(R.id.hostTitle).text = title
            card.findViewById<TextView>(R.id.hostAddress).text = host.ip
            card.findViewById<TextView>(R.id.hostRole).apply {
                text = role
                visibility = if (role.isEmpty() || role == title) View.GONE else View.VISIBLE
            }
            card.findViewById<TextView>(R.id.hostLatency).apply {
                val ms = host.latencyMs
                text = if (ms != null) "${ms} ms" else ""
                visibility = if (ms != null) View.VISIBLE else View.GONE
            }
            card.findViewById<TextView>(R.id.hostPorts).apply {
                text = Ports.text(host.ports)
                visibility = if (host.ports.isEmpty()) View.GONE else View.VISIBLE
            }
            map.describe(card.findViewById(R.id.hostMap), host)
            card.setOnClickListener { HostDetailDialog.show(activity, host) { render() } }
            list.addView(card)
        }
    }
}
