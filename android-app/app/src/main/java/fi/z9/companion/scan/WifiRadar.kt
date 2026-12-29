package fi.z9.companion.scan

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.location.LocationManager
import android.net.wifi.ScanResult
import android.net.wifi.WifiManager
import android.os.Handler
import android.os.Looper
import androidx.core.content.ContextCompat
import androidx.core.location.LocationManagerCompat

/** Listens for the Wi-Fi networks nearby between [start] and [stop]. Android counts that as knowing the location, and asks for it. */
class WifiRadar(context: Context, private val onChange: () -> Unit) {
    enum class Step { NO_PERMISSION, LOCATION_OFF, WIFI_OFF, LOOKING, SHOWN }

    private companion object {
        const val EVERY_MS = 31_000L // Android allows an app four scans in two minutes
    }

    private val app = context.applicationContext
    private val wifi = app.getSystemService(WifiManager::class.java)
    private val main = Handler(Looper.getMainLooper())
    private var running = false

    var step = Step.LOOKING
        private set
    var heard: List<HeardWifi> = emptyList()
        private set

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) = read()
    }

    private val look = object : Runnable {
        override fun run() {
            step = obstacle() ?: if (heard.isEmpty()) Step.LOOKING else Step.SHOWN
            if (step == Step.LOOKING || step == Step.SHOWN) {
                @Suppress("DEPRECATION") // there is no other way to ask for a scan
                val started = wifi.startScan()
                if (!started) read() // too many scans: what Android has heard by itself lately
            }
            onChange()
            main.postDelayed(this, EVERY_MS)
        }
    }

    fun allowed(): Boolean =
        ContextCompat.checkSelfPermission(app, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED

    private fun obstacle(): Step? = when {
        !allowed() -> Step.NO_PERMISSION
        !wifi.isWifiEnabled -> Step.WIFI_OFF
        !LocationManagerCompat.isLocationEnabled(app.getSystemService(LocationManager::class.java)) -> Step.LOCATION_OFF
        else -> null
    }

    fun start() {
        if (running) return
        running = true
        ContextCompat.registerReceiver(app, receiver, IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION), ContextCompat.RECEIVER_EXPORTED) // only the system can send this one
        look.run()
    }

    fun stop() {
        if (!running) return
        running = false
        main.removeCallbacks(look)
        app.unregisterReceiver(receiver)
    }

    /** After a permission or a switch has changed. */
    fun again() {
        if (!running) return
        main.removeCallbacks(look)
        look.run()
    }

    private fun read() {
        val problem = obstacle()
        if (problem == null) {
            val results: List<ScanResult> = try {
                wifi.scanResults
            } catch (_: SecurityException) { // the permission went away this moment
                step = Step.NO_PERMISSION
                return onChange()
            }
            heard = results.map(::heardWifi).filter { it.band != null }.sortedByDescending { it.dbm }
        }
        step = problem ?: Step.SHOWN
        onChange()
    }

    @Suppress("DEPRECATION") // SSID: the replacement needs Android 13
    private fun heardWifi(r: ScanResult) = HeardWifi(
        name = r.SSID.orEmpty(),
        bssid = r.BSSID.orEmpty(),
        mhz = r.frequency,
        dbm = r.level,
        widthMhz = when (r.channelWidth) {
            ScanResult.CHANNEL_WIDTH_20MHZ -> 20
            ScanResult.CHANNEL_WIDTH_40MHZ -> 40
            ScanResult.CHANNEL_WIDTH_80MHZ, ScanResult.CHANNEL_WIDTH_80MHZ_PLUS_MHZ -> 80
            ScanResult.CHANNEL_WIDTH_160MHZ -> 160
            else -> 320 // Wi-Fi 7
        },
        centerMhz = if (r.channelWidth == ScanResult.CHANNEL_WIDTH_160MHZ && r.centerFreq1 > 0) r.centerFreq1 else r.centerFreq0,
    )
}
