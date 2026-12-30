package fi.z9.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import fi.z9.companion.R

/** One bar for each Wi-Fi channel: the higher, the busier. The proposed channel is green. */
class ChannelBarsView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private var bars: List<Pair<Int, Int>> = emptyList()
    private var best: Int? = null
    private val density = resources.displayMetrics.density
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val label = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }

    fun show(load: Map<Int, Int>, bestChannel: Int?) {
        bars = load.toList()
        best = bestChannel
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (bars.isEmpty()) return
        val slot = width.toFloat() / bars.size
        val textSize = minOf(11f * density, slot * 1.1f).coerceAtLeast(8f * density)
        label.textSize = textSize
        val floor = height - textSize * 1.6f
        val top = maxOf(100, bars.maxOf { it.second })
        val gap = minOf(3f * density, slot * 0.2f)
        val every = maxOf(1, Math.ceil((label.measureText("188") / slot).toDouble()).toInt()) // no numbers on top of each other
        bars.forEachIndexed { i, (channel, load) ->
            val share = load.toFloat() / top
            val isBest = channel == best
            fill.color = context.getColor(if (isBest) R.color.z9_ok else if (share > 0.65f) R.color.z9_bad else if (share > 0.3f) R.color.z9_warn else R.color.z9_accent)
            val barTop = floor - maxOf(2f * density, share * floor)
            canvas.drawRect(i * slot + gap / 2, barTop, (i + 1) * slot - gap / 2, floor, fill)
            if (i % every == 0) {
                label.color = context.getColor(if (isBest) R.color.z9_ok else R.color.z9_text_muted)
                canvas.drawText(channel.toString(), (i + 0.5f) * slot, height - textSize * 0.3f, label)
            }
        }
    }
}
