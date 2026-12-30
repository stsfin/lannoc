package fi.z9.companion.ui

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import fi.z9.companion.R
import fi.z9.companion.scan.DeepPort
import fi.z9.companion.scan.DeepScanLogic
import fi.z9.companion.scan.DeepScanResult
import fi.z9.companion.scan.DeepScanner
import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.MapInfo
import fi.z9.companion.scan.WakeOnLan
import java.util.concurrent.atomic.AtomicBoolean

/** Maps a classified [HostKind] to its bundled vector drawable and display label. */
object HostKindUi {
    fun iconRes(kind: HostKind): Int = when (kind) {
        HostKind.PHONE -> R.drawable.ic_host_phone
        HostKind.ROUTER -> R.drawable.ic_host_router
        HostKind.SWITCH -> R.drawable.ic_host_switch
        HostKind.PRINTER -> R.drawable.ic_host_printer
        HostKind.CAMERA -> R.drawable.ic_host_camera
        HostKind.MEDIA -> R.drawable.ic_host_media
        HostKind.SMART_HOME -> R.drawable.ic_host_smarthome
        HostKind.SERVER -> R.drawable.ic_host_server
        HostKind.COMPUTER -> R.drawable.ic_host_computer
        HostKind.DEVICE -> R.drawable.ic_host_device
    }

    fun labelRes(kind: HostKind): Int = when (kind) {
        HostKind.PHONE -> R.string.host_kind_phone
        HostKind.ROUTER -> R.string.host_kind_router
        HostKind.SWITCH -> R.string.host_kind_switch
        HostKind.PRINTER -> R.string.host_kind_printer
        HostKind.CAMERA -> R.string.host_kind_camera
        HostKind.MEDIA -> R.string.host_kind_media
        HostKind.SMART_HOME -> R.string.host_kind_smart_home
        HostKind.SERVER -> R.string.host_kind_server
        HostKind.COMPUTER -> R.string.host_kind_computer
        HostKind.DEVICE -> R.string.host_kind_device
    }
}

/** Tappable Device Card dialog: shows local scan details + Z9 map sync + offline icon/name picker + per-device Deep Scan. */
object HostDetailDialog {
    private val lastDeep = HashMap<String, DeepScanResult>()

    /** For a new scan: in another network, the same address is another device. */
    fun forgetDeepScans() = lastDeep.clear()

