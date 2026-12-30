package fi.z9.companion.ui

import android.Manifest
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.provider.Settings
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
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
    private val list: LinearLayout = activity.findViewById(R.id.radarList)
    private val bandRow: LinearLayout = activity.findViewById(R.id.radarBands)
    private val bandButtons = LinkedHashMap<WifiBand, Button>()
    private val radar = WifiRadar(activity) { render() }
    private var band = WifiBand.GHZ24
    private var refused = false
    private val colours = HashMap<String, Int>() // a network keeps its colour while the app is open

    fun bind() {
        val density = activity.resources.displayMetrics.density
        for (b in WifiBand.entries) {
            val btn = Button(activity).apply {
                text = b.label
                isAllCaps = false
                textSize = 12f
                setOnClickListener {
                    band = b
                    render()
                }
            }
            val size = LinearLayout.LayoutParams(0, (36 * density).toInt(), 1f)
            if (bandButtons.isNotEmpty()) size.marginStart = (6 * density).toInt()
            bandRow.addView(btn, size)
            bandButtons[b] = btn
        }
    }

    /** Listens only while somebody looks at it. */
    fun show(visible: Boolean) {
        panel.visibility = if (visible) View.VISIBLE else View.GONE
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
        for ((b, btn) in bandButtons) {
            btn.setBackgroundResource(if (b == band) R.drawable.bg_z9_btn_primary else R.drawable.bg_z9_btn_secondary)
            btn.setTextColor(if (b == band) Color.WHITE else activity.getColor(R.color.z9_text_muted))
        }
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
                if (best == null) activity.getString(R.string.radar_none, band.label)
                else activity.getString(R.string.radar_best, best, inBand.size, band.label)
        }
        val shown = radar.step == Step.SHOWN && inBand.isNotEmpty()
        charts.visibility = if (shown) View.VISIBLE else View.GONE
        list.removeAllViews()
        if (!shown) return
        fun colour(wifi: HeardWifi) = colours.getOrPut(wifi.bssid) { Color.parseColor(PALETTE[colours.size % PALETTE.size]) }
        graph.show(band, inBand.map { it to colour(it) })
        bars.show(WifiChannels.load(band, heard), best)
        val inflater = LayoutInflater.from(activity)
        for (wifi in inBand) {
            val card = inflater.inflate(R.layout.item_host, list, false)
            card.findViewById<TextView>(R.id.hostTitle).apply {
                text = wifi.name.ifEmpty { activity.getString(R.string.radar_hidden) }
                setTextColor(colour(wifi))
            }
            card.findViewById<TextView>(R.id.hostAddress).text = wifi.bssid
            card.findViewById<TextView>(R.id.hostRole).text = activity.getString(R.string.radar_signal, WifiChannels.percent(wifi.dbm))
            card.findViewById<TextView>(R.id.hostPorts).text = activity.getString(R.string.radar_details, wifi.channel, wifi.widthMhz, wifi.dbm)
            list.addView(card)
        }
    }

    private companion object {
        val PALETTE = listOf("#22D3EE", "#F87171", "#4ADE80", "#FBBF24", "#A78BFA", "#F472B6", "#60A5FA", "#FB923C", "#A3E635", "#E2E8F0")
    }
}
