/* Z9 Control Center — The card with the quarantined devices on Audit: only listed, or also blocked on the router or the Wi-Fi. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, stepUpHeaders, fetchJson, serverText, toast, statsCard, drawCard, askDelete, press } = window.LanMapCore;

  const FIELD = "padding:4px 8px;font-size:11.5px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px";

  async function mountQuarantineCard(fresh) {
    const card = statsCard("audit-grid", "v50-quarantine-card");
    if (!card) return;
    let items = [], problem = "";
    try { items = (await fetchJson("/api/v50/quarantine")).quarantined || []; } catch (e) { problem = e.message; }
    const when = (ts) => window.LanMapI18n?.formatTs?.(ts) || ts || "";
    const at = (e) => `${e.host}${e.kind === "routeros6" ? " (IPv6)" : ""}`;
    const why = (e) => (typeof e === "string" ? e : `${at(e)}: ${e.error_key ? serverText(e.error_key, e.error, e.error_params || {}) : e.error}`);
    const rows = items.map((q) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(q.ip || q.mac)}</b> <span class="badge"${q.blocked ? ` style="color:var(--red)"` : ""}>${esc(q.blocked ? t("v50QuarBlocked", "Blocked") : t("v50QuarListed", "Listed only"))}</span>
          <span class="hint">${esc([q.reason, when(q.createdAt), ...(q.errors || []).map(why)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs v50-q-rel" data-t="${esc(q.ip || q.mac)}" data-blk="${q.blocked ? "1" : ""}">${esc(q.blocked ? t("v50QuarUnblock", "Unblock") : t("v50QuarRelease", "Remove"))}</button>
      </div>
    `).join("");
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("shield", 15)} ${esc(t("v50QuarTitle", "Quarantine list"))} <span class="badge">${items.length}</span></h3>
      </div>
      <p class="hint" style="margin:0 0 6px;font-size:11.5px">${esc(t("v50QuarHint", "Devices to keep an eye on. With the box ticked, Z9 also blocks them on your UniFi controller or MikroTik router and checks that it worked."))}</p>
      <form id="v50-q-form" style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
        <input name="target" id="v50-q-target" type="text" required placeholder="${esc(t("v50QuarTarget", "IP or MAC address"))}" aria-label="${esc(t("v50QuarTarget", "IP or MAC address"))}" style="flex:1;min-width:130px;${FIELD}" />
        <input name="reason" id="v50-q-reason" type="text" maxlength="160" placeholder="${esc(t("v68LogReason", "Reason"))}" aria-label="${esc(t("v68LogReason", "Reason"))}" style="flex:1;min-width:130px;${FIELD}" />
        <label style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px"><input name="enforce" id="v50-q-enforce" type="checkbox" value="1" /> ${esc(t("v50QuarEnforce", "Block on router/Wi-Fi"))}</label>
        <button type="button" class="btn xs" id="v50-q-prev">${esc(t("gitLibPreviewBtn", "Preview"))}</button>
        <button type="submit" class="btn xs primary">＋ ${esc(t("v50QuarAdd", "Add to the list"))}</button>
      </form>
      <div id="v50-q-prev-msg" class="hint" style="margin:0 0 6px;font-size:11.5px"></div>
      <div style="max-height:140px;overflow:auto">${problem ? `<div class="hint">✕ ${esc(problem)}</div>` : (rows || `<div class="hint">${esc(t("v50QuarEmpty", "The list is empty."))}</div>`)}</div>
    `, fresh === true);
    // sensitive: something is blocked or unblocked, so the server wants a fresh confirmation
    const send = async (body, sensitive) => {
      const headers = sensitive ? await stepUpHeaders(t("v50QuarTitle", "Quarantine list"), "/api/v50/quarantine") : authHeaders();
      if (!headers) return;
      const res = await fetchJson("/api/v50/quarantine", { method: "POST", headers, body: JSON.stringify(body) });
      await mountQuarantineCard(!body.release);
      if (body.enforce && !body.release && (!res.blocked || res.errors?.length)) toast(`${res.blocked ? t("v50QuarBlocked", "Blocked") : t("v50QuarListed", "Listed only")}: ${(res.errors || []).map(why).join(" · ") || t("v50QuarNoDevice", "No UniFi controller or MikroTik router in the settings can block this device.")}`, "err");
    };
    const form = card.querySelector("#v50-q-form");
    press(card.querySelector("#v50-q-prev"), async () => {
      if (!form.reportValidity()) return;
      const r = await fetchJson("/api/v50/quarantine/preview", { method: "POST", headers: authHeaders(), body: JSON.stringify({ target: form.elements.target.value }) });
      card.querySelector("#v50-q-prev-msg").textContent = r.plan.length
        ? `🔍 ${t("v50QuarEnforce", "Block on router/Wi-Fi")}: ${r.plan.map((p) => `${p.kind === "unifi" ? "UniFi" : "RouterOS"} ${at(p)} (${p.address})`).join(" · ")}`
        : `ℹ ${t("v50QuarNoDevice", "No UniFi controller or MikroTik router in the settings can block this device.")}`;
    });
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const btn = form.querySelector("[type=submit]");
      if (btn.disabled) return;
      btn.disabled = true;
      const enforce = form.elements.enforce.checked;
      try { await send({ target: form.elements.target.value, reason: form.elements.reason.value, enforce }, enforce); }
      catch (e) { toast(e.message, "err"); }
      finally { btn.disabled = false; }
    });
    card.querySelectorAll(".v50-q-rel").forEach((b) => press(b, async () => {
      const blocked = b.dataset.blk === "1";
      if (blocked || await askDelete(b.dataset.t)) await send({ target: b.dataset.t, release: true, enforce: blocked }, blocked);
    }));
  }

  function boot() {
    mountQuarantineCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountQuarantineCard);
    window.addEventListener("lanmap:signed-in", mountQuarantineCard);
    window.addEventListener("lanmap:langchange", mountQuarantineCard);
  }

  boot();
})();
