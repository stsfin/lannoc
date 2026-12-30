package fi.z9.companion.ui

import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.scan.DeepScans
import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.LanScanner.Step
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.Ports

/** Controls the Scan tab: devices, Wi-Fi radar, speed test, traceroute and Wake on LAN. Works without a paired server. */
class ScanTabController(private val activity: AppCompatActivity, pages: PageHost, openSettings: () -> Unit, askLocation: () -> Unit, private val scanLabel: () -> Unit) {
    enum class SubTab { DEVICES, RADAR, SPEED, TRACE, WAKE }

    private val button: Button = activity.findViewById(R.id.btnLanScan)
    private val start: View = activity.findViewById(R.id.scanStart)
    private val startNetwork: TextView = activity.findViewById(R.id.txtStartNetwork)
    private val ownNote: View = activity.findViewById(R.id.txtScanOwn)
    private val results: View = activity.findViewById(R.id.scanResults)
    private val countText: TextView = activity.findViewById(R.id.txtScanCount)
    private val networkText: TextView = activity.findViewById(R.id.txtScanNetwork)
    private val strip: AddressStripView = activity.findViewById(R.id.stripScan)
    private val progress: View = activity.findViewById(R.id.scanProgress)
    private val status: TextView = activity.findViewById(R.id.txtScanStatus)
    private val list: LinearLayout = activity.findViewById(R.id.scanList)
    private val devices: View = activity.findViewById(R.id.scanDevices)
    /** With words before the first scan, later only as a sign beside the other buttons. */
    private val labelButton: View = activity.findViewById(R.id.btnScanLabel)
    private val labelSign: View = activity.findViewById(R.id.btnScanLabelSmall)
    private val filterRow: View = activity.findViewById(R.id.scanFilterRow)
    private val filterInput: EditText = activity.findViewById(R.id.editScanFilter)
    private val tabs: Map<SubTab, View> = mapOf(
        SubTab.DEVICES to activity.findViewById<View>(R.id.btnShowDevices),
        SubTab.RADAR to activity.findViewById<View>(R.id.btnShowRadar),
        SubTab.SPEED to activity.findViewById<View>(R.id.btnShowSpeed),
        SubTab.TRACE to activity.findViewById<View>(R.id.btnShowTrace),
        SubTab.WAKE to activity.findViewById<View>(R.id.btnShowWake),
    )
    val radar = WifiRadarController(activity, askLocation)
    val labelPage = LabelPage(activity, pages)
    val devicePage = DevicePage(activity, pages) { render() }
    private val speed = SpeedTestController(activity, openSettings)
    private val trace = TraceTabController(activity)
    private val wake = WakeTabController(activity)
    private val map = MapCompareController(activity)
    private var filterQuery = ""
    private var open = false
    private val redraw: () -> Unit = {
        render()
        devicePage.refresh()
    }

    var subTab = SubTab.DEVICES
        private set

