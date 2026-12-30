package fi.z9.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import fi.z9.companion.R

/** A thin bar that is filled as far as a value goes. The number itself stands next to it, so screen readers skip this. */
class MeterView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var share = 0f
    private var colour = 0
    private var track = false

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    /** [track] also shows the empty rest of the bar. */
    fun show(share: Double, colour: Int, track: Boolean = true) {
        this.share = share.toFloat().coerceIn(0f, 1f)
        this.colour = colour
        this.track = track
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val round = height / 2f
        if (track) {
            paint.color = context.getColor(R.color.z9_dim)
            canvas.drawRoundRect(0f, 0f, width.toFloat(), height.toFloat(), round, round, paint)
        }
        if (share <= 0f) return
        paint.color = colour
        canvas.drawRoundRect(0f, 0f, maxOf(height.toFloat(), width * share), height.toFloat(), round, round, paint)
    }
}
