package fi.z9.companion.ui

import android.graphics.Typeface
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R
import fi.z9.companion.scan.DeepPort
import fi.z9.companion.scan.DeepScanLogic
import fi.z9.companion.scan.DeepScans
import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.MapInfo
import fi.z9.companion.scan.WakeOnLan

/** The page of one device: what the scan and the map know about it, what can be done with it, and its Deep Scan. */
class DevicePage(private val activity: AppCompatActivity, private val pages: PageHost, private val onChanged: () -> Unit) {
    private var shown: Shown? = null

    fun bind() {
        DeepScans.onChange = redraw
    }

    fun unbind() {
        if (DeepScans.onChange === redraw) DeepScans.onChange = null
    }

    private val redraw: () -> Unit = { shown?.renderDeep() }

    /** After the scan or the comparison with the map found something new. */
    fun refresh() {
        shown?.renderDetails()
    }

    fun open(ip: String) {
        val host = LanScanner.state.hosts.firstOrNull { it.ip == ip } ?: return
        val view = pages.open(KEY + ip, R.layout.page_device) {
            shown = null
            DeepScans.stop()
        }
        shown = Shown(view, host).apply {
            bind()
            renderDetails()
            renderDeep()
        }
    }

    private inner class Shown(view: View, private var host: LanHost) {
        private val icon: ImageView = view.findViewById(R.id.detailIcon)
        private val title: TextView = view.findViewById(R.id.detailTitle)
        private val kindLine: TextView = view.findViewById(R.id.detailKind)
        private val rows: LinearLayout = view.findViewById(R.id.detailRows)
        private val web: View = view.findViewById(R.id.actionWeb)
        private val wake: View = view.findViewById(R.id.actionWake)
        private val rename: View = view.findViewById(R.id.actionRename)
        private val pickIcon: View = view.findViewById(R.id.actionKind)
        private val addMap: Button = view.findViewById(R.id.btnDetailAddMap)
        private val deepLabel: TextView = view.findViewById(R.id.txtDeepLabel)
        private val cells: PortCellsView = view.findViewById(R.id.deepCells)
        private val portList: LinearLayout = view.findViewById(R.id.deepList)
        private val deepButton: Button = view.findViewById(R.id.btnDetailDeepScan)
        private var portsShown: List<DeepPort>? = null

        private val mapInfo: MapInfo? get() = MapCompare.state.devices[host.ip]
        private val vendor get() = mapInfo?.maker.orEmpty().ifBlank { host.vendor }
        private val model get() = mapInfo?.model.orEmpty().ifBlank { host.model }

        fun bind() {
            action(web, R.drawable.ic_z9_globe, R.string.host_action_web) { webUrl()?.let { WebLink.open(activity, it) } }
            action(wake, R.drawable.ic_z9_power, R.string.wake_button) {
                WakeTabController.wake(activity, mapInfo?.mac.orEmpty(), title.text.toString(), onChanged)
            }
            action(rename, R.drawable.ic_z9_edit, R.string.host_action_rename) { askName() }
            action(pickIcon, R.drawable.ic_z9_shapes, R.string.host_action_icon) { askIcon() }
            addMap.setOnClickListener {
                MapCompare.addOne(LanScanner.state.hosts, host)
                addMap.visibility = View.GONE
            }
            deepButton.setOnClickListener {
                if (DeepScans.of(host.ip)?.running == true) DeepScans.stop() else DeepScans.start(activity, host, vendor, model)
            }
        }

        private fun action(view: View, iconRes: Int, textRes: Int, run: () -> Unit) {
            view.findViewById<ImageView>(R.id.actionIcon).setImageResource(iconRes)
            view.findViewById<TextView>(R.id.actionText).setText(textRes)
            view.setOnClickListener { run() }
        }

        private fun webUrl(): String? {
            val open = host.ports + DeepScans.of(host.ip)?.ports.orEmpty().map { it.port }
            return open.sorted().firstNotNullOfOrNull { DeepScanLogic.webUrl(host.ip, it) }
        }

        fun renderDetails() {
            host = LanScanner.state.hosts.firstOrNull { it.ip == host.ip } ?: host
            val map = MapCompare.state
            val info = mapInfo
            val itself = host.role == LanHost.Role.THIS_PHONE
            val kind = HostKind.classify(host, info, HostPrefsStore.getIcon(activity, host.ip))
            icon.setImageResource(HostKindUi.iconRes(kind))
            title.text = HostNames.of(activity, host, info)
            kindLine.text = listOfNotNull(
                HostNames.role(activity, host).ifEmpty { activity.getString(HostKindUi.labelRes(kind)) },
                host.latencyMs?.takeIf { !itself }?.let { activity.getString(R.string.host_answers, it) },
            ).joinToString(" · ")
            web.showIf(webUrl() != null)
            wake.showIf(!itself && WakeOnLan.normalize(info?.mac.orEmpty()) != null)
            addMap.showIf(map.step == MapCompare.Step.SHOWN && info?.known == false && !itself)

            rows.removeAllViews()
            row(R.string.host_field_ip, host.ip, mono = true)
            row(R.string.host_field_mac, info?.mac.orEmpty(), mono = true)
            row(R.string.host_field_hostname, host.name)
            row(R.string.host_field_vendor, vendor)
            row(R.string.host_field_model, model)
            row(R.string.host_field_room, info?.room.orEmpty())
            row(R.string.host_field_notes, info?.notes.orEmpty())
            row(
                R.string.host_field_map,
                when {
                    map.step != MapCompare.Step.SHOWN || info == null -> activity.getString(R.string.host_map_not_compared)
                    info.known -> activity.getString(R.string.host_map_synced, map.server?.name.orEmpty())
                    else -> activity.getString(R.string.map_new)
                },
            )
            row(R.string.host_field_os, likelySystem())
        }

        private fun likelySystem(): String {
            val deep = DeepScans.of(host.ip) ?: return activity.getString(R.string.host_os_unknown)
            if (deep.osHint.isEmpty()) return activity.getString(if (deep.finished) R.string.host_os_not_found else R.string.host_os_unknown)
            return if (deep.ttl == null || "TTL" in deep.osHint) deep.osHint else "${deep.osHint} (TTL ${deep.ttl})"
        }

        /** A tap copies the value. */
        private fun row(labelRes: Int, value: String, mono: Boolean = false) {
            if (value.isBlank()) return
            val line = LinearLayout(activity).apply {
                gravity = Gravity.CENTER_VERTICAL
                minimumHeight = activity.dp(42)
                setPadding(0, activity.dp(6), 0, activity.dp(6))
                setOnClickListener { activity.copyText(activity.getString(labelRes), value) }
            }
            line.addView(TextView(activity).apply {
                setText(labelRes)
                setTextColor(activity.getColor(R.color.z9_text_muted))
                textSize = 14f
            })
            line.addView(TextView(activity).apply {
                text = value
                gravity = Gravity.END
                setTextColor(activity.getColor(R.color.z9_text))
                textSize = 14f
                if (mono) typeface = Typeface.MONOSPACE
                setPadding(activity.dp(16), 0, 0, 0)
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            rows.addView(line)
        }

        fun renderDeep() {
            val res = DeepScans.of(host.ip)
            val plan = res?.planned ?: DeepScanLogic.plan(host.ports + HostPrefsStore.getCustomPorts(activity))
            val ports = res?.ports ?: host.ports.sorted().map { DeepPort(it, DeepScanLogic.serviceName(it)) }
            cells.show(plan, res?.checked.orEmpty(), ports.map { it.port }.toSet())
            deepLabel.text = when {
                res == null -> activity.getString(R.string.host_deep_ready, plan.size)
                res.error.isNotEmpty() -> res.error
                res.running -> activity.getString(R.string.host_deep_progress, res.checked.size, plan.size)
                res.finished -> activity.getString(R.string.host_deep_finished, plan.size, res.durationMs / 1000.0)
                else -> activity.getString(R.string.host_deep_stopped, res.checked.size, plan.size)
            }
            cells.contentDescription = deepLabel.text
            val running = res?.running == true
            deepButton.setText(if (running) R.string.host_deep_stop else if (res == null) R.string.host_deep_start else R.string.host_deep_again)
            deepButton.setBackgroundResource(if (running) R.drawable.bg_z9_btn_secondary else R.drawable.bg_z9_btn_primary)
            deepButton.setTextColor(activity.getColor(if (running) R.color.z9_text else R.color.z9_on_accent))

            if (ports != portsShown) { // only when something new was found: the page stays still otherwise
                portsShown = ports
                portList.removeAllViews()
                ports.forEach(::addPort)
            }
            if (!running) renderDetails() // the likely system, and maybe a web page
            if (res?.finished == true && ports.isEmpty()) {
                portList.removeAllViews()
                portList.addView(TextView(activity).apply {
                    setText(R.string.host_deep_none)
                    setTextColor(activity.getColor(R.color.z9_text_muted))
                    setPadding(0, activity.dp(10), 0, activity.dp(10))
                })
            }
        }

        private fun addPort(port: DeepPort) {
            val line = portList.addLine(R.layout.item_port)
            line.findViewById<TextView>(R.id.portNumber).text = port.port.toString()
            line.findViewById<TextView>(R.id.portName).text = port.service
            line.findViewById<TextView>(R.id.portInfo).apply {
                text = port.banner
                showIf(port.banner.isNotEmpty())
            }
            val url = DeepScanLogic.webUrl(host.ip, port.port)
            line.findViewById<View>(R.id.portOpen).showIf(url != null)
            val copy = { activity.copyText(port.service, port.banner.ifEmpty { "${host.ip}:${port.port}" }) }
            line.setOnClickListener { if (url != null) WebLink.open(activity, url) else copy() }
            line.setOnLongClickListener {
                copy()
                true
            }
        }

        private fun changed() {
            renderDetails()
            onChanged()
        }

        private fun askName() {
            val input = EditText(activity).apply {
                setText(HostPrefsStore.getLabel(activity, host.ip))
                setHint(R.string.host_rename_hint)
                setSingleLine()
            }
            AlertDialog.Builder(activity)
                .setTitle(R.string.host_rename_title)
                .setView(activity.padded(input))
                .setPositiveButton(R.string.save) { _, _ ->
                    HostPrefsStore.setLabel(activity, host.ip, input.text.toString())
                    changed()
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }

        private fun askIcon() {
            val current = HostPrefsStore.getIcon(activity, host.ip)
            var dialog: AlertDialog? = null
            fun pick(kind: HostKind?) {
                HostPrefsStore.setIcon(activity, host.ip, kind)
                changed()
            }
            val grid = GridLayout(activity).apply {
                columnCount = 3
                setPadding(activity.dp(12), activity.dp(12), activity.dp(12), activity.dp(4))
            }
            for (kind in HostKind.entries) {
                val cell = LinearLayout(activity).apply {
                    orientation = LinearLayout.VERTICAL
                    gravity = Gravity.CENTER_HORIZONTAL
                    setPadding(activity.dp(4), activity.dp(10), activity.dp(4), activity.dp(10))
                    if (kind == current) setBackgroundResource(R.drawable.bg_z9_chip)
                    setOnClickListener {
                        dialog?.dismiss()
                        pick(kind)
                    }
                }
                cell.addView(ImageView(activity).apply {
                    setImageResource(HostKindUi.iconRes(kind))
                    setColorFilter(activity.getColor(R.color.z9_accent))
                }, LinearLayout.LayoutParams(activity.dp(28), activity.dp(28)))
                cell.addView(TextView(activity).apply {
                    setText(HostKindUi.labelRes(kind))
                    setTextColor(activity.getColor(R.color.z9_text))
                    textSize = 12f
                    gravity = Gravity.CENTER
                    setPadding(0, activity.dp(5), 0, 0)
                })
                grid.addView(cell, GridLayout.LayoutParams().apply {
                    width = 0
                    columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
                })
            }
            dialog = AlertDialog.Builder(activity)
                .setTitle(R.string.host_choose_icon)
                .setView(ScrollView(activity).apply { addView(grid) })
                .setNeutralButton(R.string.host_icon_auto) { _, _ -> pick(null) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    companion object {
        /** The key of the page is this and the address of the device. */
        const val KEY = "device:"
    }
}

/** With the distance to the edge that a text field in a dialog needs. */
fun AppCompatActivity.padded(view: View): FrameLayout = FrameLayout(this).apply {
    setPadding(dp(20), dp(8), dp(20), 0)
    addView(view)
}
