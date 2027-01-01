package fi.z9.companion

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.ImageView
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import fi.z9.companion.security.AppLockController
import fi.z9.companion.ui.AlertsTabController
import fi.z9.companion.ui.AppTheme
import fi.z9.companion.ui.DevicePage
import fi.z9.companion.ui.HelpPage
import fi.z9.companion.ui.LabelPage
import fi.z9.companion.ui.MobileTabController
import fi.z9.companion.ui.PageHost
import fi.z9.companion.ui.QrPopupActivity
import fi.z9.companion.ui.ScanTabController
import fi.z9.companion.ui.ServersTabController
import fi.z9.companion.ui.SettingsPage
import fi.z9.companion.ui.SpellingPage

class MainActivity : AppCompatActivity() {

    /** By the number of the tab. */
    private lateinit var panels: List<View>
    private lateinit var tabs: List<View>

    private lateinit var pages: PageHost
    private lateinit var settings: SettingsPage

    private lateinit var appLock: AppLockController
    private lateinit var serversTab: ServersTabController
    private lateinit var alertsTab: AlertsTabController
    private lateinit var mobileTab: MobileTabController
    private lateinit var scanTab: ScanTabController

    private var activeTab = TAB_SCAN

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

    private val labelLauncher = registerForActivityResult(ScanContract()) { result ->
        result.contents?.let(scanTab.labelPage::scanned)
    }

