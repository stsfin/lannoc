package fi.z9.companion.ui

import android.graphics.Typeface
import android.os.Build
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import fi.z9.companion.R

/** A line of what is known about a device, unless [value] is empty. A tap copies it. */
fun LinearLayout.addDetail(labelRes: Int, value: String, mono: Boolean = false) {
    if (value.isBlank()) return
    val line = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = context.dp(42)
        setPadding(0, context.dp(6), 0, context.dp(6))
        setOnClickListener { context.copyText(context.getString(labelRes), value) }
    }
    line.addView(TextView(context).apply {
        setText(labelRes)
        setTextColor(context.getColor(R.color.z9_text_muted))
        textSize = 14f
    })
    line.addView(TextView(context).apply {
        text = value
        gravity = Gravity.END
        setTextColor(context.getColor(R.color.z9_text))
        textSize = 14f
        if (mono) typeface = Typeface.MONOSPACE
        setPaddingRelative(context.dp(16), 0, 0, 0)
    }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
    addView(line)
}

/** Fills a page with headings and lines, as in the settings. */
class Rows(private val box: LinearLayout) {
    private val ctx = box.context

    fun clear() = box.removeAllViews()

    fun heading(textRes: Int) {
        box.addView(TextView(ctx).apply {
            setText(textRes)
            setTextColor(ctx.getColor(R.color.z9_accent))
            textSize = 14f
            setTypeface(null, Typeface.BOLD)
            setPadding(0, ctx.dp(20), 0, ctx.dp(2))
            if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true
        })
    }

    /** One line. [iconRes] at its end says what a tap does, and [control] stands there instead, such as a switch. */
    fun line(title: String, text: String = "", iconRes: Int = 0, control: View? = null, onTap: (() -> Unit)? = null) {
        val line = box.addLine(R.layout.item_row) as LinearLayout
        line.findViewById<TextView>(R.id.rowTitle).text = title
        line.findViewById<TextView>(R.id.rowText).apply {
            this.text = text
            showIf(text.isNotEmpty())
        }
        line.findViewById<ImageView>(R.id.rowIcon).apply {
            if (iconRes != 0) setImageResource(iconRes)
            showIf(iconRes != 0)
        }
        if (control != null) line.addView(control)
        if (onTap != null) {
            val ripple = TypedValue()
            ctx.theme.resolveAttribute(android.R.attr.selectableItemBackground, ripple, true)
            line.setBackgroundResource(ripple.resourceId)
            line.setOnClickListener { onTap() }
        }
        box.addView(View(ctx).apply { setBackgroundColor(ctx.getColor(R.color.z9_border)) }, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, ctx.dp(1)))
    }
}
