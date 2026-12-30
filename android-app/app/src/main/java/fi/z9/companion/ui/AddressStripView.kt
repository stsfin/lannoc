package fi.z9.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.util.AttributeSet
import android.view.View
import fi.z9.companion.R

/** One tick for each address from .1 to .254 of the network: a tall one is in use. */
class AddressStripView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private val density = resources.displayMetrics.density
    private val tick = Paint(Paint.ANTI_ALIAS_FLAG)
    private val label = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = 12f * resources.displayMetrics.scaledDensity
        typeface = Typeface.MONOSPACE
        color = context.getColor(R.color.z9_text_muted)
    }
    private var used: Set<Int> = emptySet()

    init {
        show(emptySet())
    }

    /** The last numbers of the addresses in use. */
    fun show(used: Set<Int>) {
        this.used = used
        contentDescription = if (used.isEmpty()) context.getString(R.string.strip_empty)
        else resources.getQuantityString(R.plurals.strip_used, used.size, used.size)
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val slot = width / 254f
        val bottom = height - label.textSize - 6f * density
        for (address in 1..254) {
            val on = address in used
            val at = (address - 0.5f) * slot
            val half = if (on) maxOf(slot, 1.3f * density) else slot * 0.3f
            tick.color = context.getColor(if (on) R.color.z9_accent else R.color.z9_dim)
            canvas.drawRect(at - half, if (on) 0f else bottom * 0.6f, at + half, bottom, tick)
        }
        val base = height - 3f * density
        label.textAlign = Paint.Align.LEFT
        canvas.drawText(".1", 0f, base, label)
        label.textAlign = Paint.Align.RIGHT
        canvas.drawText(".254", width.toFloat(), base, label)
    }
}