    private val statusReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            serversTab.render()
            alertsTab.render()
        }
    }

    override fun attachBaseContext(newBase: Context) {
        AppTheme.applyWithWebView(newBase)
        super.attachBaseContext(newBase)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val mainContent = findViewById<View>(R.id.mainContent)
        val bottomBar = findViewById<View>(R.id.bottomBar)
        val pageHost = findViewById<View>(R.id.pageHost)
        val barPadding = bottomBar.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.mainRoot)) { _, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            val keyboard = insets.getInsets(WindowInsetsCompat.Type.ime())
            mainContent.setPadding(bars.left, bars.top, bars.right, 0)
            bottomBar.setPadding(bottomBar.paddingLeft, bottomBar.paddingTop, bottomBar.paddingRight, barPadding + bars.bottom)
            pageHost.setPadding(bars.left, bars.top, bars.right, maxOf(bars.bottom, keyboard.bottom))
            insets
        }
        // dark signs in the status bar on the light theme
        val light = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK != Configuration.UI_MODE_NIGHT_YES
        WindowCompat.getInsetsController(window, window.decorView).apply {
            isAppearanceLightStatusBars = light
            isAppearanceLightNavigationBars = light
        }

        panels = listOf(R.id.panelServers, R.id.panelAlerts, R.id.panelMobile, R.id.panelScan).map { findViewById<View>(it) }
        tabs = listOf(R.id.tabServers, R.id.tabAlerts, R.id.tabMobile, R.id.tabScan).map { findViewById<View>(it) }
        val names = listOf(R.string.tab_servers, R.string.tab_alerts, R.string.tab_mobile, R.string.tab_scan)
        val icons = listOf(R.drawable.ic_z9_server, R.drawable.ic_z9_bell, R.drawable.ic_z9_phone, R.drawable.ic_z9_scan)
        tabs.forEachIndexed { i, tab ->
            tab.findViewById<ImageView>(R.id.navIcon).setImageResource(icons[i])
            tab.findViewById<TextView>(R.id.navLabel).setText(names[i])
            tab.setOnClickListener { selectTab(i) }
        }
        pages = PageHost(this)

        appLock = AppLockController(this) { intent -> legacyUnlockLauncher.launch(intent) }
        serversTab = ServersTabController(this) { qrLauncher.launch(qrScan(R.string.scan_qr_prompt)) }
        alertsTab = AlertsTabController(this) { count ->
            tabs[TAB_ALERTS].findViewById<TextView>(R.id.navLabel).text =
                if (count > 0) getString(R.string.tab_alerts_new, count) else getString(R.string.tab_alerts)
        }
        mobileTab = MobileTabController(this) { activeTab == TAB_MOBILE }
        settings = SettingsPage(this, pages, appLock) { scanTab.onVisible(activeTab == TAB_SCAN) }
        scanTab = ScanTabController(
            this, pages, settings::open,
            askLocation = { locationLauncher.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)) },
            scanLabel = { labelLauncher.launch(qrScan(R.string.label_prompt)) },
        )

        panels.forEachIndexed { i, panel ->
            panel.findViewById<TextView>(R.id.pageTitle)?.setText(names[i])
            panel.findViewById<View>(R.id.btnPageSettings).setOnClickListener { settings.open() }
        }

        pages.bind()
        appLock.bind()
        serversTab.bind()
        alertsTab.bind()
        mobileTab.bind()
        val before = savedInstanceState?.getString(STATE_SCAN_TAB)
        scanTab.bind(ScanTabController.SubTab.entries.firstOrNull { it.name == before } ?: ScanTabController.SubTab.DEVICES)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        CompanionService.startOrReload(this)
        serversTab.render()
        alertsTab.render()
        if (savedInstanceState != null) { // the phone was turned, or the theme was changed: back to where the user was
            selectTab(savedInstanceState.getInt(STATE_TAB, TAB_SCAN))
            savedInstanceState.getStringArrayList(STATE_PAGES)?.forEach(::openPage)
            return
        }
        val reqTab = intent?.getIntExtra(EXTRA_OPEN_TAB, -1) ?: -1
        // Without a paired server only the Scan tab has something to offer.
        alertsTab.mark(intent?.getStringExtra(EXTRA_ALERT_ID).orEmpty())
        selectTab(if (reqTab in 0..2) reqTab else if (InstanceStore.list(this).any { !it.revoked }) TAB_ALERTS else TAB_SCAN)
    }

    private fun qrScan(promptRes: Int) = ScanOptions().apply {
        setDesiredBarcodeFormats(ScanOptions.QR_CODE)
        setPrompt(getString(promptRes))
        setBeepEnabled(false)
        setOrientationLocked(false)
        setCaptureActivity(QrPopupActivity::class.java)
    }

    private fun openPage(key: String) = when {
        key == SettingsPage.KEY -> settings.open()
        key == HelpPage.KEY -> HelpPage.open(this, pages)
        key == SpellingPage.KEY -> SpellingPage.open(this, pages)
        key.startsWith(LabelPage.KEY) -> scanTab.labelPage.reopen(key.removePrefix(LabelPage.KEY))
        key.startsWith(DevicePage.KEY) -> scanTab.devicePage.open(key.removePrefix(DevicePage.KEY))
        else -> error("Unknown page $key")
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putInt(STATE_TAB, activeTab)
        outState.putString(STATE_SCAN_TAB, scanTab.subTab.name)
        outState.putStringArrayList(STATE_PAGES, pages.keys)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val reqTab = intent.getIntExtra(EXTRA_OPEN_TAB, -1)
        if (reqTab in 0..2) {
            pages.closeAll()
            alertsTab.mark(intent.getStringExtra(EXTRA_ALERT_ID).orEmpty())
            selectTab(reqTab)
        }
    }

    companion object {
        const val EXTRA_OPEN_TAB = "open_tab"
        const val EXTRA_ALERT_ID = "alert_id"
        private const val STATE_TAB = "tab"
        private const val STATE_SCAN_TAB = "scan_tab"
        private const val STATE_PAGES = "pages"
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
        scanTab.onVisible(activeTab == TAB_SCAN)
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
        alertsTab.unbind()
        super.onDestroy()
    }

    private fun selectTab(tab: Int) {
        activeTab = tab
        panels.forEachIndexed { i, panel -> panel.visibility = if (i == tab) View.VISIBLE else View.GONE }
        tabs.forEachIndexed { i, view -> view.isSelected = i == tab }
        if (tab == TAB_ALERTS) alertsTab.render() else alertsTab.mark("")
        if (tab == TAB_MOBILE) mobileTab.onTabSelected()
        scanTab.onVisible(tab == TAB_SCAN)
    }
}
