package fi.z9.companion.ui

import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import android.view.LayoutInflater
import android.view.View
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
import fi.z9.companion.pairing.QrPairingParser
import org.json.JSONObject

/** Controls the Servers tab: paired server cards, QR/paste pairing, and battery-optimization prompt. */
class ServersTabController(
    private val activity: AppCompatActivity,
    private val launchQrScanner: () -> Unit,
) {
    private val txtStatus: TextView = activity.findViewById(R.id.txtStatus)
    private val txtHeaderPill: TextView = activity.findViewById(R.id.txtHeaderPill)
    private val instanceList: LinearLayout = activity.findViewById(R.id.instanceList)

    fun bind() {
        activity.findViewById<Button>(R.id.btnScanQr).setOnClickListener { launchQrScanner() }
        activity.findViewById<Button>(R.id.btnPasteQr).setOnClickListener {
            val input = EditText(activity).apply {
                hint = "{\"v\":1,\"n\":...,\"u\":...,\"p\":...,\"c\":...}"
                setTextColor(activity.getColor(R.color.z9_text))
                setHintTextColor(Color.parseColor("#64748B"))
                setPadding(36, 28, 36, 28)
            }
            AlertDialog.Builder(activity)
                .setTitle(R.string.paste_qr)
                .setView(input)
                .setPositiveButton("Pair") { _, _ -> pairFromQrJson(input.text.toString()) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }
    }

    private fun friendlyNetError(e: Exception, url: String): String {
        val raw = (e.message ?: "Connection failed").replace(Regex("to /([0-9a-fA-F:.]+)"), "to $1")
        return "Could not reach $url ($raw). Make sure the phone is on the same LAN or VPN."
    }

    fun pairFromQrJson(raw: String) {
        val parsed = when (val r = QrPairingParser.parse(raw)) {
            is QrPairingParser.Result.Ok -> r.payload
            is QrPairingParser.Result.Error -> {
                Toast.makeText(activity, r.message, Toast.LENGTH_LONG).show()
                return
            }
        }
        txtStatus.visibility = View.VISIBLE
        txtStatus.setTextColor(activity.getColor(R.color.z9_accent))
        txtStatus.text = "Pairing with ${parsed.name} (${parsed.url})…"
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
                        txtStatus.visibility = View.VISIBLE
                        txtStatus.setTextColor(Color.parseColor("#F87171"))
                        txtStatus.text = "Pairing failed: $err"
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
                    txtStatus.visibility = View.VISIBLE
                    txtStatus.setTextColor(Color.parseColor("#10B981"))
                    txtStatus.text = "Paired with $serverName"
                    CompanionService.startOrReload(activity)
                    render()
                    askForUnrestrictedBattery()
                }
            } catch (e: Exception) {
                val msg = friendlyNetError(e, parsed.url)
                activity.runOnUiThread {
                    txtStatus.visibility = View.VISIBLE
                    txtStatus.setTextColor(Color.parseColor("#F87171"))
                    txtStatus.text = msg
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

    fun render() {
        val list = InstanceStore.list(activity)
        instanceList.removeAllViews()
        val conn = list.count { !it.revoked && InstanceStore.liveState[it.id] == "connected" }
        txtHeaderPill.text = if (list.isEmpty()) "0 paired" else "$conn / ${list.size} online"
        txtHeaderPill.setTextColor(Color.parseColor(if (conn > 0) "#10B981" else "#22D3EE"))

        if (list.isEmpty()) {
            txtStatus.visibility = View.VISIBLE
            txtStatus.setTextColor(activity.getColor(R.color.z9_text_muted))
            txtStatus.text = activity.getString(R.string.empty_instances)
            return
        }
        txtStatus.visibility = View.GONE

        val inflater = LayoutInflater.from(activity)
        for (inst in list) {
            val card = inflater.inflate(R.layout.item_instance, instanceList, false)
            val state = if (inst.revoked) "revoked" else (InstanceStore.liveState[inst.id] ?: "connecting")
            val badge = card.findViewById<TextView>(R.id.itemBadge)
            when {
                inst.revoked -> {
                    badge.text = "REVOKED"
                    badge.setTextColor(Color.parseColor("#F87171"))
                }
                state == "connected" -> {
                    badge.text = "CONNECTED"
                    badge.setTextColor(Color.parseColor("#10B981"))
                }
                state == "connecting" -> {
                    badge.text = "CONNECTING"
                    badge.setTextColor(activity.getColor(R.color.z9_accent))
                }
                else -> {
                    badge.text = "OFFLINE"
                    badge.setTextColor(Color.parseColor("#FBBF24"))
                }
            }

            card.findViewById<TextView>(R.id.itemTitle).text = inst.name
            card.findViewById<TextView>(R.id.itemUrl).text = inst.url

            val pinView = card.findViewById<TextView>(R.id.itemPin)
            if (inst.certSha256.length == 64) {
                pinView.text = "TLS pin: ${inst.certSha256.take(16)}…"
                pinView.setTextColor(activity.getColor(R.color.z9_accent))
            } else {
                val https = inst.url.startsWith("https:", ignoreCase = true)
                pinView.text = if (https) "HTTPS (trusted certificate)" else "HTTP (not encrypted)"
                pinView.setTextColor(Color.parseColor(if (https) "#22D3EE" else "#F59E0B"))
            }

            card.findViewById<Button>(R.id.itemRemove).setOnClickListener {
                AlertDialog.Builder(activity)
                    .setTitle("Remove ${inst.name}?")
                    .setMessage("This removes ${inst.name} from this phone. Revoke the phone in Z9 too, so that its key stops working. Other paired Z9 servers are not affected.")
                    .setPositiveButton(R.string.remove) { _, _ ->
                        InstanceStore.remove(activity, inst.id)
                        CompanionService.startOrReload(activity)
                        render()
                    }
                    .setNegativeButton(android.R.string.cancel, null)
                    .show()
            }
            instanceList.addView(card)
        }
    }
}
