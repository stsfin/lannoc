/* Z9 Control Center — The settings card for updates of common apps on the endpoints: a rule for each app, the schedule, a preview and a run now. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;

  async function mountAppPatchingCard(fresh) {
    const card = newSettingsCard("settings-v62-apppatch-card", "rmm");
    if (!card) return;
    const title = `${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}`;
    const pol = await loadOrSay(card, title, "/api/v62/app-patching/policy", mountAppPatchingCard, rmmHeaders());
    if (!pol) return;
    const [, day = "Sun", time = "03:00"] = /^(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}:\d{2})$/.exec(String(pol.maintenance_window || "").trim()) || [];
    const dayName = (i) => new Intl.DateTimeFormat(window.LanMapI18n?.getLang?.() || "en", { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + i)));
    const shown = card.querySelector("#v62-ap-out")?.textContent || "";  // the preview stays when the card is drawn again
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("v74ApEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71ApDesc", "Keep common third-party apps up to date on the endpoints, with a rule for each app."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 6px">${esc(t("v74ApPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by Z9 Control Center. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between;${a.rule === "block" ? "opacity:.7" : ""}">
            <span><input type="checkbox" class="v62-ap-cb" id="v62-ap-app-${esc(a.id)}" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span style="display:flex;gap:4px;align-items:center">
              <span class="badge" style="font-size:9.5px">${esc(a.rule === "block" ? t("v74ApNever", "never update") : t("v74ApAuto", "auto-update"))}</span>
            </span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("v56RmmInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("v56RmmInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApWindow", "Maintenance window (server time)"))}
          <select id="v62-ap-day" aria-label="${esc(t("v74ApWindow", "Maintenance window (server time)"))}" ${pol.cadence === "daily" ? "hidden" : ""}>${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => `<option value="${d}" ${d.toLowerCase() === day.toLowerCase() ? "selected" : ""}>${esc(dayName(i))}</option>`).join("")}</select>
          <input id="v62-ap-win" type="time" value="${esc(time.padStart(5, "0"))}" required />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v74ApHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps that are not installed are never added."))}
        ${pol.last_run_at ? `<br>${esc(t("v74ApLast", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("v71ApSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("v74ApPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("v74ApRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `, fresh);

    const $ = (id) => card.querySelector(`#v62-ap-${id}`);
    const showOut = (text) => { $("out").textContent = text; $("out").style.display = text ? "block" : "none"; };
    const showDay = () => { $("day").hidden = $("cad").value === "daily"; };
    if (fresh !== true) showOut(shown);
    showDay();
    $("cad").addEventListener("change", showDay);
    // The preview and the run follow the ticks on the screen, saved or not.
    const ticked = () => Object.fromEntries([...card.querySelectorAll(".v62-ap-cb")].map((cb) => [cb.dataset.aid, cb.checked ? "allow" : "block"]));
    press($("save"), async () => {
      await postJson("/api/v62/app-patching/policy", { enabled: $("en").checked, rules: ticked(), cadence: $("cad").value, maintenance_window: `${$("day").value} ${$("win").value}` });
      toast(t("v74ApSaved", "App patching policy saved."), "ok");
      await mountAppPatchingCard(true);
    });
    press($("dry"), async () => {
      const scripts = (await postJson("/api/v62/app-patching/run", { dry_run: true, rules: ticked() })).scripts || {};
      showOut(["windows", "macos", "linux"].map((k) => `# ${k}\n${scripts[k] || "–"}`).join("\n\n"));
    });
    press($("run"), async () => {
      if (!(await window.LanMapUI.confirm(t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?")))) return;
      const r = await postConfirmed("/api/v62/app-patching/run", { dry_run: false, rules: ticked() }, t("v74ApRunNow", "Update now"));
      if (r) toast(t("v90SchedSent", "Sent to {n} endpoint(s), skipped {s}", { n: r.sent ?? 0, s: r.skipped ?? 0 }), "ok");
    });
  }

  keepCard(mountAppPatchingCard);
})();
