package fi.z9.companion.ui

import android.graphics.Color
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.EditText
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

/** Controls the Scan tab: local network devices, Wi-Fi radar, and speed test. Works without a paired server. */
class ScanTabController(private val activity: AppCompatActivity, askLocation: () -> Unit) {
    private enum class SubTab { DEVICES, RADAR, SPEED }

    private val button: Button = activity.findViewById(R.id.btnLanScan)
    private val status: TextView = activity.findViewById(R.id.txtScanStatus)
    private val list: LinearLayout = activity.findViewById(R.id.scanList)
    private val devices: View = activity.findViewById(R.id.scanDevices)
    private val showDevices: Button = activity.findViewById(R.id.btnShowDevices)
    private val showRadar: Button = activity.findViewById(R.id.btnShowRadar)
    private val showSpeed: Button = activity.findViewById(R.id.btnShowSpeed)
    private val settingsBtn: Button = activity.findViewById(R.id.btnScanSettings)
    private val filterInput: EditText = activity.findViewById(R.id.editScanFilter)
    val radar = WifiRadarController(activity, askLocation)
    private val speed = SpeedTestController(activity) { ScanSettingsDialog(activity).show() }
    private val map = MapCompareController(activity)
    private var subTab = SubTab.DEVICES
    private var filterQuery = ""
    private var open = false
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener {
            if (LanScanner.state.running) {
                LanScanner.stop()
            } else {
                startScan()
            }
        }
        LanScanner.onChange = redraw
        MapCompare.onChange = redraw
        radar.bind()
        speed.bind()
        showDevices.setOnClickListener { choose(SubTab.DEVICES) }
        showRadar.setOnClickListener { choose(SubTab.RADAR) }
        showSpeed.setOnClickListener { choose(SubTab.SPEED) }
        settingsBtn.setOnClickListener { ScanSettingsDialog(activity).show() }
        filterInput.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                filterQuery = s?.toString().orEmpty().trim().lowercase()
                render()
            }
        })
        render()
    }

    private fun startScan() {
        MapCompare.forget()
        HostDetailDialog.forgetDeepScans()
        LanScanner.start(activity)
    }

    private fun choose(next: SubTab) {
        subTab = next
        devices.visibility = if (next == SubTab.DEVICES) View.VISIBLE else View.GONE
        for ((btn, on) in listOf(
            showDevices to (next == SubTab.DEVICES),
            showRadar to (next == SubTab.RADAR),
            showSpeed to (next == SubTab.SPEED),
        )) {
            btn.setBackgroundResource(if (on) R.drawable.bg_z9_btn_primary else R.drawable.bg_z9_btn_secondary)
            btn.setTextColor(if (on) Color.WHITE else activity.getColor(R.color.z9_text_muted))
        }
        radar.show(open && next == SubTab.RADAR)
        speed.show(next == SubTab.SPEED)
    }

    /** The tab is on the screen, or no longer. The radar listens only while it is. */
    fun onVisible(visible: Boolean) {
        open = visible
        if (visible) {
            render() // a server may have been paired or removed
            if (subTab == SubTab.DEVICES && LanScanner.state.step == Step.IDLE && HostPrefsStore.isAutoScanEnabled(activity)) {
                startScan()
            }
        }
        radar.show(open && subTab == SubTab.RADAR)
    }

    fun unbind() {
        if (LanScanner.onChange === redraw) LanScanner.onChange = null
        if (MapCompare.onChange === redraw) MapCompare.onChange = null
        speed.unbind()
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

        filterInput.visibility = if (s.hosts.size >= 2 || filterQuery.isNotEmpty()) View.VISIBLE else View.GONE
        list.removeAllViews()
        val inflater = LayoutInflater.from(activity)
        for (host in s.hosts) {
            val mapInfo = MapCompare.state.devices[host.ip]
            val localLabel = HostPrefsStore.getLabel(activity, host.ip)
            if (filterQuery.isNotEmpty()) {
                val hay = listOf(
                    host.ip, host.name, host.vendor, host.model, localLabel,
                    mapInfo?.name.orEmpty(), mapInfo?.maker.orEmpty(), mapInfo?.model.orEmpty(),
                    Ports.text(host.ports)
                ).joinToString(" ").lowercase()
                if (!hay.contains(filterQuery)) continue
            }
            val card = inflater.inflate(R.layout.item_host, list, false)
            val role = when (host.role) {
                LanHost.Role.THIS_PHONE -> activity.getString(R.string.scan_this_phone)
                LanHost.Role.ROUTER -> activity.getString(R.string.scan_router)
                LanHost.Role.NONE -> ""
            }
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
