package fi.z9.companion.ui

import android.text.InputType
import android.view.Gravity
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import fi.z9.companion.InstanceStore
import fi.z9.companion.R
import fi.z9.companion.scan.HostPrefsStore
import fi.z9.companion.scan.HostPrefsStore.ThemeMode
import fi.z9.companion.scan.SpeedTest
import fi.z9.companion.security.AppLockController

/** The settings of the app. Each one counts at once, there is no button to save. */
class SettingsPage(
    private val activity: AppCompatActivity,
    private val pages: PageHost,
    private val appLock: AppLockController,
    private val onClosed: () -> Unit,
) {
    fun open() {
        val view = pages.open(KEY, R.layout.page_rows, onClosed)
        view.findViewById<TextView>(R.id.pageTitle).setText(R.string.open_settings)
        val rows = Rows(view.findViewById(R.id.pageRows))
        render(rows)
    }

    private fun text(res: Int) = activity.getString(res)

    private fun render(rows: Rows) {
        val again = { render(rows) }
        rows.clear()
        rows.heading(R.string.settings_scan)
        switch(rows, text(R.string.scan_settings_auto), "", HostPrefsStore.isAutoScanEnabled(activity)) { on, _ -> HostPrefsStore.setAutoScanEnabled(activity, on) }
        val ports = HostPrefsStore.getCustomPortsRaw(activity)
        rows.line(text(R.string.settings_ports), ports.ifEmpty { text(R.string.settings_ports_none) }, R.drawable.ic_z9_next) { askPorts(ports, again) }

        rows.heading(R.string.settings_speed)
        val chosen = HostPrefsStore.getSpeedServer(activity)
        val ways = listOf("" to text(R.string.speed_way_mlab)) +
            InstanceStore.list(activity).filter { !it.revoked }.map { it.id to activity.getString(R.string.speed_way_z9, it.name) }
        val way = ways.firstOrNull { it.first == chosen }?.second ?: text(R.string.settings_server_gone)
        rows.line(text(R.string.settings_who), way, R.drawable.ic_z9_next) { askWho(ways, chosen, again) }
        switch(rows, text(R.string.settings_mlab), text(R.string.settings_mlab_text), HostPrefsStore.isMlabAllowed(activity)) { on, undo ->
            if (on) {
                MlabConsent.ask(activity, R.string.speed_consent_agree, onRefuse = undo) { HostPrefsStore.setMlabAllowed(activity, true) }
            } else {
                HostPrefsStore.setMlabAllowed(activity, false)
                if (SpeedTest.state.running && SpeedTest.state.via.isEmpty()) SpeedTest.stop()
            }
        }

        rows.heading(R.string.settings_look)
        rows.line(text(R.string.settings_theme), control = themes())
        val language = AppLanguage.chosen()
        rows.line(text(R.string.settings_language), if (language.isEmpty()) text(R.string.settings_language_phone) else AppLanguage.nameOf(language), R.drawable.ic_z9_next) { askLanguage(language) }

        rows.heading(R.string.settings_security)
        rows.line(text(R.string.settings_lock), appLock.summary(), R.drawable.ic_z9_next) { appLock.showDialog(again) }

        rows.heading(R.string.settings_more)
        rows.line(text(R.string.help_title), text(R.string.settings_help_text), R.drawable.ic_z9_next) { HelpPage.open(activity, pages) }
    }

    /** [onFlip] gets the new state, and a way to put the switch back. */
    private fun switch(rows: Rows, title: String, text: String, on: Boolean, onFlip: (Boolean, () -> Unit) -> Unit) {
        val control = SwitchCompat(activity).apply {
            isChecked = on
            contentDescription = title
            minimumHeight = activity.dp(44)
        }
        control.setOnClickListener { onFlip(control.isChecked) { control.isChecked = !control.isChecked } }
        rows.line(title, text, control = control) { control.performClick() }
    }

    private fun themes(): LinearLayout {
        val box = LinearLayout(activity)
        val current = HostPrefsStore.getThemeMode(activity)
        for ((mode, name) in listOf(ThemeMode.DARK to R.string.theme_dark, ThemeMode.LIGHT to R.string.theme_light, ThemeMode.SYSTEM to R.string.theme_system)) {
            val choice = TextView(activity).apply {
                setText(name)
                gravity = Gravity.CENTER
                textSize = 14f
                minWidth = activity.dp(60)
                setTextColor(activity.getColorStateList(R.color.z9_tab_text))
                setBackgroundResource(R.drawable.bg_z9_choice)
                isSelected = mode == current
                setOnClickListener {
                    if (isSelected) return@setOnClickListener
                    (parent as LinearLayout).let { group -> for (i in 0 until group.childCount) group.getChildAt(i).isSelected = group.getChildAt(i) === this }
                    HostPrefsStore.setThemeMode(activity, mode)
                }
            }
            box.addView(choice, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, activity.dp(44)).apply { marginStart = activity.dp(6) })
        }
        return box
    }

    private fun askPorts(ports: String, done: () -> Unit) {
        val input = EditText(activity).apply {
            setText(ports)
            setHint(R.string.scan_settings_ports_hint)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        }
        AlertDialog.Builder(activity)
            .setTitle(R.string.settings_ports)
            .setMessage(R.string.settings_ports_text)
            .setView(activity.padded(input))
            .setPositiveButton(R.string.save) { _, _ ->
                HostPrefsStore.setCustomPortsRaw(activity, input.text.toString())
                done()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun askLanguage(chosen: String) {
        val tags = listOf("") + AppLanguage.TAGS.sortedBy { AppLanguage.nameOf(it) }
        val names = listOf(text(R.string.settings_language_phone)) + tags.drop(1).map(AppLanguage::nameOf)
        AlertDialog.Builder(activity)
            .setTitle(R.string.settings_language)
            .setSingleChoiceItems(names.toTypedArray(), tags.indexOf(chosen)) { box, i ->
                box.dismiss()
                AppLanguage.choose(tags[i])
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun askWho(ways: List<Pair<String, String>>, chosen: String, done: () -> Unit) {
        val dialog = AlertDialog.Builder(activity)
            .setTitle(R.string.settings_who)
            .setNegativeButton(android.R.string.cancel, null)
        if (ways.size == 1 && chosen.isEmpty()) {
            dialog.setMessage(R.string.speed_consent_no_z9)
        } else {
            dialog.setSingleChoiceItems(ways.map { it.second }.toTypedArray(), ways.indexOfFirst { it.first == chosen }) { box, i ->
                box.dismiss()
                if (ways[i].first != chosen) {
                    HostPrefsStore.setSpeedServer(activity, ways[i].first)
                    SpeedTest.forget()
                    done()
                }
            }
        }
        dialog.show()
    }

    companion object {
        const val KEY = "settings"
    }
}
