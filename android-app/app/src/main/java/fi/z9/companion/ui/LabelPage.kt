package fi.z9.companion.ui

import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.explain
import fi.z9.companion.scan.DeviceLabel
import fi.z9.companion.scan.HostKind
import fi.z9.companion.scan.LabelledDevice
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.MapInfo
import fi.z9.companion.scan.WakeOnLan

/** The page of the device whose printed QR label was scanned. All of it comes from a paired server. */
class LabelPage(private val activity: AppCompatActivity, private val pages: PageHost) {
    fun scanned(raw: String) {
        val label = DeviceLabel.parse(raw)
        val servers = label?.candidates(InstanceStore.list(activity).filter { !it.revoked }).orEmpty()
        when {
            label == null || servers.isEmpty() -> Toast.makeText(activity, R.string.label_none, Toast.LENGTH_LONG).show()
            servers.size == 1 -> open(servers.first(), raw, label)
            else -> AlertDialog.Builder(activity)
                .setTitle(R.string.label_which)
                .setItems(servers.map { it.name }.toTypedArray()) { _, i -> open(servers[i], raw, label) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    /** After the window was rebuilt. [key] is without [KEY]: the server, a space and what the label says. */
    fun reopen(key: String) {
        val raw = key.substringAfter(' ')
        val server = InstanceStore.list(activity).firstOrNull { it.id == key.substringBefore(' ') && !it.revoked } ?: return
        open(server, raw, DeviceLabel.parse(raw) ?: return)
    }

    private fun open(server: Z9Instance, raw: String, label: DeviceLabel) {
        var closed = false
        val view = pages.open("$KEY${server.id} $raw", R.layout.page_label) { closed = true }
        view.findViewById<ImageView>(R.id.detailIcon).setImageResource(HostKindUi.iconRes(HostKind.DEVICE))
        view.findViewById<TextView>(R.id.detailTitle).text = label.id
        val status: TextView = view.findViewById(R.id.txtLabelStatus)
        status.setText(R.string.map_asking)
        Thread({
            val found = runCatching { LabelledDevice.ask(server, label.id) }
            activity.runOnUiThread {
                if (closed) return@runOnUiThread
                found.onSuccess { show(view, server, label, it) }.onFailure { status.text = it.explain(activity) }
            }
        }, "z9-label").start()
    }

    private fun show(view: View, server: Z9Instance, label: DeviceLabel, d: LabelledDevice) {
        val kind = HostKind.classify(LanHost(d.ips.firstOrNull().orEmpty(), name = d.name), MapInfo(true, d.name, d.maker, "", d.category, d.model))
        view.findViewById<ImageView>(R.id.detailIcon).setImageResource(HostKindUi.iconRes(kind))
        view.findViewById<TextView>(R.id.detailTitle).text = d.name
        view.findViewById<TextView>(R.id.detailKind).text =
            listOfNotNull(activity.getString(HostKindUi.labelRes(kind)), d.online?.let(::onlineText)).joinToString(" · ")
        view.findViewById<TextView>(R.id.txtLabelStatus).text =
            if (label.isOf(server)) activity.getString(R.string.host_map_synced, server.name)
            else activity.getString(R.string.label_other, label.server, server.name)

        val mac = d.macs.firstOrNull { WakeOnLan.normalize(it) != null }
        view.findViewById<View>(R.id.btnLabelWake).apply {
            showIf(mac != null)
            setOnClickListener { WakeTabController.wake(activity, mac.orEmpty(), d.name) {} }
        }

        val rows: LinearLayout = view.findViewById(R.id.detailRows)
        rows.addDetail(R.string.host_field_ip, d.ips.joinToString("\n"), mono = true)
        rows.addDetail(R.string.host_field_mac, d.macs.joinToString("\n"), mono = true)
        rows.addDetail(R.string.host_field_vendor, d.maker)
        rows.addDetail(R.string.host_field_model, d.model)
        rows.addDetail(R.string.label_customer, listOf(d.customer, d.site).filter { it.isNotEmpty() }.joinToString(" · "))
        rows.addDetail(R.string.host_field_room, d.place.joinToString(" · "))
        rows.addDetail(R.string.label_serial, d.serial, mono = true)
        rows.addDetail(R.string.label_warranty, d.warrantyEnd)
        d.endpoint?.let { rows.addDetail(R.string.label_endpoint, listOf(it.name, it.os, onlineText(it.online)).filter(String::isNotEmpty).joinToString(" · ")) }
        rows.addDetail(R.string.host_field_notes, d.notes)

        view.findViewById<View>(R.id.txtLabelCables).showIf(d.cables.isNotEmpty())
        val cables = Rows(view.findViewById(R.id.labelCables))
        for (c in d.cables) {
            val ports = listOf(c.port, c.otherPort).filter { it.isNotEmpty() }.joinToString(" – ")
            cables.line(c.name, listOf(ports, c.label).filter { it.isNotEmpty() }.joinToString(" · "))
        }
    }

    private fun onlineText(online: Boolean): String = activity.getString(if (online) R.string.label_online else R.string.label_offline)

    companion object {
        /** The key of the page starts with this. */
        const val KEY = "label:"
    }
}
