package fi.z9.companion.ui

import android.app.NotificationManager
import android.app.TimePickerDialog
import android.content.Intent
import android.graphics.Rect
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.doOnNextLayout
import fi.z9.companion.ActionReceiver
import fi.z9.companion.AlertStore
import fi.z9.companion.ApprovalConfirmActivity
import fi.z9.companion.CompanionAlert
import fi.z9.companion.CompanionService
import fi.z9.companion.R
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Controls the Alerts tab: what waits for an answer, the alerts, and when they may make a sound. [showCount] puts the number of new ones on the tab. */
class AlertsTabController(private val activity: AppCompatActivity, private val showCount: (Int) -> Unit) {
    private val hours: TextView = activity.findViewById(R.id.txtAlertHours)
    private val approvals: LinearLayout = activity.findViewById(R.id.approvalList)
    private val newCount: TextView = activity.findViewById(R.id.txtAlertsNew)
    private val ackAll: View = activity.findViewById(R.id.btnAckAll)
    private val empty: View = activity.findViewById(R.id.txtAlertsEmpty)
    private val alertList: LinearLayout = activity.findViewById(R.id.alertList)
    private val clearAcked: View = activity.findViewById(R.id.btnClearAcked)

    private val scroll: ScrollView = activity.findViewById(R.id.alertScroll)

    /** The entry whose notification was tapped, its view, and whether the list still has to move there. */
    private var markedId = ""
    private var markedView: View? = null
    private var moveThere = false

    private val main = Handler(Looper.getMainLooper())
    private val countdowns = ArrayList<Pair<TextView, CompanionAlert>>()
    private val tick = object : Runnable {
        override fun run() {
            if (countdowns.any { it.second.expired }) return render()
            for ((view, alert) in countdowns) {
                val left = (alert.expiresAt - System.currentTimeMillis()).coerceAtLeast(0) / 1000
                view.text = activity.getString(R.string.approval_left, left / 60, left % 60)
            }
            if (countdowns.isNotEmpty()) main.postDelayed(this, 1000)
        }
    }

    fun bind() {
        activity.findViewById<View>(R.id.btnActiveHours).setOnClickListener { askHours() }
        ackAll.setOnClickListener {
            AlertStore.list(activity).filter { it.kind == "alert" && !it.acknowledged }.forEach(::cancelNotification)
            AlertStore.acknowledgeAll(activity)
            render()
        }
        clearAcked.setOnClickListener {
            AlertStore.clearAcknowledged(activity)
            render()
        }
    }

    /** Shows this entry of the list at the next [render]. "" marks none. */
    fun mark(id: String) {
        markedId = id
        moveThere = id.isNotEmpty()
    }

    private fun moveToMarked() {
        val view = markedView ?: return
        if (!moveThere || !view.isLaidOut || !scroll.isShown) return
        moveThere = false
        val place = Rect(0, 0, view.width, view.height)
        scroll.offsetDescendantRectToMyCoords(view, place)
        scroll.smoothScrollTo(0, (place.top - activity.dp(12)).coerceAtLeast(0))
    }

    fun unbind() = main.removeCallbacks(tick)

    private fun cancelNotification(a: CompanionAlert) {
        if (a.notifId != 0) activity.getSystemService(NotificationManager::class.java).cancel(a.notifId)
    }

    private fun acknowledge(a: CompanionAlert) {
        cancelNotification(a)
        AlertStore.acknowledge(activity, a.id)
        render()
    }

