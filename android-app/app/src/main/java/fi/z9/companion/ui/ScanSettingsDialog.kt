package fi.z9.companion.ui

import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.SpeedTest

/** *Scan → ⚙*: automatic scan, own ports, what makes the speed test, the colours of the app, and its privacy policy. */
class ScanSettingsDialog(private val activity: AppCompatActivity) {
    private val pad = (16 * activity.resources.displayMetrics.density).toInt()

    private fun label(textRes: Int) = TextView(activity).apply {
        setText(textRes)
        setPadding(0, pad, 0, pad / 4)
    }

    private fun <T> choices(options: List<Pair<T, String>>, chosen: T): Pair<RadioGroup, () -> T?> {
        val group = RadioGroup(activity).apply { orientation = RadioGroup.VERTICAL }
        val values = HashMap<Int, T>()
        for ((value, name) in options) {
            val button = RadioButton(activity).apply {
                id = View.generateViewId()
                text = name
                setPadding(0, 0, pad, 0)
            }
            values[button.id] = value
            group.addView(button)
            if (value == chosen) group.check(button.id)
        }
        return group to { values[group.checkedRadioButtonId] }
    }

    fun show() {
        val auto = CheckBox(activity).apply {
            setText(R.string.scan_settings_auto)
            isChecked = HostPrefsStore.isAutoScanEnabled(activity)
        }
        val ports = EditText(activity).apply {
            setText(HostPrefsStore.getCustomPortsRaw(activity))
            hint = activity.getString(R.string.scan_settings_ports_hint)
        }
        val servers = InstanceStore.list(activity).filter { !it.revoked }
        val oldServer = HostPrefsStore.getSpeedServer(activity)
        val ways = listOf("" to activity.getString(R.string.speed_way_mlab)) +
            servers.map { it.id to activity.getString(R.string.speed_way_z9, it.name) }
        val (wayGroup, way) = choices(ways, oldServer)
        val mlab = CheckBox(activity).apply {
            setText(R.string.speed_mlab_allow)
            isChecked = HostPrefsStore.isMlabAllowed(activity)
        }
        mlab.setOnClickListener {
            if (mlab.isChecked) MlabConsent.ask(activity, R.string.speed_consent_agree, onRefuse = { mlab.isChecked = false }) {}
        }
        val oldTheme = HostPrefsStore.getThemeMode(activity)
        val (themeGroup, theme) = choices(
            listOf(
                HostPrefsStore.ThemeMode.DARK to activity.getString(R.string.theme_dark),
                HostPrefsStore.ThemeMode.LIGHT to activity.getString(R.string.theme_light),
                HostPrefsStore.ThemeMode.SYSTEM to activity.getString(R.string.theme_system),
            ),
            oldTheme,
        )
        val privacy = Button(activity, null, android.R.attr.borderlessButtonStyle).apply {
            setText(R.string.privacy_policy)
            isAllCaps = false
            setOnClickListener { WebLink.open(activity, WebLink.PRIVACY_POLICY) }
        }
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad / 2)
            addView(auto)
            addView(label(R.string.scan_settings_ports_label))
            addView(ports)
            addView(label(R.string.speed_way_label))
            if (servers.isNotEmpty() || oldServer.isNotEmpty()) addView(wayGroup)
            addView(mlab)
            addView(label(R.string.scan_settings_theme_label))
            addView(themeGroup)
            addView(privacy)
        }
        AlertDialog.Builder(activity)
            .setTitle(R.string.scan_settings_title)
            .setView(ScrollView(activity).apply { addView(box) })
            .setPositiveButton(android.R.string.ok) { _, _ ->
                HostPrefsStore.setAutoScanEnabled(activity, auto.isChecked)
                HostPrefsStore.setCustomPortsRaw(activity, ports.text.toString())
                HostPrefsStore.setMlabAllowed(activity, mlab.isChecked)
                if (!mlab.isChecked && SpeedTest.state.running && SpeedTest.state.via.isEmpty()) SpeedTest.stop()
                way()?.takeIf { it != oldServer }?.let {
                    HostPrefsStore.setSpeedServer(activity, it)
                    SpeedTest.forget()
                }
                theme()?.takeIf { it != oldTheme }?.let { HostPrefsStore.setThemeMode(activity, it) }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }
}
