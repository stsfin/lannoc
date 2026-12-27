package fi.z9.companion

import android.Manifest
import android.annotation.SuppressLint
import android.app.KeyguardManager
import android.app.NotificationManager
import android.app.TimePickerDialog
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.text.InputType
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager
import android.webkit.SslErrorHandler
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var txtStatus: TextView
    private lateinit var txtHeaderPill: TextView
    private lateinit var instanceList: LinearLayout

    private lateinit var panelServers: View
    private lateinit var panelAlerts: View
    private lateinit var panelMobile: View
    private lateinit var tabServers: Button
    private lateinit var tabAlerts: Button
    private lateinit var tabMobile: Button

    private lateinit var alertList: LinearLayout
    private lateinit var txtAlertsEmpty: TextView
    private lateinit var btnToggleMute: Button
    private lateinit var btnActiveHours: Button

    private lateinit var spinnerMobileServer: Spinner
    private lateinit var webMobile: WebView
    private lateinit var txtMobileEmpty: TextView

    private lateinit var btnAppLock: Button
    private lateinit var lockOverlay: View
    private lateinit var txtLockError: TextView
    private lateinit var inputLockPin: EditText
    private lateinit var btnUnlockPin: Button
    private lateinit var btnUnlockBio: Button

    private var activeTab = 0 // 0=Servers, 1=Alerts, 2=Mobile
    private var mobileInstances: List<Z9Instance> = emptyList()
    private var activeMobileInstance: Z9Instance? = null
    private var mobileLoadedUrl: String = ""

    // Kept for as long as the app runs, so that turning the phone does not lock it.
    // The time is since the phone started: the clock of the phone can be set back.
    private companion object {
        var appUnlocked = false
        var lastBgAtMs = 0L
    }

    private val legacyUnlockLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == RESULT_OK) onAppUnlocked()
    }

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
            renderAlerts()
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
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

        txtStatus = findViewById(R.id.txtStatus)
        txtHeaderPill = findViewById(R.id.txtHeaderPill)
        instanceList = findViewById(R.id.instanceList)

        panelServers = findViewById(R.id.panelServers)
        panelAlerts = findViewById(R.id.panelAlerts)
        panelMobile = findViewById(R.id.panelMobile)
        tabServers = findViewById(R.id.tabServers)
        tabAlerts = findViewById(R.id.tabAlerts)
        tabMobile = findViewById(R.id.tabMobile)

        alertList = findViewById(R.id.alertList)
        txtAlertsEmpty = findViewById(R.id.txtAlertsEmpty)
        btnToggleMute = findViewById(R.id.btnToggleMute)
        btnActiveHours = findViewById(R.id.btnActiveHours)
        btnToggleMute.setOnClickListener {
            val next = !AlertStore.isAlertsMuted(this)
            AlertStore.setAlertsMuted(this, next)
            CompanionService.startOrReload(this)
            renderAlerts()
        }
        btnActiveHours.setOnClickListener { showActiveHoursDialog() }

        spinnerMobileServer = findViewById(R.id.spinnerMobileServer)
        webMobile = findViewById(R.id.webMobile)
        txtMobileEmpty = findViewById(R.id.txtMobileEmpty)

        btnAppLock = findViewById(R.id.btnAppLock)
        lockOverlay = findViewById(R.id.lockOverlay)
        txtLockError = findViewById(R.id.txtLockError)
        inputLockPin = findViewById(R.id.inputLockPin)
        btnUnlockPin = findViewById(R.id.btnUnlockPin)
        btnUnlockBio = findViewById(R.id.btnUnlockBio)

        btnAppLock.setOnClickListener { showAppLockDialog() }
        btnUnlockPin.setOnClickListener {
            val entered = inputLockPin.text.toString()
            val wait = AppLockStore.waitSeconds(this)
            if (wait > 0) {
                txtLockError.setTextColor(Color.parseColor("#F87171"))
                txtLockError.text = "Too many wrong PINs. Try again in $wait seconds."
                inputLockPin.setText("")
            } else if (AppLockStore.verifyPin(this, entered)) {
                inputLockPin.setText("")
                onAppUnlocked()
            } else {
                txtLockError.setTextColor(Color.parseColor("#F87171"))
                txtLockError.text = "Incorrect PIN. Try again."
                inputLockPin.setText("")
            }
        }
        btnUnlockBio.setOnClickListener { promptBiometricUnlock() }
        updateAppLockButton()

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

        findViewById<Button>(R.id.btnAckAll).setOnClickListener {
            val nm = getSystemService(NotificationManager::class.java)
            AlertStore.list(this).filter { it.kind == "alert" && !it.acknowledged && it.notifId != 0 }
                .forEach { nm.cancel(it.notifId) }
            AlertStore.acknowledgeAll(this)
            renderAlerts()
        }

        findViewById<Button>(R.id.btnClearAcked).setOnClickListener {
            AlertStore.clearAcknowledged(this)
            renderAlerts()
        }

        // Configure Mobile (/mobile) WebView
        webMobile.setBackgroundColor(Color.parseColor("#070C17"))
        webMobile.settings.javaScriptEnabled = true
        webMobile.settings.domStorageEnabled = true
        webMobile.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = false

            override fun onReceivedSslError(view: WebView?, handler: SslErrorHandler?, error: SslError?) {
                val inst = activeMobileInstance
                if (inst != null && inst.certSha256.length == 64 && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    val cert = error?.certificate?.x509Certificate
                    if (cert != null && PinnedHttp.matches(cert, inst.certSha256)) {
                        handler?.proceed()
                        return
                    }
                }
                handler?.cancel()
            }
        }

        findViewById<Button>(R.id.btnMobileReload).setOnClickListener {
            activeMobileInstance?.let { loadMobileFor(it, force = true) }
        }

        spinnerMobileServer.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                val inst = mobileInstances.getOrNull(position) ?: return
                activeMobileInstance = inst
                if (activeTab == 2) loadMobileFor(inst, force = false)
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }

        tabServers.setOnClickListener { selectTab(0) }
        tabAlerts.setOnClickListener { selectTab(1) }
        tabMobile.setOnClickListener { selectTab(2) }

        CompanionService.startOrReload(this)
        renderInstances()
        renderAlerts()
        selectTab(0)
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
        renderInstances()
        renderAlerts()
        enforceAppLockIfNeeded()
    }

    override fun onStop() {
        try { unregisterReceiver(statusReceiver) } catch (_: Exception) {}
        lastBgAtMs = SystemClock.elapsedRealtime()
        super.onStop()
    }

    private fun updateAppLockButton() {
        val enabled = AppLockStore.isLockEnabled(this)
        val hasPin = AppLockStore.hasPin(this)
        val bio = AppLockStore.isBiometricEnabled(this)
        // With the lock on, the list of recent apps shows no picture of the content.
        if (enabled) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if (!enabled) {
            btnAppLock.text = "App Lock: Off (Tap to Set PIN / Biometrics)"
            btnAppLock.setTextColor(Color.parseColor("#94A3B8"))
        } else {
            val mode = when {
                hasPin && bio -> "PIN + Biometrics"
                hasPin -> "PIN only"
                else -> "Biometrics / Device Lock"
            }
            btnAppLock.text = "App Lock: ON ($mode)"
            btnAppLock.setTextColor(Color.parseColor("#10B981"))
        }
    }

    private fun enforceAppLockIfNeeded() {
        if (!AppLockStore.isLockEnabled(this)) {
            lockOverlay.visibility = View.GONE
            appUnlocked = true
            return
        }
        val bgElapsed = if (lastBgAtMs > 0L) (SystemClock.elapsedRealtime() - lastBgAtMs) else Long.MAX_VALUE
        if (!appUnlocked || bgElapsed > 30_000L) {
            appUnlocked = false
            showLockScreen()
        }
    }

    private fun showLockScreen() {
        val hasPin = AppLockStore.hasPin(this)
        val bio = AppLockStore.isBiometricEnabled(this)
        txtLockError.setTextColor(Color.parseColor("#94A3B8"))
        txtLockError.text = "Unlock to view Z9 servers, alerts and /mobile."
        inputLockPin.setText("")
        inputLockPin.visibility = if (hasPin) View.VISIBLE else View.GONE
        btnUnlockPin.visibility = if (hasPin) View.VISIBLE else View.GONE
        btnUnlockBio.visibility = if (bio || !hasPin) View.VISIBLE else View.GONE
        lockOverlay.visibility = View.VISIBLE
        if (bio || !hasPin) {
            lockOverlay.post { promptBiometricUnlock() }
        }
    }

    private fun onAppUnlocked() {
        appUnlocked = true
        lastBgAtMs = 0L
        lockOverlay.visibility = View.GONE
    }

    private fun promptBiometricUnlock() {
        val authenticators = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL
        } else {
            BiometricManager.Authenticators.BIOMETRIC_WEAK
        }
        val bm = BiometricManager.from(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && bm.canAuthenticate(authenticators) == BiometricManager.BIOMETRIC_SUCCESS) {
            val prompt = BiometricPrompt(
                this,
                ContextCompat.getMainExecutor(this),
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                        onAppUnlocked()
                    }
                    override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                        txtLockError.setTextColor(Color.parseColor("#FBBF24"))
                        txtLockError.text = errString
                    }
                }
            )
            val info = BiometricPrompt.PromptInfo.Builder()
                .setTitle("Unlock Z9 Companion")
                .setSubtitle("Authenticate to access Z9 servers, alerts and /mobile")
                .setAllowedAuthenticators(authenticators)
                .build()
            prompt.authenticate(info)
            return
        }
        val km = getSystemService(KeyguardManager::class.java)
        @Suppress("DEPRECATION")
        val lockIntent: Intent? = km?.createConfirmDeviceCredentialIntent("Unlock Z9 Companion", "Authenticate to open Z9 Companion")
        if (lockIntent != null) {
            legacyUnlockLauncher.launch(lockIntent)
        } else if (!AppLockStore.hasPin(this)) {
            Toast.makeText(this, "No phone lock is set; set an App PIN instead.", Toast.LENGTH_LONG).show()
            onAppUnlocked()
        }
    }

    private fun showAppLockDialog() {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 28, 48, 12)
        }
        val chkEnable = CheckBox(this).apply {
            text = "Require App Lock when opening Z9 Companion"
            isChecked = AppLockStore.isLockEnabled(this@MainActivity)
            setTextColor(Color.parseColor("#F8FAFC"))
        }
        val chkBio = CheckBox(this).apply {
            text = "Allow Biometrics / Phone Lock to unlock"
            isChecked = AppLockStore.isBiometricEnabled(this@MainActivity)
            setTextColor(Color.parseColor("#F8FAFC"))
        }
        val pinInput = EditText(this).apply {
            hint = if (AppLockStore.hasPin(this@MainActivity)) "New PIN (4–12 digits, leave blank to keep)" else "Optional App PIN (4–12 digits)"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(Color.parseColor("#F8FAFC"))
            setHintTextColor(Color.parseColor("#64748B"))
        }
        val pinConfirm = EditText(this).apply {
            hint = "Confirm PIN"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(Color.parseColor("#F8FAFC"))
            setHintTextColor(Color.parseColor("#64748B"))
        }
        box.addView(chkEnable)
        box.addView(chkBio)
        box.addView(pinInput)
        box.addView(pinConfirm)

        val dlg = AlertDialog.Builder(this)
            .setTitle("App Lock (PIN & Biometrics)")
            .setView(box)
            .setPositiveButton("Save") { _, _ ->
                val p1 = pinInput.text.toString().trim()
                val p2 = pinConfirm.text.toString().trim()
                if (p1.isNotEmpty()) {
                    if (p1.length < 4) {
                        Toast.makeText(this, "PIN must be at least 4 digits.", Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    if (p1 != p2) {
                        Toast.makeText(this, "PINs do not match.", Toast.LENGTH_LONG).show()
                        return@setPositiveButton
                    }
                    AppLockStore.setPin(this, p1)
                }
                val wantOn = chkEnable.isChecked
                val wantBio = chkBio.isChecked
                if (wantOn && !wantBio && !AppLockStore.hasPin(this)) {
                    Toast.makeText(this, "Set a PIN or enable Biometrics before turning App Lock on.", Toast.LENGTH_LONG).show()
                    return@setPositiveButton
                }
                AppLockStore.setBiometricEnabled(this, wantBio)
                AppLockStore.setLockEnabled(this, wantOn)
                appUnlocked = true
                updateAppLockButton()
                Toast.makeText(this, if (wantOn) "App Lock enabled" else "App Lock disabled", Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton(android.R.string.cancel, null)
        if (AppLockStore.hasPin(this)) {
            dlg.setNeutralButton("Clear PIN") { _, _ ->
                AppLockStore.clearPin(this)
                if (!AppLockStore.isBiometricEnabled(this)) AppLockStore.setLockEnabled(this, false)
                updateAppLockButton()
                Toast.makeText(this, "App PIN cleared", Toast.LENGTH_SHORT).show()
            }
        }
        dlg.show()
    }

    private fun selectTab(idx: Int) {
        activeTab = idx
        panelServers.visibility = if (idx == 0) View.VISIBLE else View.GONE
        panelAlerts.visibility = if (idx == 1) View.VISIBLE else View.GONE
        panelMobile.visibility = if (idx == 2) View.VISIBLE else View.GONE

        val tabs = listOf(tabServers, tabAlerts, tabMobile)
        tabs.forEachIndexed { i, btn ->
            val on = i == idx
            btn.setBackgroundResource(if (on) R.drawable.bg_z9_btn_primary else R.drawable.bg_z9_btn_secondary)
            btn.setTextColor(Color.parseColor(if (on) "#F8FAFC" else "#94A3B8"))
        }
        if (idx == 1) renderAlerts()
        if (idx == 2) {
            syncMobileSpinner()
            activeMobileInstance?.let { loadMobileFor(it, force = false) }
        }
    }

    private fun syncMobileSpinner() {
        mobileInstances = InstanceStore.list(this).filter { !it.revoked }
        if (mobileInstances.isEmpty()) {
            activeMobileInstance = null
            txtMobileEmpty.visibility = View.VISIBLE
            webMobile.visibility = View.GONE
            spinnerMobileServer.adapter = null
            return
        }
        txtMobileEmpty.visibility = View.GONE
        webMobile.visibility = View.VISIBLE
        val names = mobileInstances.map { "${it.name} (${it.url})" }
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, names).apply {
            setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        val prevId = activeMobileInstance?.id
        spinnerMobileServer.adapter = adapter
        val idx = mobileInstances.indexOfFirst { it.id == prevId }.let { if (it >= 0) it else 0 }
        spinnerMobileServer.setSelection(idx)
        activeMobileInstance = mobileInstances[idx]
    }

    private fun loadMobileFor(inst: Z9Instance, force: Boolean) {
        val target = "${inst.url}/mobile"
        if (!force && mobileLoadedUrl == target) return
        mobileLoadedUrl = target
        webMobile.loadUrl(target)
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

    private fun showActiveHoursDialog() {
        var startStr = AlertStore.getActiveStart(this)
        var endStr = AlertStore.getActiveEnd(this)
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 32, 48, 16)
        }
        val chk = CheckBox(this).apply {
            text = "Only send push alerts during active hours"
            isChecked = AlertStore.isScheduleEnabled(this@MainActivity)
            setTextColor(Color.parseColor("#F8FAFC"))
        }
        val btnStart = Button(this).apply {
            text = "Start: $startStr"
            isAllCaps = false
            setTextColor(Color.parseColor("#22D3EE"))
            setBackgroundResource(R.drawable.bg_z9_btn_secondary)
            setOnClickListener {
                val p = startStr.split(":")
                TimePickerDialog(
                    this@MainActivity,
                    { _, h, m ->
                        startStr = "%02d:%02d".format(h, m)
                        text = "Start: $startStr"
                    },
                    p.getOrNull(0)?.toIntOrNull() ?: 8,
                    p.getOrNull(1)?.toIntOrNull() ?: 0,
                    true
                ).show()
            }
        }
        val btnEnd = Button(this).apply {
            text = "End: $endStr"
            isAllCaps = false
            setTextColor(Color.parseColor("#22D3EE"))
            setBackgroundResource(R.drawable.bg_z9_btn_secondary)
            setOnClickListener {
                val p = endStr.split(":")
                TimePickerDialog(
                    this@MainActivity,
                    { _, h, m ->
                        endStr = "%02d:%02d".format(h, m)
                        text = "End: $endStr"
                    },
                    p.getOrNull(0)?.toIntOrNull() ?: 18,
                    p.getOrNull(1)?.toIntOrNull() ?: 0,
                    true
                ).show()
            }
        }
        val hint = TextView(this).apply {
            text = "Alerts outside active hours are still saved in the Alerts tab silently. Your own step-up confirmations always notify."
            setTextColor(Color.parseColor("#94A3B8"))
            textSize = 12f
            setPadding(0, 20, 0, 0)
        }
        box.addView(chk)
        box.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(1, 20) })
        box.addView(btnStart)
        box.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(1, 14) })
        box.addView(btnEnd)
        box.addView(hint)

        AlertDialog.Builder(this)
            .setTitle("Active Alert Hours")
            .setView(box)
            .setPositiveButton("Save") { _, _ ->
                AlertStore.setActiveSchedule(this, chk.isChecked, startStr, endStr)
                CompanionService.startOrReload(this)
                renderAlerts()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun renderAlerts() {
        val muted = AlertStore.isAlertsMuted(this)
        val schedOn = AlertStore.isScheduleEnabled(this)
        btnToggleMute.text = if (muted) "Push: MUTED (Off-Call)" else "Push Alerts: ON"
        btnToggleMute.setTextColor(Color.parseColor(if (muted) "#FBBF24" else "#10B981"))
        btnActiveHours.text = if (schedOn) "${AlertStore.getActiveStart(this)}–${AlertStore.getActiveEnd(this)}" else "Hours: Always"
        btnActiveHours.setTextColor(Color.parseColor(if (schedOn) "#22D3EE" else "#94A3B8"))

        val items = AlertStore.list(this)
        val unacked = items.count { !it.acknowledged && !it.expired }
        tabAlerts.text = if (unacked > 0) "Alerts ($unacked)" else "Alerts"

        alertList.removeAllViews()
        if (items.isEmpty()) {
            txtAlertsEmpty.visibility = View.VISIBLE
            return
        }
        txtAlertsEmpty.visibility = View.GONE

        val fmt = SimpleDateFormat("dd.MM HH:mm:ss", Locale.getDefault())
        val inflater = LayoutInflater.from(this)
        for (a in items) {
            val card = inflater.inflate(R.layout.item_alert, alertList, false)
            card.alpha = if (a.acknowledged || a.expired) 0.62f else 1.0f
            card.findViewById<TextView>(R.id.alertInstance).text = a.instanceName
            card.findViewById<TextView>(R.id.alertTime).text = fmt.format(Date(a.ts))
            card.findViewById<TextView>(R.id.alertTitle).text = a.title
            card.findViewById<TextView>(R.id.alertBody).text = a.body

            val stateView = card.findViewById<TextView>(R.id.alertState)
            val actionsRow = card.findViewById<LinearLayout>(R.id.alertActions)
            actionsRow.removeAllViews()

            val isApproval = (a.kind == "flow_approval" || a.kind == "step_up" || a.kind == "sign_in") && a.approvalId.isNotBlank()
            when {
                a.decision == "approved" -> {
                    stateView.text = "APPROVED"
                    stateView.setTextColor(Color.parseColor("#10B981"))
                    actionsRow.visibility = View.GONE
                }
                a.decision == "denied" -> {
                    stateView.text = "DECLINED"
                    stateView.setTextColor(Color.parseColor("#F87171"))
                    actionsRow.visibility = View.GONE
                }
                a.acknowledged -> {
                    stateView.text = "ACKED"
                    stateView.setTextColor(Color.parseColor("#94A3B8"))
                    actionsRow.visibility = View.GONE
                }
                a.expired -> {
                    stateView.text = "EXPIRED"
                    stateView.setTextColor(Color.parseColor("#94A3B8"))
                    actionsRow.visibility = View.GONE
                }
                isApproval -> {
                    stateView.text = when (a.kind) {
                        "sign_in" -> "SIGN IN"
                        "step_up" -> "CONFIRM"
                        else -> "APPROVAL"
                    }
                    stateView.setTextColor(Color.parseColor("#FBBF24"))
                    actionsRow.visibility = View.VISIBLE

                    val btnApprove = Button(this).apply {
                        text = getString(R.string.approve)
                        isAllCaps = false
                        setTextColor(Color.parseColor("#F8FAFC"))
                        setBackgroundResource(R.drawable.bg_z9_btn_primary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            startActivity(
                                Intent(this@MainActivity, ApprovalConfirmActivity::class.java).apply {
                                    putExtra("instanceId", a.instanceId)
                                    putExtra("instanceName", a.instanceName)
                                    putExtra("kind", a.kind)
                                    putExtra("approvalId", a.approvalId)
                                    putExtra("title", a.title)
                                    putExtra("body", a.body)
                                    putExtra("notifId", a.notifId)
                                    if (a.options.isNotEmpty()) putStringArrayListExtra("options", ArrayList(a.options))
                                }
                            )
                        }
                    }
                    val btnDeny = Button(this).apply {
                        text = getString(R.string.decline)
                        isAllCaps = false
                        setTextColor(Color.parseColor("#FCA5A5"))
                        setBackgroundResource(R.drawable.bg_z9_btn_danger)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            sendBroadcast(
                                Intent(this@MainActivity, ActionReceiver::class.java).apply {
                                    putExtra("instanceId", a.instanceId)
                                    putExtra("kind", a.kind)
                                    putExtra("approvalId", a.approvalId)
                                    putExtra("decision", "deny")
                                    putExtra("notifId", a.notifId)
                                }
                            )
                        }
                    }
                    actionsRow.addView(btnApprove)
                    val sp = View(this).apply { layoutParams = LinearLayout.LayoutParams(16, 1) }
                    actionsRow.addView(sp)
                    actionsRow.addView(btnDeny)
                    // For one that was already answered in Z9 or on another phone
                    val btnDismiss = Button(this).apply {
                        text = "Dismiss"
                        isAllCaps = false
                        setTextColor(Color.parseColor("#94A3B8"))
                        setBackgroundResource(R.drawable.bg_z9_btn_secondary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            if (a.notifId != 0) getSystemService(NotificationManager::class.java).cancel(a.notifId)
                            AlertStore.acknowledge(this@MainActivity, a.id)
                            renderAlerts()
                        }
                    }
                    actionsRow.addView(View(this).apply { layoutParams = LinearLayout.LayoutParams(16, 1) })
                    actionsRow.addView(btnDismiss)
                }
                else -> {
                    stateView.text = if (a.severity == "critical") "CRITICAL" else "NEW"
                    stateView.setTextColor(Color.parseColor(if (a.severity == "critical") "#F87171" else "#22D3EE"))
                    actionsRow.visibility = View.VISIBLE

                    val btnAck = Button(this).apply {
                        text = "Acknowledge"
                        isAllCaps = false
                        setTextColor(Color.parseColor("#E2E8F0"))
                        setBackgroundResource(R.drawable.bg_z9_btn_secondary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            if (a.notifId != 0) getSystemService(NotificationManager::class.java).cancel(a.notifId)
                            AlertStore.acknowledge(this@MainActivity, a.id)
                            renderAlerts()
                        }
                    }
                    actionsRow.addView(btnAck)
                }
            }
            alertList.addView(card)
        }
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