    private fun askHours() {
        var start = AlertStore.getActiveStart(activity)
        var end = AlertStore.getActiveEnd(activity)
        fun check(textRes: Int, on: Boolean) = CheckBox(activity).apply {
            setText(textRes)
            isChecked = on
        }
        fun time(textRes: Int, now: () -> String, set: (String) -> Unit) = Button(activity).apply {
            text = activity.getString(textRes, now())
            isAllCaps = false
            setTextColor(activity.getColor(R.color.z9_text))
            setBackgroundResource(R.drawable.bg_z9_btn_secondary)
            setOnClickListener {
                val (h, m) = now().split(":").map { it.toInt() }
                TimePickerDialog(activity, { _, hour, minute ->
                    set("%02d:%02d".format(Locale.ROOT, hour, minute))  // the server reads it: never with Arabic digits
                    text = activity.getString(textRes, now())
                }, h, m, true).show()
            }
        }
        val mute = check(R.string.alerts_mute, AlertStore.isAlertsMuted(activity))
        val schedule = check(R.string.alerts_schedule, AlertStore.isScheduleEnabled(activity))
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(activity.dp(20), activity.dp(12), activity.dp(20), 0)
            addView(mute)
            addView(schedule)
            val size = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, activity.dp(46)).apply { topMargin = activity.dp(8) }
            addView(time(R.string.alerts_start, { start }, { start = it }), size)
            addView(time(R.string.alerts_end, { end }, { end = it }), LinearLayout.LayoutParams(size).apply { topMargin = activity.dp(8) })
            addView(TextView(activity).apply {
                setText(R.string.alerts_hours_note)
                setTextColor(activity.getColor(R.color.z9_text_muted))
                textSize = 13f
                setPadding(0, activity.dp(12), 0, 0)
            })
        }
        AlertDialog.Builder(activity)
            .setTitle(R.string.alerts_hours_button)
            .setView(box)
            .setPositiveButton(R.string.save) { _, _ ->
                AlertStore.setAlertsMuted(activity, mute.isChecked)
                AlertStore.setActiveSchedule(activity, schedule.isChecked, start, end)
                CompanionService.startOrReload(activity)
                render()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    fun render() {
        val muted = AlertStore.isAlertsMuted(activity)
        hours.text = when {
            muted -> activity.getString(R.string.alerts_muted)
            AlertStore.isScheduleEnabled(activity) ->
                activity.getString(R.string.alerts_on_hours, AlertStore.getActiveStart(activity), AlertStore.getActiveEnd(activity))
            else -> activity.getString(R.string.alerts_on_always)
        }
        hours.setTextColor(activity.getColor(if (muted) R.color.z9_warn else R.color.z9_text_muted))

        val items = AlertStore.list(activity)
        val waiting = items.filter { it.approvalId.isNotBlank() && it.kind in APPROVALS && it.decision.isEmpty() && !it.acknowledged && !it.expired }
        val rest = items - waiting.toSet()
        val new = rest.count { isNew(it) }
        showCount(new + waiting.size)

        main.removeCallbacks(tick)
        countdowns.clear()
        markedView = null
        approvals.removeAllViews()
        waiting.forEach(::addApproval)
        tick.run()

        newCount.text = if (new > 0) activity.getString(R.string.alerts_new_count, new) else activity.getString(R.string.alerts_none_new)
        newCount.showIf(rest.isNotEmpty())
        ackAll.showIf(new > 0)
        empty.showIf(items.isEmpty())
        clearAcked.showIf(rest.any { it.acknowledged })
        alertList.removeAllViews()
        rest.forEach(::addAlert)
        if (moveThere) markedView?.doOnNextLayout { scroll.post { moveToMarked() } }
    }

    private fun isNew(a: CompanionAlert) = !a.acknowledged && !a.expired && a.decision.isEmpty()

    private fun addAlert(a: CompanionAlert) {
        val line = alertList.addLine(R.layout.item_alert)
        if (a.id == markedId) {
            markedView = line
            line.setBackgroundResource(R.drawable.bg_z9_card_active)
            line.setPadding(activity.dp(14), line.paddingTop, activity.dp(14), line.paddingBottom)
        }
        val (word, colour) = when {
            a.decision == "approved" -> R.string.alert_approved to R.color.z9_ok
            a.decision == "denied" -> R.string.alert_declined to R.color.z9_bad
            a.acknowledged -> R.string.alert_acked to R.color.z9_text_muted
            a.expired -> R.string.alert_expired to R.color.z9_text_muted
            a.severity == "critical" -> R.string.alert_critical to R.color.z9_bad
            else -> R.string.alert_new to R.color.z9_accent
        }
        line.findViewById<TextView>(R.id.alertState).apply {
            setText(word)
            setTextColor(activity.getColor(colour))
        }
        val time = SimpleDateFormat("dd.MM. HH:mm", Locale.getDefault()).format(Date(a.ts))
        line.findViewById<TextView>(R.id.alertTime).text = listOf(a.instanceName, time).joinToString(" · ")
        line.findViewById<TextView>(R.id.alertTitle).text = a.title
        line.findViewById<TextView>(R.id.alertBody).apply {
            text = a.body
            showIf(a.body.isNotBlank())
        }
        line.findViewById<View>(R.id.btnAck).apply {
            showIf(isNew(a))
            setOnClickListener { acknowledge(a) }
        }
    }

    /** Approving always goes through [ApprovalConfirmActivity], which asks for the lock of the phone. */
    private fun addApproval(a: CompanionAlert) {
        val card = approvals.addLine(R.layout.item_approval)
        if (a.id == markedId) markedView = card
        card.findViewById<TextView>(R.id.approvalServer).text = a.instanceName
        card.findViewById<TextView>(R.id.approvalTitle).text = a.title
        val numbers = a.kind == "sign_in" && a.options.isNotEmpty()
        card.findViewById<TextView>(R.id.approvalBody).text =
            listOf(a.body, if (numbers) activity.getString(R.string.approval_number) else "").filter { it.isNotBlank() }.joinToString("\n\n")
        if (a.kind != "flow_approval") countdowns.add(card.findViewById<TextView>(R.id.approvalLeft) to a)

        val row: LinearLayout = card.findViewById(R.id.approvalButtons)
        for (answer in if (numbers) a.options else listOf("")) {
            val button = Button(activity).apply {
                text = answer.ifEmpty { activity.getString(R.string.approve) }
                isAllCaps = false
                textSize = if (numbers) 24f else 16f
                stateListAnimator = null
                setBackgroundResource(if (numbers) R.drawable.bg_z9_btn_secondary else R.drawable.bg_z9_btn_primary)
                setTextColor(activity.getColor(if (numbers) R.color.z9_text else R.color.z9_on_accent))
                setOnClickListener { approve(a, answer) }
            }
            val size = LinearLayout.LayoutParams(0, activity.dp(if (numbers) 60 else 52), 1f)
            if (row.childCount > 0) size.marginStart = activity.dp(10)
            row.addView(button, size)
        }
        card.findViewById<Button>(R.id.btnDecline).apply {
            if (a.kind == "sign_in") setText(R.string.approval_not_me)
            setOnClickListener { decline(a) }
        }
        card.findViewById<View>(R.id.btnDismiss).setOnClickListener { acknowledge(a) }
    }

    private fun approve(a: CompanionAlert, number: String) {
        activity.startActivity(
            Intent(activity, ApprovalConfirmActivity::class.java).apply {
                putExtra("instanceId", a.instanceId)
                putExtra("instanceName", a.instanceName)
                putExtra("kind", a.kind)
                putExtra("approvalId", a.approvalId)
                putExtra("title", a.title)
                putExtra("body", a.body)
                putExtra("notifId", a.notifId)
                putExtra("number", number)
                if (a.options.isNotEmpty()) putStringArrayListExtra("options", ArrayList(a.options))
            }
        )
    }

    private fun decline(a: CompanionAlert) {
        activity.sendBroadcast(
            Intent(activity, ActionReceiver::class.java).apply {
                putExtra("instanceId", a.instanceId)
                putExtra("kind", a.kind)
                putExtra("approvalId", a.approvalId)
                putExtra("decision", "deny")
                putExtra("notifId", a.notifId)
            }
        )
    }

    private companion object {
        val APPROVALS = setOf("flow_approval", "step_up", "sign_in")
    }
}
