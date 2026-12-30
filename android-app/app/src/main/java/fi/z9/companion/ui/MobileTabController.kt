package fi.z9.companion.ui

import android.annotation.SuppressLint
import android.net.http.SslError
import android.os.Build
import android.view.View
import android.webkit.CookieManager
import android.webkit.SslErrorHandler
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.PinnedHttp
import fi.z9.companion.R
import fi.z9.companion.Z9Instance
import fi.z9.companion.sameOrigin
import fi.z9.companion.service.PageSignIn
import java.io.IOException

/** Controls the Mobile (/mobile) tab: server picker, hardened WebView, and pinned TLS certificate checks. */
class MobileTabController(
    private val activity: AppCompatActivity,
    private val isTabVisible: () -> Boolean,
) {
    private val spinnerMobileServer: Spinner = activity.findViewById(R.id.spinnerMobileServer)
    private val webMobile: WebView = activity.findViewById(R.id.webMobile)
    private val txtMobileEmpty: TextView = activity.findViewById(R.id.txtMobileEmpty)

    private var mobileInstances: List<Z9Instance> = emptyList()
    private var activeMobileInstance: Z9Instance? = null
    private var mobileLoadedUrl: String = ""

    @SuppressLint("SetJavaScriptEnabled")
    fun bind() {
        webMobile.setBackgroundColor(activity.getColor(R.color.z9_bg))
        webMobile.settings.javaScriptEnabled = true
        webMobile.settings.domStorageEnabled = true
        webMobile.settings.allowFileAccess = false
        webMobile.settings.allowContentAccess = false
        webMobile.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                val u = request?.url?.toString() ?: return true
                val scheme = request.url?.scheme?.lowercase() ?: ""
                if (scheme != "http" && scheme != "https") return true
                val inst = activeMobileInstance ?: return true
                if (sameOrigin(inst.url, u)) return false
                // Sign-in with Microsoft, Google or another provider leaves the server, and those refuse a page inside an app.
                Toast.makeText(activity, R.string.mobile_other_site, Toast.LENGTH_LONG).show()
                return true
            }

            override fun onReceivedSslError(view: WebView?, handler: SslErrorHandler?, error: SslError?) {
                val inst = activeMobileInstance
                val errUrl = error?.url ?: ""
                if (
                    inst != null &&
                    inst.certSha256.length == 64 &&
                    Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q &&
                    (errUrl.isEmpty() || sameOrigin(inst.url, errUrl))
                ) {
                    val cert = error?.certificate?.x509Certificate
                    if (cert != null && PinnedHttp.matches(cert, inst.certSha256)) {
                        handler?.proceed()
                        return
                    }
                }
                handler?.cancel()
            }
        }

        activity.findViewById<View>(R.id.btnMobileReload).setOnClickListener {
            activeMobileInstance?.let { loadMobileFor(it, force = true) }
        }

        spinnerMobileServer.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                val inst = mobileInstances.getOrNull(position) ?: return
                activeMobileInstance = inst
                if (isTabVisible()) loadMobileFor(inst, force = false)
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
    }

    fun onTabSelected() {
        syncSpinner()
        activeMobileInstance?.let { loadMobileFor(it, force = false) }
    }

    private fun syncSpinner() {
        mobileInstances = InstanceStore.list(activity).filter { !it.revoked }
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
        val adapter = ArrayAdapter(activity, android.R.layout.simple_spinner_item, names).apply {
            setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        val prevId = activeMobileInstance?.id
        spinnerMobileServer.adapter = adapter
        val idx = mobileInstances.indexOfFirst { it.id == prevId }.let { if (it >= 0) it else 0 }
        spinnerMobileServer.setSelection(idx)
        activeMobileInstance = mobileInstances[idx]
    }

    private fun loadMobileFor(inst: Z9Instance, force: Boolean) {
        val target = "${inst.url}/mobile?embedded=1"
        if (!force && mobileLoadedUrl == target) return
        mobileLoadedUrl = target
        if (PageSignIn.isKnown(inst)) {
            webMobile.loadUrl(target)
            return
        }
        Thread {
            // Without an answer the page says itself that the server cannot be reached.
            val cookie = try { PageSignIn.cookieFor(inst) } catch (_: IOException) { "" }
            activity.runOnUiThread {
                if (activity.isDestroyed || activeMobileInstance?.id != inst.id) return@runOnUiThread
                if (cookie.isEmpty()) webMobile.loadUrl(target)
                else CookieManager.getInstance().setCookie(inst.url, cookie) { webMobile.loadUrl(target) }
            }
        }.start()
    }
}
