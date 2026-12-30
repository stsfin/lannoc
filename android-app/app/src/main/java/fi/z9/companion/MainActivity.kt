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
import android.view.View
import android.widget.Button
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.security.AppLockController
import fi.z9.companion.ui.AlertsTabController
import fi.z9.companion.ui.MobileTabController
import fi.z9.companion.ui.ScanTabController
import fi.z9.companion.ui.ServersTabController

class MainActivity : AppCompatActivity() {

    private lateinit var panelServers: View
    private lateinit var panelAlerts: View
    private lateinit var panelMobile: View
    private lateinit var panelScan: View
    private lateinit var tabServers: Button
    private lateinit var tabAlerts: Button
    private lateinit var tabMobile: Button
    private lateinit var tabScan: Button

    private lateinit var appLock: AppLockController
    private lateinit var serversTab: ServersTabController
    private lateinit var alertsTab: AlertsTabController
    private lateinit var mobileTab: MobileTabController
    private lateinit var scanTab: ScanTabController

    private var activeTab = 0 // 0=Servers, 1=Alerts, 2=Mobile, 3=Scan

    private val legacyUnlockLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == RESULT_OK) appLock.onAppUnlocked()
    }

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* proceed regardless */ }

    private val locationLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { scanTab.radar.onPermissionAnswer() }

    private val qrLauncher = registerForActivityResult(ScanContract()) { result ->
        val raw = result.contents ?: return@registerForActivityResult
        serversTab.pairFromQrJson(raw)
    }

    private val statusReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            serversTab.render()
            alertsTab.render()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        AppCompatDelegate.setDefaultNightMode(HostPrefsStore.getThemeMode(this).nightMode)
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val headerBar = findViewById<View>(R.id.headerBar)
        val bottomBar = findViewById<View>(R.id.bottomBar)
        val baseHeaderTop = headerBar.paddingTop
        val baseBottomPad = bottomBar.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(headerBar) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(v.paddingLeft, baseHeaderTop + bars.top, v.paddingRight, v.paddingBottom)
            bottomBar.setPadding(
                bottomBar.paddingLeft,
                bottomBar.paddingTop,
                bottomBar.paddingRight,
                baseBottomPad + bars.bottom
            )
            insets
        }

        panelServers = findViewById(R.id.panelServers)
        panelAlerts = findViewById(R.id.panelAlerts)
        panelMobile = findViewById(R.id.panelMobile)
        panelScan = findViewById(R.id.panelScan)
        tabServers = findViewById(R.id.tabServers)
        tabAlerts = findViewById(R.id.tabAlerts)
        tabMobile = findViewById(R.id.tabMobile)
        tabScan = findViewById(R.id.tabScan)

        appLock = AppLockController(this) { intent -> legacyUnlockLauncher.launch(intent) }
        serversTab = ServersTabController(this) {
            val opts = ScanOptions().apply {
                setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                setPrompt("Scan Z9 Android Companion QR code")
                setBeepEnabled(false)
                setOrientationLocked(false)
            }
            qrLauncher.launch(opts)
        }
        alertsTab = AlertsTabController(this, tabAlerts)
        mobileTab = MobileTabController(this) { activeTab == 2 }
        scanTab = ScanTabController(this) {
            locationLauncher.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION))
        }

        appLock.bind()
        serversTab.bind()
        alertsTab.bind()
        mobileTab.bind()
        scanTab.bind()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        tabServers.setOnClickListener { selectTab(0) }
        tabAlerts.setOnClickListener { selectTab(1) }
        tabMobile.setOnClickListener { selectTab(2) }
        tabScan.setOnClickListener { selectTab(3) }

        CompanionService.startOrReload(this)
        serversTab.render()
        alertsTab.render()
        val reqTab = intent?.getIntExtra(EXTRA_OPEN_TAB, -1) ?: -1
        // Without a paired server only the Scan tab has something to offer.
        selectTab(if (reqTab in 0..2) reqTab else if (InstanceStore.list(this).any { !it.revoked }) TAB_ALERTS else TAB_SCAN)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val reqTab = intent.getIntExtra(EXTRA_OPEN_TAB, -1)
        if (reqTab in 0..2) {
            selectTab(reqTab)
        }
    }

    companion object {
        const val EXTRA_OPEN_TAB = "open_tab"
        const val TAB_SERVERS = 0
        const val TAB_ALERTS = 1
        const val TAB_MOBILE = 2
        const val TAB_SCAN = 3
    }

    override fun onStart() {
        super.onStart()
        val filter = IntentFilter().apply {
            addAction(CompanionService.BROADCAST_STATUS)
            addAction(CompanionService.BROADCAST_ALERTS)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(statusReceiver, filter, RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("DEPRECATION")
            registerReceiver(statusReceiver, filter)
        }
        serversTab.render()
        alertsTab.render()
        scanTab.onVisible(activeTab == 3)
        appLock.enforceIfNeeded()
    }

    override fun onStop() {
        try { unregisterReceiver(statusReceiver) } catch (_: Exception) {}
        appLock.markBackgrounded()
        scanTab.onVisible(false)
        super.onStop()
    }

    override fun onDestroy() {
        scanTab.unbind()
        super.onDestroy()
    }

    private fun selectTab(idx: Int) {
        activeTab = idx
        panelServers.visibility = if (idx == 0) View.VISIBLE else View.GONE
        panelAlerts.visibility = if (idx == 1) View.VISIBLE else View.GONE
        panelMobile.visibility = if (idx == 2) View.VISIBLE else View.GONE
        panelScan.visibility = if (idx == 3) View.VISIBLE else View.GONE

        val tabs = listOf(tabServers, tabAlerts, tabMobile, tabScan)
        tabs.forEachIndexed { i, btn ->
            val on = i == idx
            btn.setBackgroundResource(if (on) R.drawable.bg_z9_btn_primary else R.drawable.bg_z9_btn_secondary)
            btn.setTextColor(if (on) Color.WHITE else getColor(R.color.z9_text_muted))
        }
        if (idx == 1) alertsTab.render()
        if (idx == 2) mobileTab.onTabSelected()
        scanTab.onVisible(idx == 3)
    }
}
