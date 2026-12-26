package fi.z9.companion

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var txtStatus: TextView
    private lateinit var txtHeaderPill: TextView
    private lateinit var instanceList: LinearLayout

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* proceed regardless */ }

    private val qrLauncher = registerForActivityResult(ScanContract()) { result ->
        val raw = result.contents ?: return@registerForActivityResult
        pairFromQrJson(raw)
    }

    private val statusReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            renderInstances()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        val headerBar = findViewById<View>(R.id.headerBar)
        val mainContent = findViewById<View>(R.id.mainContent)
        val baseHeaderTop = headerBar.paddingTop
        val baseContentBottom = mainContent.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(headerBar) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(v.paddingLeft, baseHeaderTop + bars.top, v.paddingRight, v.paddingBottom)
            mainContent.setPadding(
                mainContent.paddingLeft,
                mainContent.paddingTop,
                mainContent.paddingRight,
                baseContentBottom + bars.bottom
            )
            insets
        }
        txtStatus = findViewById(R.id.txtStatus)
        txtHeaderPill = findViewById(R.id.txtHeaderPill)
        instanceList = findViewById(R.id.instanceList)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        findViewById<Button>(R.id.btnScanQr).setOnClickListener {
            val opts = ScanOptions().apply {
                setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                setPrompt("Scan Z9 Android Companion QR code")
                setBeepEnabled(false)
                setOrientationLocked(false)
            }
            qrLauncher.launch(opts)
        }

        findViewById<Button>(R.id.btnPasteQr).setOnClickListener {
            val input = EditText(this).apply {
                hint = "{\"v\":1,\"n\":...,\"u\":...,\"p\":...,\"c\":...}"
                setTextColor(Color.parseColor("#F8FAFC"))
                setHintTextColor(Color.parseColor("#64748B"))
                setPadding(36, 28, 36, 28)
            }
            AlertDialog.Builder(this)
                .setTitle(R.string.paste_qr)
                .setView(input)
                .setPositiveButton("Pair") { _, _ -> pairFromQrJson(input.text.toString()) }
                .setNegativeButton(android.R.string.cancel, null)
                .show()
        }

        CompanionService.startOrReload(this)
        renderInstances()
    }

    override fun onStart() {
        super.onStart()
        val filter = IntentFilter(CompanionService.BROADCAST_STATUS)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(statusReceiver, filter, RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("DEPRECATION")
            registerReceiver(statusReceiver, filter)
        }
        renderInstances()
    }

    override fun onStop() {
        try { unregisterReceiver(statusReceiver) } catch (_: Exception) {}
        super.onStop()
    }

    private fun friendlyNetError(e: Exception, url: String): String {
        val raw = (e.message ?: "Connection failed").replace(Regex("to /([0-9a-fA-F:.]+)"), "to $1")
        return "Could not reach $url ($raw). Make sure the phone is on the same LAN or VPN."
    }

    private fun pairFromQrJson(raw: String) {
        val obj = try {
            JSONObject(raw.trim())
        } catch (_: Exception) {
            Toast.makeText(this, "Invalid QR payload", Toast.LENGTH_LONG).show()
            return
        }
        val url = obj.optString("u", "").trim().trimStart('/').trimEnd('/')
        val name = obj.optString("n", "Z9 Control Center").trim().ifEmpty { "Z9 Control Center" }
        val pin = obj.optString("p", "").trim().lowercase()
        val code = obj.optString("c", "").trim()
        if (url.isEmpty() || code.isEmpty()) {
            Toast.makeText(this, "QR code missing server address or pairing code", Toast.LENGTH_LONG).show()
            return
        }
        txtStatus.visibility = View.VISIBLE
        txtStatus.setTextColor(Color.parseColor("#22D3EE"))
        txtStatus.text = "Pairing with $name ($url)…"
        Thread {
            try {
                val deviceName = "${Build.MANUFACTURER} ${Build.MODEL}".trim().ifEmpty { "Android" }
                val payload = JSONObject().put("code", code).put("deviceName", deviceName)
                val (httpCode, res) = PinnedHttp.postJson(
                    "$url/api/v64/android-companion/pair",
                    pin,
                    payload
                )
                if (httpCode !in 200..299 || !res.optBoolean("ok", false)) {
                    val err = res.optString("error", "HTTP $httpCode")
                    runOnUiThread {
                        txtStatus.visibility = View.VISIBLE
                        txtStatus.setTextColor(Color.parseColor("#F87171"))
                        txtStatus.text = "Pairing failed: $err"
                        Toast.makeText(this, err, Toast.LENGTH_LONG).show()
                    }
                    return@Thread
                }
                val deviceId = res.optString("deviceId", "")
                val token = res.optString("token", "")
                val serverName = res.optString("instanceName", name).ifBlank { name }
                val serverPin = res.optString("certSha256", pin).lowercase()
                InstanceStore.upsert(
                    this,
                    Z9Instance(
                        id = deviceId.ifBlank { "${url.hashCode()}" },
                        name = serverName,
                        url = url,
                        certSha256 = serverPin,
                        token = token,
                        deviceId = deviceId,
                        revoked = false,
                    )
                )
                runOnUiThread {
                    txtStatus.visibility = View.VISIBLE
                    txtStatus.setTextColor(Color.parseColor("#10B981"))
                    txtStatus.text = "Paired with $serverName"
                    CompanionService.startOrReload(this)
                    renderInstances()
                    askForUnrestrictedBattery()
                }
            } catch (e: Exception) {
                val msg = friendlyNetError(e, url)
                runOnUiThread {
                    txtStatus.visibility = View.VISIBLE
                    txtStatus.setTextColor(Color.parseColor("#F87171"))
                    txtStatus.text = msg
                    Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    /** With battery optimization on, Android cuts the network of a phone that lies still, and alerts arrive late. */
    private fun askForUnrestrictedBattery() {
        val pm = getSystemService(PowerManager::class.java)
        if (isFinishing || pm == null || pm.isIgnoringBatteryOptimizations(packageName)) return
        AlertDialog.Builder(this)
            .setTitle(R.string.battery_title)
            .setMessage(R.string.battery_text)
            .setPositiveButton(R.string.battery_open) { _, _ ->
                try {
                    startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                } catch (_: Exception) {
                    startActivity(Intent(Settings.ACTION_SETTINGS))
                }
            }
            .setNegativeButton(R.string.battery_later, null)
            .show()
    }

    private fun renderInstances() {
        val list = InstanceStore.list(this)
        instanceList.removeAllViews()
        val conn = list.count { !it.revoked && InstanceStore.liveState[it.id] == "connected" }
        txtHeaderPill.text = if (list.isEmpty()) "0 paired" else "$conn / ${list.size} online"
        txtHeaderPill.setTextColor(
            Color.parseColor(if (conn > 0) "#10B981" else "#22D3EE")
        )

        if (list.isEmpty()) {
            txtStatus.visibility = View.VISIBLE
            txtStatus.setTextColor(Color.parseColor("#94A3B8"))
            txtStatus.text = getString(R.string.empty_instances)
            return
        }
        txtStatus.visibility = View.GONE

        val inflater = LayoutInflater.from(this)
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
                    badge.setTextColor(Color.parseColor("#22D3EE"))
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
                pinView.setTextColor(Color.parseColor("#22D3EE"))
            } else {
                val https = inst.url.startsWith("https:", ignoreCase = true)
                pinView.text = if (https) "HTTPS (trusted certificate)" else "HTTP (not encrypted)"
                pinView.setTextColor(Color.parseColor(if (https) "#22D3EE" else "#F59E0B"))
            }

            card.findViewById<Button>(R.id.itemRemove).setOnClickListener {
                AlertDialog.Builder(this)
                    .setTitle("Remove ${inst.name}?")
                    .setMessage("This removes ${inst.name} from this phone. Revoke the phone in Z9 too, so that its key stops working. Other paired Z9 servers are not affected.")
                    .setPositiveButton(R.string.remove) { _, _ ->
                        InstanceStore.remove(this, inst.id)
                        CompanionService.startOrReload(this)
                        renderInstances()
                    }
                    .setNegativeButton(android.R.string.cancel, null)
                    .show()
            }
            instanceList.addView(card)
        }
    }
}