    fun show(activity: AppCompatActivity, host: LanHost, onChanged: () -> Unit) {
        val view = LayoutInflater.from(activity).inflate(R.layout.dialog_host_detail, null)
        val iconWrap: View = view.findViewById(R.id.detailIconWrap)
        val iconView: ImageView = view.findViewById(R.id.detailIcon)
        val titleView: TextView = view.findViewById(R.id.detailTitle)
        val kindView: TextView = view.findViewById(R.id.detailKind)
        val idBox: LinearLayout = view.findViewById(R.id.detailIdentityBox)
        val netBox: LinearLayout = view.findViewById(R.id.detailNetworkBox)
        val addMapBtn: Button = view.findViewById(R.id.btnDetailAddMap)
        val wolBtn: Button = view.findViewById(R.id.btnDetailWol)
        val deepBtn: Button = view.findViewById(R.id.btnDetailDeepScan)
        val deepCount: TextView = view.findViewById(R.id.detailDeepCount)
        val deepStatus: TextView = view.findViewById(R.id.detailDeepStatus)
        val deepBox: LinearLayout = view.findViewById(R.id.detailDeepBox)

        var activeScan: AtomicBoolean? = null

        fun refreshHeaderAndDetails() {
            val mapState = MapCompare.state
            val mapInfo: MapInfo? = mapState.devices[host.ip]
            val localLabel = HostPrefsStore.getLabel(activity, host.ip)
            val iconOverride = HostPrefsStore.getIcon(activity, host.ip)
            val kind = HostKind.classify(host, mapInfo, iconOverride)
            val roleText = when (host.role) {
                LanHost.Role.THIS_PHONE -> activity.getString(R.string.scan_this_phone)
                LanHost.Role.ROUTER -> activity.getString(R.string.scan_router)
                LanHost.Role.NONE -> ""
            }
            val displayName = localLabel.ifEmpty {
                mapInfo?.name.orEmpty().ifEmpty { host.name }.ifEmpty { roleText.ifEmpty { host.ip } }
            }
            iconView.setImageResource(HostKindUi.iconRes(kind))
            titleView.text = "$displayName ✎"
            kindView.text = activity.getString(HostKindUi.labelRes(kind))

            idBox.removeAllViews()
            val webPort = host.ports.firstOrNull { DeepScanLogic.webUrl(host.ip, it) != null }
            val webUrl = webPort?.let { DeepScanLogic.webUrl(host.ip, it) }
            addRow(activity, idBox, activity.getString(R.string.host_field_ip), host.ip, mono = true, copyValue = host.ip, openUrl = webUrl)
            val vendor = mapInfo?.maker.orEmpty().ifBlank { host.vendor }
            val model = mapInfo?.model.orEmpty().ifBlank { host.model }
            if (host.name.isNotBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_hostname), host.name, copyValue = host.name)
            if (vendor.isNotBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_vendor), vendor)
            if (!mapInfo?.mac.isNullOrBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_mac), mapInfo!!.mac, mono = true, copyValue = mapInfo.mac)
            if (model.isNotBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_model), model)
            if (!mapInfo?.room.isNullOrBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_room), mapInfo!!.room)
            if (!mapInfo?.notes.isNullOrBlank()) addRow(activity, idBox, activity.getString(R.string.host_field_notes), mapInfo!!.notes)

            netBox.removeAllViews()
            host.latencyMs?.let { addRow(activity, netBox, activity.getString(R.string.host_field_latency), "${it} ms", mono = true) }
            if (roleText.isNotEmpty()) addRow(activity, netBox, activity.getString(R.string.host_field_role), roleText)
            val mapLabel = when {
                mapState.step == MapCompare.Step.SHOWN && mapInfo?.known == true ->
                    activity.getString(R.string.host_map_synced, mapState.server?.name.orEmpty())
                mapState.step == MapCompare.Step.SHOWN && mapInfo?.known == false ->
                    activity.getString(R.string.map_new)
                else -> activity.getString(R.string.host_map_not_compared)
            }
            addRow(activity, netBox, activity.getString(R.string.host_field_map), mapLabel)

            val canAdd = mapState.step == MapCompare.Step.SHOWN && mapInfo?.known == false && host.role != LanHost.Role.THIS_PHONE
            addMapBtn.visibility = if (canAdd) View.VISIBLE else View.GONE
            val knownMac = mapInfo?.mac.orEmpty()
            wolBtn.visibility = if (WakeOnLan.magicPacket(knownMac) != null && host.role != LanHost.Role.THIS_PHONE) View.VISIBLE else View.GONE
            wolBtn.setOnClickListener {
                WakeOnLan.send(activity, knownMac) { ok, detail ->
                    val msg = if (ok) activity.getString(R.string.host_wol_sent, detail)
                    else activity.getString(R.string.host_wol_failed, detail)
                    Toast.makeText(activity, msg, Toast.LENGTH_SHORT).show()
                }
            }
        }

        fun renderDeep(res: DeepScanResult?) {
            deepBox.removeAllViews()
            if (res == null) {
                deepBtn.setText(R.string.host_deep_start)
                deepCount.visibility = View.GONE
                deepStatus.visibility = View.GONE
                // Show initial quick-scan ports if any exist before deep scan is run
                if (host.ports.isNotEmpty()) {
                    for (p in host.ports.sorted()) {
                        addDeepPortRow(activity, deepBox, host.ip, DeepPort(p, DeepScanLogic.serviceName(p)))
                    }
                }
                return
            }
            deepBtn.setText(if (res.running) R.string.host_deep_stop else R.string.host_deep_start)
            deepCount.text = res.ports.size.toString()
            deepCount.visibility = View.VISIBLE
            deepStatus.visibility = if (res.running || res.error.isNotEmpty()) View.VISIBLE else View.GONE
            deepStatus.text = when {
                res.running -> activity.getString(R.string.host_deep_scanning, res.scanned, res.total)
                res.error.isNotEmpty() -> res.error
                else -> ""
            }
            if (res.osHint.isNotEmpty() || res.ttl != null || res.durationMs > 0L) {
                val summary = LinearLayout(activity).apply {
                    orientation = LinearLayout.VERTICAL
                    setBackgroundResource(R.drawable.bg_z9_card)
                    setPadding(dp(activity, 12), dp(activity, 10), dp(activity, 12), dp(activity, 10))
                }
                if (res.osHint.isNotEmpty()) addRow(activity, summary, activity.getString(R.string.host_field_os), res.osHint)
                if (res.ttl != null) addRow(activity, summary, activity.getString(R.string.host_field_ttl), DeepScanLogic.ttlOsHint(res.ttl), mono = true)
                if (!res.running && res.durationMs > 0L) {
                    val secs = String.format("%.1fs", res.durationMs / 1000.0)
                    addRow(activity, summary, activity.getString(R.string.host_field_duration), secs, mono = true)
                }
                deepBox.addView(summary, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
                    bottomMargin = dp(activity, 8)
                })
            }
            if (!res.running && res.ports.isEmpty() && res.error.isEmpty()) {
                deepBox.addView(TextView(activity).apply {
                    text = activity.getString(R.string.host_deep_none)
                    setTextColor(activity.getColor(R.color.z9_text_muted))
                    textSize = 12.5f
                })
            } else {
                for (p in res.ports) addDeepPortRow(activity, deepBox, host.ip, p)
            }
        }

        refreshHeaderAndDetails()
        renderDeep(lastDeep[host.ip])

        iconWrap.setOnClickListener {
            showIconPicker(activity, host) {
                refreshHeaderAndDetails()
                onChanged()
            }
        }
        titleView.setOnClickListener {
            val input = EditText(activity).apply {
                setText(HostPrefsStore.getLabel(activity, host.ip))
                hint = activity.getString(R.string.host_rename_hint)
            }
            AlertDialog.Builder(activity)
                .setTitle(R.string.host_edit_name)
                .setView(input)
                .setPositiveButton(android.R.string.ok) { _, _ ->
                    HostPrefsStore.setLabel(activity, host.ip, input.text.toString())
                    refreshHeaderAndDetails()
                    onChanged()
                }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
        addMapBtn.setOnClickListener {
            MapCompare.addOne(LanScanner.state.hosts, host)
            addMapBtn.visibility = View.GONE
            Toast.makeText(activity, activity.getString(R.string.map_asking, MapCompare.state.server?.name.orEmpty()), Toast.LENGTH_SHORT).show()
        }
        deepBtn.setOnClickListener {
            val running = activeScan
            if (running != null && !running.get()) {
                running.set(true)
                activeScan = null
                val cur = lastDeep[host.ip]?.copy(running = false)
                if (cur != null) lastDeep[host.ip] = cur
                renderDeep(cur)
                return@setOnClickListener
            }
            val mapInfo = MapCompare.state.devices[host.ip]
            val vendor = mapInfo?.maker.orEmpty().ifBlank { host.vendor }
            val model = mapInfo?.model.orEmpty().ifBlank { host.model }
            val extra = host.ports + HostPrefsStore.getCustomPorts(activity)
            activeScan = DeepScanner.start(activity, host.ip, extra, vendor, model) { res ->
                lastDeep[host.ip] = res
                if (!res.running) activeScan = null
                renderDeep(res)
            }
        }

        val dialog = AlertDialog.Builder(activity)
            .setView(view)
            .setNegativeButton(android.R.string.ok, null)
            .create()
        dialog.setOnDismissListener {
            if (activeScan == null) return@setOnDismissListener
            activeScan?.set(true)
            lastDeep[host.ip]?.let { lastDeep[host.ip] = it.copy(running = false) }
        }
        dialog.show()
    }

    private fun showIconPicker(activity: AppCompatActivity, host: LanHost, onPicked: () -> Unit) {
        val current = HostPrefsStore.getIcon(activity, host.ip)
        val grid = GridLayout(activity).apply {
            columnCount = 3
            setPadding(dp(activity, 14), dp(activity, 12), dp(activity, 14), dp(activity, 8))
            setBackgroundColor(ContextCompat.getColor(activity, R.color.z9_bg))
        }
        var pickerDialog: AlertDialog? = null
        for (kind in HostKind.values()) {
            val cell = LinearLayout(activity).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_HORIZONTAL
                setPadding(dp(activity, 8), dp(activity, 10), dp(activity, 8), dp(activity, 10))
                if (kind == current) setBackgroundResource(R.drawable.bg_z9_card)
                setOnClickListener {
                    HostPrefsStore.setIcon(activity, host.ip, kind)
                    pickerDialog?.dismiss()
                    onPicked()
                }
            }
            val badge = ImageView(activity).apply {
                setImageResource(HostKindUi.iconRes(kind))
                setBackgroundResource(R.drawable.bg_z9_host_badge)
                setPadding(dp(activity, 11), dp(activity, 11), dp(activity, 11), dp(activity, 11))
            }
            val lbl = TextView(activity).apply {
                text = activity.getString(HostKindUi.labelRes(kind))
                setTextColor(ContextCompat.getColor(activity, R.color.z9_text))
                textSize = 11f
                gravity = Gravity.CENTER
                setPadding(0, dp(activity, 5), 0, 0)
            }
            cell.addView(badge, LinearLayout.LayoutParams(dp(activity, 46), dp(activity, 46)))
            cell.addView(lbl)
            grid.addView(cell, GridLayout.LayoutParams().apply {
                width = 0
                columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f)
            })
        }
        pickerDialog = AlertDialog.Builder(activity)
            .setTitle(R.string.host_choose_icon)
            .setView(grid)
            .setNeutralButton(R.string.host_icon_auto) { _, _ ->
                HostPrefsStore.setIcon(activity, host.ip, null)
                onPicked()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun openWeb(ctx: Context, url: String) {
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(ctx, R.string.host_no_browser, Toast.LENGTH_LONG).show()
        }
    }

    private fun copyText(ctx: Context, label: String, text: String) {
        val cm = ctx.getSystemService(ClipboardManager::class.java)
        cm?.setPrimaryClip(ClipData.newPlainText(label, text))
        Toast.makeText(ctx, ctx.getString(R.string.host_copied, text), Toast.LENGTH_SHORT).show()
    }

    private fun addRow(
        ctx: Context,
        parent: LinearLayout,
        label: String,
        value: String,
        mono: Boolean = false,
        copyValue: String? = null,
        openUrl: String? = null,
    ) {
        val toCopy = copyValue ?: value
        val row = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, dp(ctx, 5), 0, dp(ctx, 5))
            setOnLongClickListener {
                copyText(ctx, label, toCopy)
                true
            }
        }
        row.addView(TextView(ctx).apply {
            text = label
            setTextColor(ContextCompat.getColor(ctx, R.color.z9_text_muted))
            textSize = 12.5f
        }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.9f))

        val valView = TextView(ctx).apply {
            text = value
            setTextColor(ContextCompat.getColor(ctx, if (openUrl != null) R.color.z9_accent else R.color.z9_text))
            textSize = 12.5f
            gravity = Gravity.END
            if (mono) typeface = Typeface.MONOSPACE
            if (copyValue != null) {
                setOnClickListener { copyText(ctx, label, copyValue) }
            }
            setOnLongClickListener {
                copyText(ctx, label, toCopy)
                true
            }
        }
        row.addView(valView, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.3f))

        if (openUrl != null) {
            row.addView(TextView(ctx).apply {
                text = "↗"
                setTextColor(ctx.getColor(R.color.z9_accent))
                textSize = 14f
                setPadding(dp(ctx, 8), dp(ctx, 2), dp(ctx, 2), dp(ctx, 2))
                contentDescription = ctx.getString(R.string.host_open_web)
                setOnClickListener {
                    openWeb(ctx, openUrl)
                }
            })
        }
        parent.addView(row)
    }

    private fun addDeepPortRow(ctx: Context, parent: LinearLayout, ip: String, dpPort: DeepPort) {
        val card = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundResource(R.drawable.bg_z9_card)
            setPadding(dp(ctx, 10), dp(ctx, 8), dp(ctx, 10), dp(ctx, 8))
        }
        card.addView(TextView(ctx).apply {
            text = dpPort.port.toString()
            setTextColor(ctx.getColor(R.color.z9_accent))
            textSize = 12f
            setTypeface(Typeface.MONOSPACE, Typeface.BOLD)
            setBackgroundResource(R.drawable.bg_z9_pill)
            gravity = Gravity.CENTER
            minWidth = dp(ctx, 48)
            setPadding(dp(ctx, 8), dp(ctx, 3), dp(ctx, 8), dp(ctx, 3))
        })
        val info = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(ctx, 10), 0, dp(ctx, 8), 0)
        }
        info.addView(TextView(ctx).apply {
            text = dpPort.service
            setTextColor(ContextCompat.getColor(ctx, R.color.z9_text))
            textSize = 13f
            setTypeface(null, Typeface.BOLD)
        })
        if (dpPort.banner.isNotEmpty()) {
            info.addView(TextView(ctx).apply {
                text = dpPort.banner
                setTextColor(ContextCompat.getColor(ctx, R.color.z9_text_muted))
                textSize = 11.5f
                typeface = Typeface.MONOSPACE
            })
        }
        card.addView(info, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        card.addView(TextView(ctx).apply {
            text = "TCP"
            setTextColor(ctx.getColor(R.color.z9_text_muted))
            textSize = 10.5f
            setBackgroundResource(R.drawable.bg_z9_pill)
            setPadding(dp(ctx, 7), dp(ctx, 2), dp(ctx, 7), dp(ctx, 2))
        })
        val url = DeepScanLogic.webUrl(ip, dpPort.port)
        val copyTarget = dpPort.banner.ifEmpty { "$ip:${dpPort.port}" }
        card.setOnLongClickListener {
            copyText(ctx, dpPort.service, copyTarget)
            true
        }
        if (url != null) {
            card.setOnClickListener {
                openWeb(ctx, url)
            }
            card.addView(TextView(ctx).apply {
                text = "↗"
                setTextColor(ctx.getColor(R.color.z9_accent))
                textSize = 15f
                setPadding(dp(ctx, 8), 0, dp(ctx, 2), 0)
            })
        }
        parent.addView(card, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(ctx, 6)
        })
    }

    private fun dp(ctx: Context, value: Int): Int = (value * ctx.resources.displayMetrics.density).toInt()
}
