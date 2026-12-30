package fi.z9.companion.ui

import android.content.Intent
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.CompanionService
import fi.z9.companion.InstanceStore
import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.explain
import fi.z9.companion.pairing.QrPairingParser
import org.json.JSONObject

/** Controls the Servers tab: the paired servers, pairing by QR code or pasted code, and the question about saving battery. */
class ServersTabController(
    private val activity: AppCompatActivity,
    private val launchQrScanner: () -> Unit,
) {
    private val txtStatus: TextView = activity.findViewById(R.id.txtStatus)
    private val pairTitle: TextView = activity.findViewById(R.id.txtPairTitle)
    private val instanceList: LinearLayout = activity.findViewById(R.id.instanceList)

    fun bind() {
        activity.findViewById<Button>(R.id.btnScanQr).setOnClickListener { launchQrScanner() }
        activity.findViewById<Button>(R.id.btnPasteQr).setOnClickListener {
            val input = EditText(activity).apply {
                hint = "{\"v\":1,\"n\":...,\"u\":...,\"p\":...,\"c\":...}"
            }
            AlertDialog.Builder(activity)
                .setTitle(R.string.paste_qr)
                .setView(activity.padded(input))
                .setPositiveButton(R.string.servers_pair_button) { _, _ -> pairFromQrJson(input.text.toString()) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    private fun friendlyNetError(e: Exception, url: String): String {
        val raw = e.explain(activity).replace(Regex("to /([0-9a-fA-F:.]+)"), "to $1")
        return activity.getString(R.string.servers_unreachable, url, raw)
    }

    fun pairFromQrJson(raw: String) {
        val parsed = when (val r = QrPairingParser.parse(raw)) {
            is QrPairingParser.Result.Ok -> r.payload
            is QrPairingParser.Result.Error -> {
                Toast.makeText(activity, r.textRes, Toast.LENGTH_LONG).show()
                return
            }
        }
        say(activity.getString(R.string.servers_pairing, parsed.name), R.color.z9_accent)
        Thread {
            try {
                val deviceName = "${Build.MANUFACTURER} ${Build.MODEL}".trim().ifEmpty { "Android" }
                val payload = JSONObject().put("code", parsed.code).put("deviceName", deviceName)
                val (httpCode, res) = PinnedHttp.postJson(
                    "${parsed.url}/api/v64/android-companion/pair",
                    parsed.pin,
                    payload
                )
                if (httpCode !in 200..299 || !res.optBoolean("ok", false)) {
                    val err = res.optString("error", "HTTP $httpCode")
                    activity.runOnUiThread {
                        say(activity.getString(R.string.servers_failed, err), R.color.z9_bad)
                        Toast.makeText(activity, err, Toast.LENGTH_LONG).show()
                    }
                    return@Thread
                }
                val deviceId = res.optString("deviceId", "")
                val token = res.optString("token", "")
                val serverName = res.optString("instanceName", parsed.name).ifBlank { parsed.name }
                val serverPin = PinnedHttp.normalizePin(res.optString("certSha256", parsed.pin))
                InstanceStore.upsert(
                    activity,
                    Z9Instance(
                        id = deviceId.ifBlank { "${parsed.url.hashCode()}" },
                        name = serverName,
                        url = parsed.url,
                        certSha256 = serverPin,
                        token = token,
                        deviceId = deviceId,
                        revoked = false,
                    )
                )
                activity.runOnUiThread {
                    say(activity.getString(R.string.servers_paired, serverName), R.color.z9_ok)
                    CompanionService.startOrReload(activity)
                    render()
                    askForUnrestrictedBattery()
                }
            } catch (e: Exception) {
                val msg = friendlyNetError(e, parsed.url)
                activity.runOnUiThread {
                    say(msg, R.color.z9_bad)
                    Toast.makeText(activity, msg, Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    /** With battery optimization on, Android cuts the network of a phone that lies still, and alerts arrive late. */
    private fun askForUnrestrictedBattery() {
        val pm = activity.getSystemService(PowerManager::class.java)
        if (activity.isFinishing || pm == null || pm.isIgnoringBatteryOptimizations(activity.packageName)) return
        AlertDialog.Builder(activity)
            .setTitle(R.string.battery_title)
            .setMessage(R.string.battery_text)
            .setPositiveButton(R.string.battery_open) { _, _ ->
                try {
                    activity.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                } catch (_: Exception) {
                    activity.startActivity(Intent(Settings.ACTION_SETTINGS))
                }
            }
            .setNegativeButton(R.string.battery_later, null)
            .show()
    }

    private fun say(text: String, colourRes: Int) {
        txtStatus.showIf(true)
        txtStatus.setTextColor(activity.getColor(colourRes))
        txtStatus.text = text
    }

    fun render() {
        val servers = InstanceStore.list(activity)
        pairTitle.setText(if (servers.isEmpty()) R.string.servers_pair_first else R.string.servers_pair_more)
        instanceList.removeAllViews()
        for (server in servers) {
            val line = instanceList.addLine(R.layout.item_instance)
            val (state, colour) = when {
                server.revoked -> R.string.server_revoked to R.color.z9_bad
                InstanceStore.liveState[server.id] == "connected" -> R.string.server_connected to R.color.z9_ok
                (InstanceStore.liveState[server.id] ?: "connecting") == "connecting" -> R.string.server_connecting to R.color.z9_accent
                else -> R.string.server_offline to R.color.z9_warn
            }
            line.findViewById<TextView>(R.id.itemTitle).text = server.name
            line.findViewById<TextView>(R.id.itemUrl).text = server.url
            line.findViewById<TextView>(R.id.itemState).apply {
                setText(state)
                setTextColor(activity.getColor(colour))
            }
            val open = !server.url.startsWith("https:", ignoreCase = true)
            line.findViewById<TextView>(R.id.itemPin).apply {
                text = security(server)
                setTextColor(activity.getColor(if (open) R.color.z9_warn else R.color.z9_text_muted))
            }
            line.setOnClickListener { showServer(server) }
        }
    }

    private fun security(server: Z9Instance): String = when {
        server.certSha256.length == 64 -> activity.getString(R.string.server_pin, server.certSha256.take(16))
        server.url.startsWith("https:", ignoreCase = true) -> activity.getString(R.string.server_https)
        else -> activity.getString(R.string.server_http)
    }

    private fun showServer(server: Z9Instance) {
        AlertDialog.Builder(activity)
            .setTitle(server.name)
            .setMessage(server.url + "\n" + security(server))
            .setPositiveButton(android.R.string.ok, null)
            .setNeutralButton(R.string.remove) { _, _ -> askRemove(server) }
            .show()
    }

    private fun askRemove(server: Z9Instance) {
        AlertDialog.Builder(activity)
            .setTitle(activity.getString(R.string.server_remove_title, server.name))
            .setMessage(activity.getString(R.string.server_remove_text, server.name))
            .setPositiveButton(R.string.remove) { _, _ ->
                InstanceStore.remove(activity, server.id)
                CompanionService.startOrReload(activity)
                render()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }
}
