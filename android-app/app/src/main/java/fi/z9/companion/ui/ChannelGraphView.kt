package fi.z9.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.util.AttributeSet
import android.view.View
import fi.z9.companion.R
import fi.z9.companion.scan.HeardWifi
import fi.z9.companion.scan.WifiBand
import fi.z9.companion.scan.WifiChannels

/** One curve for each network: as high as its signal and as wide as the channels it uses. */
class ChannelGraphView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private var band = WifiBand.GHZ24
    private var networks: List<Pair<HeardWifi, Int>> = emptyList()
    private var span = 0..1
    private val density = resources.displayMetrics.density
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 2f * density
    }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val grid = Paint().apply { color = context.getColor(R.color.z9_border) }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 11f * density }
    private val curve = Path()

    /** The networks of one band, each with its colour. */
    fun show(band: WifiBand, networks: List<Pair<HeardWifi, Int>>) {
        this.band = band
        this.networks = networks
        span = WifiChannels.span(band, networks.map { it.first })
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (networks.isEmpty()) return
        val left = text.measureText("-100") + 6f * density
        val bottom = height - 18f * density
        val top = 16f * density
        val strongest = maxOf(-40, networks.maxOf { it.first.dbm }).coerceAtMost(-10)
        fun x(mhz: Int) = left + (mhz - span.first).toFloat() / (span.last - span.first) * (width - left)
        fun y(dbm: Int) = bottom - (dbm - FLOOR_DBM).coerceAtLeast(0).toFloat() / (strongest - FLOOR_DBM) * (bottom - top)

        text.color = context.getColor(R.color.z9_text_muted)
        text.textAlign = Paint.Align.RIGHT
        for (dbm in FLOOR_DBM..strongest step 10) {
            canvas.drawLine(left, y(dbm), width.toFloat(), y(dbm), grid)
            canvas.drawText("$dbm", left - 4f * density, y(dbm) + 4f * density, text)
        }
        text.textAlign = Paint.Align.CENTER
        var free = 0f // no channel numbers on top of each other
        for (channel in WifiChannels.shown(band)) {
            val at = x(band.mhz(channel))
            val half = text.measureText("$channel") / 2 + 2f * density
            if (at - half < maxOf(free, left - half) || at + half > width) continue
            canvas.drawText("$channel", at, height - 4f * density, text)
            free = at + half
        }

        canvas.save()
        canvas.clipRect(left, 0f, width.toFloat(), bottom)
        for ((wifi, color) in networks.asReversed()) { // the strongest on top
            val used = wifi.usedMhz
            val from = x(used.first)
            val to = x(used.last)
            curve.reset()
            curve.moveTo(from, bottom)
            curve.quadTo((from + to) / 2, 2 * y(wifi.dbm) - bottom, to, bottom) // its top is half way to this point
            fill.color = color
            fill.alpha = 45
            canvas.drawPath(curve, fill)
            line.color = color
            canvas.drawPath(curve, line)
        }
        canvas.restore()

        val taken = ArrayList<RectF>()
        for ((wifi, color) in networks) { // the strongest get their name first, one that finds no place is only in the list
            if (wifi.name.isEmpty()) continue
            val name = if (wifi.name.length > 18) wifi.name.take(17) + "…" else wifi.name
            val half = text.measureText(name) / 2
            val used = wifi.usedMhz
            val at = ((x(used.first) + x(used.last)) / 2).coerceIn(minOf(left + half, width / 2f), maxOf(width - half, width / 2f))
            val base = y(wifi.dbm) - 4f * density
            val box = RectF(at - half, base - text.textSize, at + half, base)
            if (taken.any { RectF.intersects(it, box) }) continue
            taken.add(box)
            text.color = color
            canvas.drawText(name, at, base, text)
        }
    }

    private companion object {
        const val FLOOR_DBM = -100
    }
}
