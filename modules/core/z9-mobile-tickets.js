/* Z9 Control Center — Mobile page (/mobile): Tickets & Alerts tab (ticket creation, open tickets, alert inbox, browser notifications). */
(() => {
  "use strict";

  const M = window.Z9Mobile;
  const { t, esc, $, setHtml, setTxt, ago, toast, S, openTickets } = M;

  const alertText = (ev) => {
    const say = (key, english) => Object.entries(ev.params || {}).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, String(v)), key ? t(key, english) : english || "");
    return { title: say(ev.titleKey, ev.title), message: say(ev.messageKey, ev.message) };
  };

  const showNewAlerts = async () => {
    const seen = localStorage.getItem("z9_browser_alerts_seen");
    if (S.inbox.length) localStorage.setItem("z9_browser_alerts_seen", S.inbox[0].id);
    if (seen === null || !("Notification" in window) || Notification.permission !== "granted" || !("serviceWorker" in navigator)) return;
    const at = S.inbox.findIndex((ev) => ev.id === seen);
    const reg = await navigator.serviceWorker.getRegistration();
    S.inbox.slice(0, at < 0 ? 5 : at).reverse().forEach((ev) => reg?.showNotification(alertText(ev).title, { body: alertText(ev).message, tag: ev.id, icon: "/svg/z9-logo.svg", data: { url: "/mobile" } }));
  };

  function renderTickets() {
    const open = openTickets();
    setTxt("m-tkt-cnt", open.length);
    const urgent = open.filter((x) => x.sla_breached || x.priority === "critical").length;
    const nc = $("nc-tk");
    if (nc) { nc.textContent = urgent; nc.style.display = urgent ? "inline" : "none"; }
    if (S.ticketsDenied) {
      setHtml("m-tkt-list", `<div class="muted">${esc(S.ticketsDenied)}</div>`);
    } else {
      setHtml("m-tkt-list", open.length ? open.slice(0, 20).map((x) => `
        <div class="row">
          <div class="main"><b>${esc(x.title)}</b><div class="muted">${esc([x.id, x.hostname || x.customer_name, ago(x.created_at)].filter(Boolean).join(" · "))}</div></div>
          <span class="badge ${x.sla_breached || x.priority === "critical" ? "err" : (x.priority === "high" ? "warn" : "")}">${esc(x.sla_breached ? t("mobOverSlaBreached", "SLA breached") : x.priority)}</span>
        </div>`).join("") : `<div class="muted">${esc(t("mobTicketNoTkts", "No open tickets."))}</div>`);
    }
    setHtml("m-push-inbox", S.inbox.length ? S.inbox.slice(0, 8).map((ev) => `<div class="row"><div class="main"><b>${esc(alertText(ev).title)}</b><div class="muted">${esc(alertText(ev).message)}</div></div><span class="muted">${esc(ago(ev.ts))}</span></div>`).join("")
      : `<div class="muted">${esc(t("mobTicketNoAlerts", "No recent alerts."))}</div>`);
  }

  $("m-tkt-submit")?.addEventListener("click", async () => {
    const b = $("m-tkt-submit");
    const subj = $("m-tkt-subj").value.trim();
    if (!subj) { toast(t("mobTicketNeedSubj", "Write what happened first.")); $("m-tkt-subj").focus(); return; }
    const isChange = $("m-tkt-kind").value === "change";
    b.disabled = true;
    try {
      const r = await M.post("/api/v57/tickets/create", {
        title: (isChange ? t("mobKindChg", "Change request") + ": " : "") + subj,
        priority: $("m-tkt-prio").value,
        description: $("m-tkt-desc").value,
        source: "mobile_app",
      });
      $("m-tkt-subj").value = ""; $("m-tkt-desc").value = "";
      toast("✓ " + t("mobTicketTktCreated", "Ticket created") + " " + ((r.ticket && r.ticket.id) || ""));
      M.load();
    } catch (e) { toast("⚠ " + e.message); }
    finally { b.disabled = false; }
  });

  $("m-push-test")?.addEventListener("click", async () => {
    const b = $("m-push-test");
    b.disabled = true;
    try {
      if ("Notification" in window && Notification.permission === "default") await Notification.requestPermission().catch(() => {});
      await M.post("/api/v43/push/test", { title: "Z9 Control Center", message: t("pushMobTestMsg", "Test alert from the mobile view.") });
      toast("✓ " + t("pushMobTestSent", "Test alert sent"));
      M.load();
    } catch (e) { toast("⚠ " + e.message); }
    finally { b.disabled = false; }
  });

  Object.assign(M, { renderTickets, showNewAlerts });
})();
