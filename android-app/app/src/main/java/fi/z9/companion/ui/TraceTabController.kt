package fi.z9.companion.ui

import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.R
import fi.z9.companion.scan.Hop
import fi.z9.companion.scan.TraceLogic
import fi.z9.companion.scan.Traceroute
import fi.z9.companion.scan.Traceroute.Step

/** *Scan → Trace*: the routers between this phone and an address, and where the time goes. */
class TraceTabController(private val activity: AppCompatActivity) {
    private val panel: View = activity.findViewById(R.id.scanTrace)
    private val input: EditText = activity.findViewById(R.id.editTrace)
    private val button: Button = activity.findViewById(R.id.btnTrace)
    private val title: TextView = activity.findViewById(R.id.txtTraceTitle)
    private val text: TextView = activity.findViewById(R.id.txtTraceText)
    private val list: LinearLayout = activity.findViewById(R.id.traceList)
    private val silent: View = activity.findViewById(R.id.txtTraceSilent)
    private val redraw: () -> Unit = { render() }

    fun bind() {
        button.setOnClickListener { if (Traceroute.state.running) Traceroute.stop() else go() }
        input.setOnEditorActionListener { _, action, _ ->
            if (action == EditorInfo.IME_ACTION_GO && !Traceroute.state.running) go()
            action == EditorInfo.IME_ACTION_GO
        }
        Traceroute.onChange = redraw
        render()
    }

    fun unbind() {
        if (Traceroute.onChange === redraw) Traceroute.onChange = null
    }

    fun show(visible: Boolean) = panel.showIf(visible)

    private fun go() {
        val target = TraceLogic.cleanTarget(input.text.toString())
        if (target == null) {
            input.error = activity.getString(R.string.trace_bad_target)
            return
        }
        input.setText(target)
        input.clearFocus()
        activity.getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(input.windowToken, 0)
        Traceroute.start(activity, target)
    }

    private fun ms(value: Double): String = String.format(if (value < 10) "%.1f" else "%.0f", value)

    private fun render() {
        val s = Traceroute.state
        val step = TraceLogic.largestStep(s.hops)
        button.setText(if (s.running) R.string.scan_stop else if (s.step == Step.IDLE) R.string.trace_start else R.string.trace_again)
        val count = activity.resources.getQuantityString(R.plurals.trace_hops, s.hops.size, s.hops.size)
        val total = s.hops.lastOrNull()?.ms
        title.text = when (s.step) {
            Step.IDLE -> activity.getString(R.string.trace_intro_title)
            Step.RUNNING -> activity.getString(R.string.trace_running)
            Step.STOPPED -> activity.getString(R.string.trace_stopped)
            Step.FAILED -> activity.getString(R.string.trace_failed, s.error)
            Step.DONE -> if (s.end == Hop.End.TARGET && total != null) activity.getString(R.string.trace_done_ms, count, ms(total)) else count
        }
        val delay = if (step == null) activity.getString(R.string.trace_even) else activity.getString(R.string.trace_largest, step.first)
        text.text = when {
            s.step == Step.IDLE -> activity.getString(R.string.trace_intro)
            s.step != Step.DONE -> ""
            s.hops.isEmpty() -> activity.getString(R.string.trace_nobody)
            s.end == Hop.End.REFUSED -> activity.getString(R.string.trace_refused, s.hops.last().let { it.name.ifEmpty { it.ip } })
            s.end == Hop.End.NONE -> activity.getString(R.string.trace_unreached, s.target)
            else -> delay
        }
        text.showIf(text.text.isNotEmpty())
        silent.showIf(s.hops.any { it.ip.isEmpty() })
        list.removeAllViews()
        val slowest = s.hops.mapNotNull { it.ms }.maxOrNull() ?: 1.0
        s.hops.forEachIndexed { i, hop -> addHop(hop, i == 0, i == s.hops.lastIndex, step?.takeIf { it.first == hop.number }?.second, slowest) }
    }

    private fun addHop(hop: Hop, first: Boolean, last: Boolean, step: Double?, slowest: Double) {
        val line = list.addLine(R.layout.item_hop)
        line.findViewById<View>(R.id.hopLineTop).visibility = if (first) View.INVISIBLE else View.VISIBLE
        line.findViewById<View>(R.id.hopLineBottom).visibility = if (last) View.INVISIBLE else View.VISIBLE
        val answered = hop.ip.isNotEmpty()
        val target = hop.end == Hop.End.TARGET
        line.findViewById<TextView>(R.id.hopNumber).apply {
            text = hop.number.toString()
            setBackgroundResource(
                when {
                    !answered -> R.drawable.bg_z9_hop_silent
                    target -> R.drawable.bg_z9_hop_last
                    step != null -> R.drawable.bg_z9_hop_slow
                    else -> R.drawable.bg_z9_hop
                }
            )
            setTextColor(activity.getColor(if (!answered) R.color.z9_text_muted else if (target) R.color.z9_on_accent else R.color.z9_text))
        }
        line.findViewById<TextView>(R.id.hopName).apply {
            text = if (answered) hop.name.ifEmpty { hop.ip } else activity.getString(R.string.trace_no_answer)
            setTextColor(activity.getColor(if (answered) R.color.z9_text else R.color.z9_text_muted))
        }
        line.findViewById<TextView>(R.id.hopAddress).apply {
            text = hop.ip
            showIf(answered && hop.name.isNotEmpty())
        }
        val time = hop.ms
        line.findViewById<View>(R.id.hopTimes).visibility = if (time == null) View.INVISIBLE else View.VISIBLE
        if (time == null) return
        line.findViewById<TextView>(R.id.hopMs).text = activity.getString(R.string.trace_ms, ms(time))
        line.findViewById<TextView>(R.id.hopStep).text = step?.let { activity.getString(R.string.trace_step, ms(it)) }.orEmpty()
        line.findViewById<MeterView>(R.id.hopMeter).show(time / slowest, activity.getColor(if (step != null) R.color.z9_warn else R.color.z9_accent))
    }
}
