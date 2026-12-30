package fi.z9.companion.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R

/**
 * The full pages above the tabs, such as the settings or one device. They belong to the main window, so the app lock covers them too.
 * The back button, and the arrow at the top, closes the last one.
 */
class PageHost(private val activity: AppCompatActivity) {
    private class Page(val key: String, val view: View, val onClose: () -> Unit)

    private val host: FrameLayout = activity.findViewById(R.id.pageHost)
    private val below: View = activity.findViewById(R.id.mainColumn)
    private val pages = ArrayList<Page>()
    private val back = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() = close()
    }

    /** To open them again after the window was rebuilt, for example because the phone was turned. */
    val keys: ArrayList<String> get() = ArrayList(pages.map { it.key })

    fun bind() = activity.onBackPressedDispatcher.addCallback(activity, back)

    fun open(key: String, layout: Int, onClose: () -> Unit = {}): View {
        val view = LayoutInflater.from(activity).inflate(layout, host, false)
        view.findViewById<View>(R.id.btnBack).setOnClickListener { close() }
        pages.lastOrNull()?.view?.visibility = View.GONE
        pages.add(Page(key, view, onClose))
        host.addView(view)
        show()
        return view
    }

    fun close() {
        val page = pages.removeLastOrNull() ?: return
        host.removeView(page.view)
        pages.lastOrNull()?.view?.visibility = View.VISIBLE
        show()
        page.onClose()
    }

    fun closeAll() {
        while (pages.isNotEmpty()) close()
    }

    private fun show() {
        val any = pages.isNotEmpty()
        host.visibility = if (any) View.VISIBLE else View.GONE
        // a screen reader must not walk into what lies below
        below.importantForAccessibility = if (any) View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS else View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
        back.isEnabled = any
    }
}

fun Context.dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

fun View.showIf(visible: Boolean) {
    visibility = if (visible) View.VISIBLE else View.GONE
}

/** A line of a list: adds [layout] to this and gives it back. */
fun ViewGroup.addLine(layout: Int): View = LayoutInflater.from(context).inflate(layout, this, false).also { addView(it) }

fun Context.copyText(label: String, text: String) {
    getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(label, text))
    Toast.makeText(this, getString(R.string.host_copied, text), Toast.LENGTH_SHORT).show()
}
