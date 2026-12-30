package fi.z9.companion.ui

import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.WakeEntry
import fi.z9.companion.scan.WakeOnLan
import fi.z9.companion.scan.WakeStore

/** *Scan → Wake*: wakes a computer by its MAC address, also one that no scan can find because it is off. */
class WakeTabController(private val activity: AppCompatActivity) {
    private val panel: View = activity.findViewById(R.id.scanWake)
    private val input: EditText = activity.findViewById(R.id.editWakeMac)
    private val note: TextView = activity.findViewById(R.id.txtWakeNote)
    private val button: Button = activity.findViewById(R.id.btnWake)
    private val used: View = activity.findViewById(R.id.wakeUsed)
    private val list: LinearLayout = activity.findViewById(R.id.wakeList)

    fun bind() {
        button.setOnClickListener { go() }
        input.setOnEditorActionListener { _, action, _ ->
            if (action == EditorInfo.IME_ACTION_GO) go()
            action == EditorInfo.IME_ACTION_GO
        }
    }

    fun show(visible: Boolean) {
        panel.showIf(visible)
        if (visible) render()
    }

    private fun go() {
        val mac = WakeOnLan.normalize(input.text.toString())
        note.setText(if (mac == null) R.string.wake_bad_mac else R.string.wake_format)
        note.setTextColor(activity.getColor(if (mac == null) R.color.z9_bad else R.color.z9_text_muted))
        if (mac != null) wake(activity, mac, knownName(mac), ::render)
    }

    /** From the last scan that was compared with a map. */
    private fun knownName(mac: String): String {
        val (ip, info) = MapCompare.state.devices.entries.firstOrNull { WakeOnLan.normalize(it.value.mac) == mac } ?: return ""
        val host = LanScanner.state.hosts.firstOrNull { it.ip == ip } ?: return HostPrefsStore.getLabel(activity, ip).ifEmpty { info.name }
        return HostNames.of(activity, host, info)
    }

    fun render() {
        val entries = WakeStore.list(activity)
        used.showIf(entries.isNotEmpty())
        list.removeAllViews()
        for (entry in entries) {
            val line = list.addLine(R.layout.item_wake)
            line.findViewById<TextView>(R.id.wakeName).text = entry.name.ifEmpty { activity.getString(R.string.wake_no_name) }
            line.findViewById<TextView>(R.id.wakeMac).text = entry.mac
            line.findViewById<Button>(R.id.btnWakeAgain).apply {
                contentDescription = "$text ${entry.name.ifEmpty { entry.mac }}"
                setOnClickListener { wake(activity, entry.mac, entry.name, ::render) }
            }
            line.setOnClickListener { edit(entry) }
        }
    }

    private fun edit(entry: WakeEntry) {
        val name = EditText(activity).apply {
            setText(entry.name)
            setHint(R.string.host_rename_hint)
            setSingleLine()
        }
        AlertDialog.Builder(activity)
            .setTitle(entry.mac)
            .setView(activity.padded(name))
            .setPositiveButton(R.string.save) { _, _ ->
                WakeStore.rename(activity, entry.mac, name.text.toString())
                render()
            }
            .setNeutralButton(R.string.remove) { _, _ ->
                WakeStore.remove(activity, entry.mac)
                render()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    companion object {
        /** Sends the packet, says how it went, and remembers the address. */
        fun wake(activity: AppCompatActivity, mac: String, name: String, onDone: () -> Unit) {
            WakeOnLan.send(activity, mac) { ok, detail ->
                if (ok) WakeStore.add(activity, detail, name)
                val text = if (ok) activity.getString(R.string.wake_sent, name.ifEmpty { detail }) else activity.getString(R.string.wake_failed, detail)
                Toast.makeText(activity, text, Toast.LENGTH_LONG).show()
                onDone()
            }
        }
    }
}
