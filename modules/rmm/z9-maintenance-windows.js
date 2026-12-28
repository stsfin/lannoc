/* Z9 Control Center — Maintenance windows: when the alerts of a device or of all devices are muted. The same windows as in the RMM calendar. */
(() => {
  "use strict";

  const { t, esc, press, askDelete } = window.Z9Core;
  const { addBox, boxHead, redText, loadingText, get, post } = window.Z9NocSuite;
  const PATH = "/api/v56/maintenance-windows";

  function scopeText(w) {
    if (w.scope_type === "device") return w.scope_id;
    if (w.scope_type === "all") return t("maintWinScopeAll", "All Endpoints");
    const lbl = { customer: t("maintWinScopeCust", "Customer"), site: t("maintWinScopeSite", "Site"), group: t("maintWinScopeGroup", "Asset Group"), agent: t("maintWinScopeAgent", "Endpoint ID") }[w.scope_type] || w.scope_type;
    return w.scope_id ? `${lbl}: ${w.scope_id}` : lbl;
  }

  function schedText(w) {
    const when = window.Z9I18n.formatTs;
    if (w.recurrence === "once") return `${when(w.start_iso)} → ${when(w.end_iso)}`;
    const rec = { daily: t("maintWinRecDaily", "Daily"), weekly: t("maintWinRecWeekly", "Weekly"), monthly: t("maintWinRecMonthly", "Monthly") }[w.recurrence] || w.recurrence;
    const zone = w.time_zone === "local" ? t("maintWinLocalTime", "local time") : "UTC";
    return `${rec} @ ${w.start_time} ${zone} (${t("commonMinutesShort", "{n} min", { n: Number(w.duration_min) })})`;
  }

  const minutes = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

  // A Date as the value of a datetime-local field: the clock of this computer.
  const localValue = (d) => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

  function draw(box) {
    box.innerHTML = `
      ${boxHead("bell", t("maintWindowsTitle", "Maintenance Windows / Mute Schedules"), t("maintWindowsDesc", "Suppress offline and alert notifications for specific hosts, CIDRs, or all devices during planned reboots or maintenance."))}
      <div class="nocp-row">
        <input type="text" id="nocp-mw-name" maxlength="96" required placeholder="${esc(t("maintNamePh", "Window name (e.g. Nightly Reboot)"))}" />
        <input type="text" id="nocp-mw-target" placeholder="${esc(t("maintTargetPh", "All / IP / CIDR"))}" style="width:130px" />
        <select id="nocp-mw-mode">
          <option value="daily">${esc(t("maintWinRecDaily", "Daily"))}</option>
          <option value="once">${esc(t("maintWinRecOnce", "One-off"))}</option>
        </select>
        <input type="time" id="nocp-mw-start" required />
        <input type="time" id="nocp-mw-end" required />
        <button type="button" class="btn primary xs" id="nocp-mw-add">${esc(t("addBtn", "Add"))}</button>
      </div>
      <div id="nocp-mw-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);
    const mode = q("#nocp-mw-mode"), start = q("#nocp-mw-start"), end = q("#nocp-mw-end");
    mode.onchange = () => {
      const once = mode.value === "once";
      start.type = end.type = once ? "datetime-local" : "time";
      const hour = new Date(Math.ceil(Date.now() / 3600000) * 3600000);
      start.value = once ? localValue(hour) : "02:00";
      end.value = once ? localValue(new Date(hour.getTime() + 3600000)) : "02:30";
    };
    mode.onchange();

    const drawList = (windows) => {
      const el = q("#nocp-mw-list");
      el.innerHTML = windows.length ? `<table class="nocp-table"><tbody>${
        windows.map((w, i) => `<tr><td>${esc(w.name)}</td><td><code>${esc(scopeText(w))}</code></td><td>${esc(schedText(w))}</td><td><button type="button" class="btn xs nocp-mw-del" data-idx="${i}" title="${esc(t("deleteBtn", "Delete"))}">✕</button></td></tr>`).join("")
      }</tbody></table>` : `<span class="hint">${esc(t("noMaintWindows", "No maintenance windows configured."))}</span>`;
      el.querySelectorAll(".nocp-mw-del").forEach((b) => press(b, async () => {
        const w = windows[Number(b.dataset.idx)];
        if (!(await askDelete(w.name))) return;
        await post(`${PATH}/delete`, { id: w.id });
        await load();
      }));
    };
    const load = async () => {
      try { drawList((await get(PATH)).windows || []); } catch (e) { q("#nocp-mw-list").innerHTML = redText(e.message); }
    };
    load();

    press(q("#nocp-mw-add"), async () => {
      if (![q("#nocp-mw-name"), start, end].every((f) => f.reportValidity())) return;
      const target = q("#nocp-mw-target").value.trim();
      const all = !target || target.toLowerCase() === "all";
      const daily = mode.value === "daily";
      await post(`${PATH}/save`, {
        name: q("#nocp-mw-name").value.trim(),
        scope_type: all ? "all" : "device",
        scope_id: all ? "" : target,
        mute_alerts: true,
        show_status_banner: false,
        // Every day by the clock of the server; once at a moment, whatever the clock of the server says.
        ...(daily
          ? { recurrence: "daily", time_zone: "local", start_time: start.value, duration_min: Math.max(5, (minutes(end.value) - minutes(start.value) + 1440) % 1440) }
          : { recurrence: "once", time_zone: "utc", start_iso: new Date(start.value).toISOString(), end_iso: new Date(end.value).toISOString() }),
      });
      q("#nocp-mw-name").value = "";
      await load();
    });
  }

  addBox("maint", 10, draw);
})();
