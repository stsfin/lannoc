package fi.z9.companion.ui

import android.app.NotificationManager
import android.app.TimePickerDialog
import android.content.Intent
import android.graphics.Color
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import fi.z9.companion.ActionReceiver
import fi.z9.companion.AlertStore
import fi.z9.companion.ApprovalConfirmActivity
import fi.z9.companion.CompanionService
import fi.z9.companion.R
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Controls the Alerts tab: off-call mute toggle, active hours schedule, inbox rendering, ack & approval actions. */
class AlertsTabController(
    private val activity: AppCompatActivity,
    private val tabAlerts: Button,
) {
    private val alertList: LinearLayout = activity.findViewById(R.id.alertList)
    private val txtAlertsEmpty: TextView = activity.findViewById(R.id.txtAlertsEmpty)
    private val btnToggleMute: Button = activity.findViewById(R.id.btnToggleMute)
    private val btnActiveHours: Button = activity.findViewById(R.id.btnActiveHours)

    fun bind() {
        btnToggleMute.setOnClickListener {
            val next = !AlertStore.isAlertsMuted(activity)
            AlertStore.setAlertsMuted(activity, next)
            CompanionService.startOrReload(activity)
            render()
        }
        btnActiveHours.setOnClickListener { showActiveHoursDialog() }

        activity.findViewById<Button>(R.id.btnAckAll).setOnClickListener {
            val nm = activity.getSystemService(NotificationManager::class.java)
            AlertStore.list(activity).filter { it.kind == "alert" && !it.acknowledged && it.notifId != 0 }
                .forEach { nm.cancel(it.notifId) }
            AlertStore.acknowledgeAll(activity)
            render()
        }

        activity.findViewById<Button>(R.id.btnClearAcked).setOnClickListener {
            AlertStore.clearAcknowledged(activity)
            render()
        }
    }

    private fun showActiveHoursDialog() {
        var startStr = AlertStore.getActiveStart(activity)
        var endStr = AlertStore.getActiveEnd(activity)
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 32, 48, 16)
        }
        val chk = CheckBox(activity).apply {
            text = "Only send push alerts during active hours"
            isChecked = AlertStore.isScheduleEnabled(activity)
            setTextColor(activity.getColor(R.color.z9_text))
        }
        val btnStart = Button(activity).apply {
            text = "Start: $startStr"
            isAllCaps = false
            setTextColor(activity.getColor(R.color.z9_accent))
            setBackgroundResource(R.drawable.bg_z9_btn_secondary)
            setOnClickListener {
                val p = startStr.split(":")
                TimePickerDialog(
                    activity,
                    { _, h, m ->
                        startStr = "%02d:%02d".format(h, m)
                        text = "Start: $startStr"
                    },
                    p.getOrNull(0)?.toIntOrNull() ?: 8,
                    p.getOrNull(1)?.toIntOrNull() ?: 0,
                    true
                ).show()
            }
        }
        val btnEnd = Button(activity).apply {
            text = "End: $endStr"
            isAllCaps = false
            setTextColor(activity.getColor(R.color.z9_accent))
            setBackgroundResource(R.drawable.bg_z9_btn_secondary)
            setOnClickListener {
                val p = endStr.split(":")
                TimePickerDialog(
                    activity,
                    { _, h, m ->
                        endStr = "%02d:%02d".format(h, m)
                        text = "End: $endStr"
                    },
                    p.getOrNull(0)?.toIntOrNull() ?: 18,
                    p.getOrNull(1)?.toIntOrNull() ?: 0,
                    true
                ).show()
            }
        }
        val hint = TextView(activity).apply {
            text = "Alerts outside active hours are still saved in the Alerts tab silently. Your own step-up confirmations and sign-in approvals always notify."
            setTextColor(activity.getColor(R.color.z9_text_muted))
            textSize = 12f
            setPadding(0, 20, 0, 0)
        }
        box.addView(chk)
        box.addView(View(activity).apply { layoutParams = LinearLayout.LayoutParams(1, 20) })
        box.addView(btnStart)
        box.addView(View(activity).apply { layoutParams = LinearLayout.LayoutParams(1, 14) })
        box.addView(btnEnd)
        box.addView(hint)

        AlertDialog.Builder(activity)
            .setTitle("Active Alert Hours")
            .setView(box)
            .setPositiveButton("Save") { _, _ ->
                AlertStore.setActiveSchedule(activity, chk.isChecked, startStr, endStr)
                CompanionService.startOrReload(activity)
                render()
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    fun render() {
        val muted = AlertStore.isAlertsMuted(activity)
        val schedOn = AlertStore.isScheduleEnabled(activity)
        btnToggleMute.text = if (muted) "Push: MUTED (Off-Call)" else "Push Alerts: ON"
        btnToggleMute.setTextColor(Color.parseColor(if (muted) "#FBBF24" else "#10B981"))
        btnActiveHours.text = if (schedOn) "${AlertStore.getActiveStart(activity)}–${AlertStore.getActiveEnd(activity)}" else "Hours: Always"
        btnActiveHours.setTextColor(Color.parseColor(if (schedOn) "#22D3EE" else "#94A3B8"))

        val items = AlertStore.list(activity)
        val unacked = items.count { !it.acknowledged && !it.expired }
        tabAlerts.text = if (unacked > 0) "Alerts ($unacked)" else "Alerts"

        alertList.removeAllViews()
        if (items.isEmpty()) {
            txtAlertsEmpty.visibility = View.VISIBLE
            return
        }
        txtAlertsEmpty.visibility = View.GONE

        val fmt = SimpleDateFormat("dd.MM HH:mm:ss", Locale.getDefault())
        val inflater = LayoutInflater.from(activity)
        for (a in items) {
            val card = inflater.inflate(R.layout.item_alert, alertList, false)
            card.alpha = if (a.acknowledged || a.expired) 0.62f else 1.0f
            card.findViewById<TextView>(R.id.alertInstance).text = a.instanceName
            card.findViewById<TextView>(R.id.alertTime).text = fmt.format(Date(a.ts))
            card.findViewById<TextView>(R.id.alertTitle).text = a.title
            card.findViewById<TextView>(R.id.alertBody).text = a.body

            val stateView = card.findViewById<TextView>(R.id.alertState)
            val actionsRow = card.findViewById<LinearLayout>(R.id.alertActions)
            actionsRow.removeAllViews()

            val isApproval = (a.kind == "flow_approval" || a.kind == "step_up" || a.kind == "sign_in") && a.approvalId.isNotBlank()
            when {
                a.decision == "approved" -> {
                    stateView.text = "APPROVED"
                    stateView.setTextColor(Color.parseColor("#10B981"))
                    actionsRow.visibility = View.GONE
                }
                a.decision == "denied" -> {
                    stateView.text = "DECLINED"
                    stateView.setTextColor(Color.parseColor("#F87171"))
                    actionsRow.visibility = View.GONE
                }
                a.acknowledged -> {
                    stateView.text = "ACKED"
                    stateView.setTextColor(activity.getColor(R.color.z9_text_muted))
                    actionsRow.visibility = View.GONE
                }
                a.expired -> {
                    stateView.text = "EXPIRED"
                    stateView.setTextColor(activity.getColor(R.color.z9_text_muted))
                    actionsRow.visibility = View.GONE
                }
                isApproval -> {
                    stateView.text = when (a.kind) {
                        "sign_in" -> "SIGN IN"
                        "step_up" -> "CONFIRM"
                        else -> "APPROVAL"
                    }
                    stateView.setTextColor(Color.parseColor("#FBBF24"))
                    actionsRow.visibility = View.VISIBLE

                    val btnApprove = Button(activity).apply {
                        text = activity.getString(R.string.approve)
                        isAllCaps = false
                        setTextColor(Color.parseColor("#F8FAFC"))
                        setBackgroundResource(R.drawable.bg_z9_btn_primary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            activity.startActivity(
                                Intent(activity, ApprovalConfirmActivity::class.java).apply {
                                    putExtra("instanceId", a.instanceId)
                                    putExtra("instanceName", a.instanceName)
                                    putExtra("kind", a.kind)
                                    putExtra("approvalId", a.approvalId)
                                    putExtra("title", a.title)
                                    putExtra("body", a.body)
                                    putExtra("notifId", a.notifId)
                                    if (a.options.isNotEmpty()) putStringArrayListExtra("options", ArrayList(a.options))
                                }
                            )
                        }
                    }
                    val btnDeny = Button(activity).apply {
                        text = activity.getString(R.string.decline)
                        isAllCaps = false
                        setTextColor(Color.parseColor("#FCA5A5"))
                        setBackgroundResource(R.drawable.bg_z9_btn_danger)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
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
                    }
                    actionsRow.addView(btnApprove)
                    actionsRow.addView(View(activity).apply { layoutParams = LinearLayout.LayoutParams(16, 1) })
                    actionsRow.addView(btnDeny)
                    val btnDismiss = Button(activity).apply {
                        text = "Dismiss"
                        isAllCaps = false
                        setTextColor(activity.getColor(R.color.z9_text_muted))
                        setBackgroundResource(R.drawable.bg_z9_btn_secondary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            if (a.notifId != 0) activity.getSystemService(NotificationManager::class.java).cancel(a.notifId)
                            AlertStore.acknowledge(activity, a.id)
                            render()
                        }
                    }
                    actionsRow.addView(View(activity).apply { layoutParams = LinearLayout.LayoutParams(16, 1) })
                    actionsRow.addView(btnDismiss)
                }
                else -> {
                    stateView.text = if (a.severity == "critical") "CRITICAL" else "NEW"
                    stateView.setTextColor(Color.parseColor(if (a.severity == "critical") "#F87171" else "#22D3EE"))
                    actionsRow.visibility = View.VISIBLE

                    val btnAck = Button(activity).apply {
                        text = "Acknowledge"
                        isAllCaps = false
                        setTextColor(activity.getColor(R.color.z9_text))
                        setBackgroundResource(R.drawable.bg_z9_btn_secondary)
                        textSize = 12f
                        setPadding(28, 8, 28, 8)
                        setOnClickListener {
                            if (a.notifId != 0) activity.getSystemService(NotificationManager::class.java).cancel(a.notifId)
                            AlertStore.acknowledge(activity, a.id)
                            render()
                        }
                    }
                    actionsRow.addView(btnAck)
                }
            }
            alertList.addView(card)
        }
    }
}
