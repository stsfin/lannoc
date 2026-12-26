package fi.z9.companion

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var txtStatus: TextView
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
        txtStatus = findViewById(R.id.txtStatus)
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
            val input = EditText(this).apply { hint = "{\"v\":1,\"n\":...,\"u\":...,\"p\":...,\"c\":...}" }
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

    private fun pairFromQrJson(raw: String) {
        val obj = try {
            JSONObject(raw.trim())
        } catch (_: Exception) {
            Toast.makeText(this, "Invalid QR payload", Toast.LENGTH_LONG).show()
            return
        }
        val url = obj.optString("u", "").trim().trimEnd('/')
        val name = obj.optString("n", "Z9 Control Center").trim().ifEmpty { "Z9 Control Center" }
        val pin = obj.optString("p", "").trim().lowercase()
        val code = obj.optString("c", "").trim()
        if (url.isEmpty() || code.isEmpty()) {
            Toast.makeText(this, "QR code missing server address or pairing code", Toast.LENGTH_LONG).show()
            return
        }
        txtStatus.text = "Pairing with $name…"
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
                    txtStatus.text = "Paired with $serverName"
                    CompanionService.startOrReload(this)
                    renderInstances()
                }
            } catch (e: Exception) {
                runOnUiThread {
                    txtStatus.text = "Pairing error: ${e.message}"
                    Toast.makeText(this, e.message ?: "Pairing error", Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    private fun renderInstances() {
        val list = InstanceStore.list(this)
        instanceList.removeAllViews()
        if (list.isEmpty()) {
            txtStatus.text = getString(R.string.empty_instances)
            return
        }
        val conn = list.count { !it.revoked && InstanceStore.liveState[it.id] == "connected" }
        txtStatus.text = "Paired Z9 instances: ${list.size} ($conn connected)"
        for (inst in list) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(20, 16, 20, 16)
            }
            val state = if (inst.revoked) "revoked" else (InstanceStore.liveState[inst.id] ?: "connecting")
            val dot = when {
                inst.revoked -> "🔴"
                state == "connected" -> "🟢"
                else -> "⚪"
            }
            val pinInfo = if (inst.certSha256.length == 64) {
                "Pinned TLS: ${inst.certSha256.take(16)}…"
            } else {
                "HTTP (no TLS cert pin)"
            }
            val title = TextView(this).apply {
                text = "$dot ${inst.name}"
                textSize = 16f
            }
            val sub = TextView(this).apply {
                text = "${inst.url}\n$pinInfo · $state"
                textSize = 12f
            }
            val btnRemove = Button(this).apply {
                text = getString(R.string.remove)
                setOnClickListener {
                    InstanceStore.remove(this@MainActivity, inst.id)
                    CompanionService.startOrReload(this@MainActivity)
                    renderInstances()
                }
            }
            row.addView(title)
            row.addView(sub)
            row.addView(btnRemove)
            instanceList.addView(row)
        }
    }
}
