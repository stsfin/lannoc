package fi.z9.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import fi.z9.companion.R

/** One small box for each port of a Deep Scan. All are there from the start, so nothing on the page moves while it runs. */
class PortCellsView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private val density = resources.displayMetrics.density
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private var ports: List<Int> = emptyList()
    private var checked: Set<Int> = emptySet()
    private var open: Set<Int> = emptySet()

    fun show(ports: List<Int>, checked: Set<Int>, open: Set<Int>) {
        val sameSize = this.ports.size == ports.size
        this.ports = ports
        this.checked = checked
        this.open = open
        if (!sameSize) requestLayout()
        invalidate()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val rows = (ports.size + COLUMNS - 1) / COLUMNS
        val height = rows * HIGH + maxOf(0, rows - 1) * GAP
        setMeasuredDimension(MeasureSpec.getSize(widthMeasureSpec), (height * density).toInt())
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val gap = GAP * density
        val wide = (width - (COLUMNS - 1) * gap) / COLUMNS
        val high = HIGH * density
        val round = 3f * density
        ports.forEachIndexed { i, port ->
            val left = (i % COLUMNS) * (wide + gap)
            val top = (i / COLUMNS) * (high + gap)
            fill.color = context.getColor(
                when (port) {
                    in open -> R.color.z9_accent
                    in checked -> R.color.z9_cell
                    else -> R.color.z9_dim
                }
            )
            canvas.drawRoundRect(left, top, left + wide, top + high, round, round, fill)
        }
    }

    private companion object {
        const val COLUMNS = 27
        const val HIGH = 16f
        const val GAP = 3f
    }
}
