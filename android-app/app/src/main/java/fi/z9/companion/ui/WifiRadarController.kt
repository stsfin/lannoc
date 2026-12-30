package fi.z9.companion.ui

import android.Manifest
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import fi.z9.companion.R
import fi.z9.companion.scan.HeardWifi
import fi.z9.companion.scan.WifiBand
import fi.z9.companion.scan.WifiChannels
import fi.z9.companion.scan.WifiRadar
import fi.z9.companion.scan.WifiRadar.Step

/** Controls the Wi-Fi radar in the Scan tab: the networks nearby, how busy each channel is, and the quietest one. */
class WifiRadarController(private val activity: AppCompatActivity, private val askPermission: () -> Unit) {
    private val panel: View = activity.findViewById(R.id.scanRadar)
    private val status: TextView = activity.findViewById(R.id.txtRadarStatus)
    private val button: Button = activity.findViewById(R.id.btnRadarAllow)
    private val graph: ChannelGraphView = activity.findViewById(R.id.radarGraph)
    private val charts: View = activity.findViewById(R.id.radarCharts)
    private val bars: ChannelBarsView = activity.findViewById(R.id.radarBars)
    private val bestRow: View = activity.findViewById(R.id.radarBestRow)
    private val bestText: TextView = activity.findViewById(R.id.txtRadarBest)
    private val advice: TextView = activity.findViewById(R.id.txtRadarAdvice)
    private val every: View = activity.findViewById(R.id.txtRadarEvery)
    private val list: LinearLayout = activity.findViewById(R.id.radarList)
    private val bandRow: LinearLayout = activity.findViewById(R.id.radarBands)
    private val bandButtons = LinkedHashMap<WifiBand, TextView>()
    private val radar = WifiRadar(activity) { render() }
    private var band = WifiBand.GHZ24
    private var refused = false
    private val colours = HashMap<String, Int>() // a network keeps its colour while the app is open

    fun bind() {
        for (b in WifiBand.entries) {
            val btn = TextView(activity).apply {
                text = b.label
                gravity = Gravity.CENTER
                textSize = 14f
                setTextColor(activity.getColorStateList(R.color.z9_tab_text))
                setBackgroundResource(R.drawable.bg_z9_choice)
                setOnClickListener {
                    band = b
                    render()
                }
            }
            val size = LinearLayout.LayoutParams(0, activity.dp(44), 1f)
            if (bandButtons.isNotEmpty()) size.marginStart = activity.dp(8)
            bandRow.addView(btn, size)
            bandButtons[b] = btn
        }
    }

    /** Listens only while somebody looks at it. */
    fun show(visible: Boolean) {
        panel.showIf(visible)
        if (visible) radar.start() else radar.stop()
    }

    fun onPermissionAnswer() {
        refused = !radar.allowed()
        radar.again()
    }

    private fun open(action: String, app: Boolean = false) {
        val intent = Intent(action)
        if (app) intent.data = Uri.fromParts("package", activity.packageName, null)
        activity.startActivity(intent)
    }

    private fun askOrOpenSettings() {
        // after two refusals Android asks no more: then only its settings help
        if (refused && !ActivityCompat.shouldShowRequestPermissionRationale(activity, Manifest.permission.ACCESS_FINE_LOCATION)) {
            open(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, app = true)
        } else {
            askPermission()
        }
    }

    private fun render() {
        for ((b, btn) in bandButtons) btn.isSelected = b == band
        val heard = radar.heard
        val inBand = heard.filter { it.band == band }
        val best = WifiChannels.best(band, heard)
        val (buttonText, action) = when (radar.step) {
            Step.NO_PERMISSION -> R.string.radar_allow to { askOrOpenSettings() }
            Step.LOCATION_OFF -> R.string.radar_open_location to { open(Settings.ACTION_LOCATION_SOURCE_SETTINGS) }
            Step.WIFI_OFF -> R.string.radar_open_wifi to { open(Settings.ACTION_WIFI_SETTINGS) }
            else -> 0 to {}
        }
        button.visibility = if (buttonText == 0) View.GONE else View.VISIBLE
        if (buttonText != 0) {
            button.setText(buttonText)
            button.setOnClickListener { action() }
        }
        status.text = when (radar.step) {
            Step.NO_PERMISSION -> activity.getString(R.string.radar_why)
            Step.LOCATION_OFF -> activity.getString(R.string.radar_location_off)
            Step.WIFI_OFF -> activity.getString(R.string.radar_wifi_off)
            Step.LOOKING -> activity.getString(R.string.radar_looking)
            Step.SHOWN ->
                if (inBand.isEmpty()) activity.getString(R.string.radar_none, band.label) else ""
        }
        status.showIf(status.text.isNotEmpty())
        bestRow.showIf(radar.step == Step.SHOWN && best != null)
        if (best != null) {
            bestText.text = best.toString()
            advice.text = activity.getString(R.string.radar_advice, best)
        }
        every.showIf(radar.step == Step.SHOWN || radar.step == Step.LOOKING)
        val shown = radar.step == Step.SHOWN && inBand.isNotEmpty()
        charts.showIf(shown)
        list.removeAllViews()
        if (!shown) return
        val light = activity.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK != Configuration.UI_MODE_NIGHT_YES
        val palette = if (light) ON_LIGHT else ON_DARK
        fun colour(wifi: HeardWifi) = colours.getOrPut(wifi.bssid) { Color.parseColor(palette[colours.size % palette.size]) }
        graph.show(band, inBand.map { it to colour(it) })
        bars.show(WifiChannels.load(band, heard), best)
        for (wifi in inBand) {
            val line = list.addLine(R.layout.item_wifi)
            val colour = colour(wifi)
            line.findViewById<ImageView>(R.id.wifiDot).imageTintList = ColorStateList.valueOf(colour)
            line.findViewById<TextView>(R.id.wifiName).text = wifi.name.ifEmpty { activity.getString(R.string.radar_hidden) }
            line.findViewById<TextView>(R.id.wifiDetails).text = activity.getString(R.string.radar_details, wifi.channel, wifi.widthMhz)
            line.findViewById<TextView>(R.id.wifiAddress).text = wifi.bssid
            line.findViewById<TextView>(R.id.wifiSignal).text = activity.getString(R.string.radar_dbm, wifi.dbm)
            line.findViewById<MeterView>(R.id.wifiMeter).show(WifiChannels.percent(wifi.dbm) / 100.0, colour)
        }
    }

    private companion object {
        val ON_LIGHT = listOf("#0E7490", "#B91C1C", "#15803D", "#B45309", "#6D28D9", "#BE185D", "#1D4ED8", "#C2410C", "#4D7C0F", "#334155")
        val ON_DARK = listOf("#22D3EE", "#F87171", "#4ADE80", "#FBBF24", "#A78BFA", "#F472B6", "#60A5FA", "#FB923C", "#A3E635", "#E2E8F0")
    }
}