    fun bind(first: SubTab) {
        button.setOnClickListener { if (LanScanner.state.running) LanScanner.stop() else startScan() }
        labelButton.setOnClickListener { scanLabel() }
        labelSign.setOnClickListener { scanLabel() }
        LanScanner.onChange = redraw
        MapCompare.onChange = redraw
        radar.bind()
        speed.bind()
        trace.bind()
        wake.bind()
        devicePage.bind()
        for ((tab, view) in tabs) view.setOnClickListener { choose(tab) }
        filterInput.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                filterQuery = s?.toString().orEmpty().trim().lowercase()
                render()
            }
        })
        choose(first)
        render()
    }

    private fun startScan() {
        MapCompare.forget()
        DeepScans.forget()
        LanScanner.start(activity)
    }

    private fun choose(next: SubTab) {
        subTab = next
        for ((tab, view) in tabs) view.isSelected = tab == next
        devices.showIf(next == SubTab.DEVICES)
        radar.show(open && next == SubTab.RADAR)
        speed.show(next == SubTab.SPEED)
        trace.show(next == SubTab.TRACE)
        wake.show(next == SubTab.WAKE)
    }

    /** The tab is on the screen, or no longer. The radar listens only while it is. */
    fun onVisible(visible: Boolean) {
        open = visible
        if (visible) {
            render() // a server may have been paired or removed, or the Wi-Fi may be another one
            speed.show(subTab == SubTab.SPEED)
            wake.show(subTab == SubTab.WAKE)
            if (subTab == SubTab.DEVICES && LanScanner.state.step == Step.IDLE && HostPrefsStore.isAutoScanEnabled(activity)) startScan()
        }
        radar.show(open && subTab == SubTab.RADAR)
    }

    fun unbind() {
        if (LanScanner.onChange === redraw) LanScanner.onChange = null
        if (MapCompare.onChange === redraw) MapCompare.onChange = null
        speed.unbind()
        trace.unbind()
        devicePage.unbind()
    }

    private fun render() {
        val s = LanScanner.state
        val idle = s.step == Step.IDLE
        start.showIf(idle)
        ownNote.showIf(idle)
        results.showIf(!idle)
        val paired = InstanceStore.list(activity).any { !it.revoked }
        labelButton.showIf(idle && paired)
        labelSign.showIf(!idle && paired)
        button.setText(if (idle) R.string.scan_start else if (s.running) R.string.scan_stop else R.string.scan_again)
        button.setBackgroundResource(if (s.running) R.drawable.bg_z9_btn_secondary else R.drawable.bg_z9_btn_primary)
        button.setTextColor(activity.getColor(if (s.running) R.color.z9_text else R.color.z9_on_accent))
        map.render(s)
        if (idle) {
            startNetwork.text = LanScanner.network(activity) ?: activity.getString(R.string.scan_start_none)
            return
        }

        countText.text = activity.resources.getQuantityString(R.plurals.scan_count, s.hosts.size, s.hosts.size)
        networkText.text = s.network
        strip.show(s.hosts.map { it.ip.substringAfterLast('.').toInt() }.toSet())
        progress.visibility = if (s.running) View.VISIBLE else View.INVISIBLE
        val lines = listOf(
            when (s.step) {
                Step.SEARCHING -> activity.getString(R.string.scan_searching)
                Step.PORTS -> activity.getString(R.string.scan_ports)
                Step.STOPPED -> activity.getString(R.string.scan_stopped)
                Step.NO_NETWORK -> activity.getString(R.string.scan_no_network)
                Step.FAILED -> activity.getString(R.string.scan_failed, s.error)
                Step.IDLE, Step.DONE -> ""
            },
            if (s.narrowed) activity.getString(R.string.scan_narrowed) else "",
            if (s.pingRefused) activity.getString(R.string.scan_no_ping) else "",
            map.status(s),
        ).filter { it.isNotEmpty() }
        status.text = lines.joinToString("\n")
        status.showIf(lines.isNotEmpty())

        filterRow.showIf(s.hosts.size >= 2 || filterQuery.isNotEmpty())
        list.removeAllViews()
        for (host in s.hosts) if (matches(host)) addHost(host)
    }

    private fun matches(host: LanHost): Boolean {
        if (filterQuery.isEmpty()) return true
        val info = MapCompare.state.devices[host.ip]
        val kind = activity.getString(HostKindUi.labelRes(HostKind.classify(host, info, HostPrefsStore.getIcon(activity, host.ip))))
        return listOf(
            host.ip, host.name, host.vendor, host.model, HostNames.of(activity, host, info), kind,
            info?.name.orEmpty(), info?.maker.orEmpty(), info?.model.orEmpty(), info?.mac.orEmpty(), Ports.text(host.ports),
        ).joinToString(" ").lowercase().contains(filterQuery)
    }

    private fun addHost(host: LanHost) {
        val info = MapCompare.state.devices[host.ip]
        val kind = HostKind.classify(host, info, HostPrefsStore.getIcon(activity, host.ip))
        val role = HostNames.role(activity, host)
        val name = HostNames.of(activity, host, info)
        val line = list.addLine(R.layout.item_host)
        line.findViewById<ImageView>(R.id.hostIcon).apply {
            setImageResource(HostKindUi.iconRes(kind))
            contentDescription = activity.getString(HostKindUi.labelRes(kind))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        }
        line.findViewById<TextView>(R.id.hostTitle).text = name
        line.findViewById<TextView>(R.id.hostRole).apply {
            text = role
            showIf(role.isNotEmpty() && role != name)
        }
        line.findViewById<TextView>(R.id.hostAddress).text =
            listOf(host.ip, host.ports.sorted().joinToString(" ")).filter { it.isNotEmpty() }.joinToString(" · ")
        line.findViewById<TextView>(R.id.hostLatency).text =
            host.latencyMs?.takeIf { host.role != LanHost.Role.THIS_PHONE }?.let { "$it ms" }.orEmpty()
        map.describe(line.findViewById(R.id.hostMap), host)
        line.setOnClickListener { devicePage.open(host.ip) }
    }
}
