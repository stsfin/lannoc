package fi.z9.companion.ui

import android.view.View
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.explain
import fi.z9.companion.scan.LanHost
import fi.z9.companion.scan.LanScanner
import fi.z9.companion.scan.MapCompare
import fi.z9.companion.scan.MapCompare.Step

/** The button under the device scan that compares it with the map of a paired server, and then puts the new devices on it. */
class MapCompareController(private val activity: AppCompatActivity) {
    private val button: Button = activity.findViewById(R.id.btnMapCompare)

    /** After a finished scan with a paired server. */
    fun render(scan: LanScanner.State) {
        val servers = InstanceStore.list(activity).filter { !it.revoked }
        val s = MapCompare.state
        val new = MapCompare.newOnes(scan.hosts).size
        val finished = scan.step == LanScanner.Step.DONE || scan.step == LanScanner.Step.STOPPED
        val nothingLeft = s.step == Step.SHOWN && (new == 0 || !s.mayAdd)
        button.visibility = if (finished && scan.hosts.size > 1 && servers.isNotEmpty() && !nothingLeft) View.VISIBLE else View.GONE
        button.isEnabled = s.step != Step.ASKING
        button.text = when (s.step) {
            Step.ASKING -> activity.getString(R.string.map_asking)
            Step.SHOWN -> activity.getString(R.string.map_add, new)
            else -> activity.getString(R.string.map_compare)
        }
        button.setOnClickListener { if (s.step == Step.SHOWN) confirmAdd(scan.hosts, new) else choose(servers, scan.hosts) }
    }

    /** The line about the map in the status of the scan, or "". */
    fun status(scan: LanScanner.State): String {
        val s = MapCompare.state
        val server = s.server?.name.orEmpty()
        return when (s.step) {
            Step.SHOWN -> {
                val known = s.devices.values.count { it.known }
                val line = if (s.limited) activity.getString(R.string.host_map_synced, server) + ": " + known
                    else activity.getString(R.string.map_result, server, known, MapCompare.newOnes(scan.hosts).size)
                if (s.added > 0) activity.getString(R.string.map_added, s.added) + "\n" + line else line
            }
            Step.FAILED -> activity.getString(R.string.map_failed, server, s.problem?.explain(activity).orEmpty())
            Step.OTHER_NETWORK -> activity.getString(R.string.map_other_network, server)
            else -> ""
        }
    }

    fun describe(view: TextView, host: LanHost) {
        val info = MapCompare.state.devices[host.ip]
        view.visibility = if (info == null) View.GONE else View.VISIBLE
        if (info == null) return
        val word = activity.getString(if (info.known) R.string.map_known else unknownText())
        view.text = listOf(word, info.maker, info.mac).filter { it.isNotEmpty() }.joinToString(" · ")
        view.setTextColor(activity.getColor(if (info.known) R.color.z9_ok else R.color.z9_warn))
    }

    companion object {
        /** What to say about a device that the server does not know, or that is not for this account. */
        fun unknownText(): Int = if (MapCompare.state.limited) R.string.map_not_yours else R.string.map_new
    }

    private fun choose(servers: List<Z9Instance>, hosts: List<LanHost>) {
        if (servers.size == 1) return ask(servers.first(), hosts)
        AlertDialog.Builder(activity)
            .setTitle(R.string.map_which)
            .setItems(servers.map { it.name }.toTypedArray()) { _, i -> ask(servers[i], hosts) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun ask(server: Z9Instance, hosts: List<LanHost>) {
        val before = MapCompare.state
        if (before.step != Step.OTHER_NETWORK || before.server?.id != server.id) return MapCompare.ask(server, hosts, sure = false)
        AlertDialog.Builder(activity)
            .setTitle(R.string.map_sure_title)
            .setMessage(activity.getString(R.string.map_sure_text, server.name))
            .setPositiveButton(R.string.map_sure_yes) { _, _ -> MapCompare.ask(server, hosts, sure = true) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun confirmAdd(hosts: List<LanHost>, count: Int) {
        AlertDialog.Builder(activity)
            .setTitle(activity.getString(R.string.map_add_title, count))
            .setMessage(activity.getString(R.string.map_add_text, MapCompare.state.server?.name.orEmpty()))
            .setPositiveButton(R.string.map_add_yes) { _, _ -> MapCompare.addNew(hosts) }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }
}
