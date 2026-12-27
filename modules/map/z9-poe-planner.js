/* Z9 Control Center — The card that adds up what the devices on a PoE switch draw, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, statsCard, loadCard, drawCard, askDelete, cardFail } = window.LanMapCore;

  async function mountPoeCard(fresh) {
    const card = statsCard("stats-grid", "v46-poe-card");
    if (!card) return;
    let d = { switches: [] };
    d = await loadCard(card, "/api/v46/poe-planner", d);
    if (!d) return;
    const swHtml = (d.switches || []).map((sw) => {
      const devs = (sw.devices || []).map((pd) => `<span class="badge">${esc(pd.name)} (${pd.watts}W) <a href="#" class="v46-poe-ddel" data-sw="${esc(sw.id)}" data-dev="${esc(pd.id)}" data-name="${esc(pd.name)}" style="color:inherit;text-decoration:none;margin-left:3px">×</a></span>`).join(" ");
      return `<div style="padding:8px;border:1px solid ${sw.warning ? "rgba(239,68,68,.55)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <b>⚡ ${esc(sw.name)}</b>
          <span><b>${sw.usedWatts}W / ${sw.budgetWatts}W</b> (${sw.utilizationPct}%) ${sw.warning ? "⚠️" : ""}
            <button type="button" class="btn xs danger v46-poe-sdel" data-sw="${esc(sw.id)}" data-name="${esc(sw.name)}" style="margin-left:4px">✕</button>
          </span>
        </div>
        <div style="height:6px;background:var(--surface,#0b1120);border-radius:99px;overflow:hidden;margin:5px 0"><div style="height:100%;width:${Math.min(100, sw.utilizationPct)}%;background:${sw.warning ? "#ef4444" : "#22c55e"}"></div></div>
        <div style="display:flex;gap:4px;flex-wrap:wrap;margin-bottom:5px">${devs || `<span class="hint">${esc(t("v47NoPoeLoads", "No PoE loads added"))}</span>`}</div>
        <div class="v24-row" style="gap:4px">
          <input class="v46-poe-dname" data-sw="${esc(sw.id)}" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1" />
          <select class="btn xs v46-poe-dcls" data-sw="${esc(sw.id)}"><option value="802.3af">802.3af (15.4W)</option><option value="802.3at">802.3at (30W)</option><option value="802.3bt-60">802.3bt (60W)</option><option value="802.3bt-90">802.3bt (90W)</option></select>
          <button type="button" class="btn xs primary v46-poe-dadd" data-sw="${esc(sw.id)}">＋</button>
        </div>
      </div>`;
    }).join("");
    drawCard(card, `
      <div class="settings-card-head"><h3>⚡ ${esc(t("v46PoeTitle", "PoE Budget Planner"))}</h3></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-poe-name" type="text" placeholder="Core-PoE-SW1" style="flex:1.2;min-width:130px" />
        <input id="v46-poe-watts" type="number" min="1" placeholder="PoE W" style="width:80px" />
        <button type="button" class="btn xs primary" id="v46-poe-add">＋ ${esc(t("v46AddSwitchBtn", "Add Switch"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">${swHtml || `<div class="hint">${esc(t("v46PoeEmpty", "Add a PoE switch above to plan its 802.3af/at/bt power draw."))}</div>`}</div>
    `, fresh);
    card.querySelector("#v46-poe-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/poe-planner", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ name: card.querySelector("#v46-poe-name")?.value?.trim(), budgetWatts: card.querySelector("#v46-poe-watts")?.value || null }),
        });
        mountPoeCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-poe-dadd").forEach((b) => b.addEventListener("click", async () => {
      const sw = b.dataset.sw;
      const cls = card.querySelector(`.v46-poe-dcls[data-sw="${sw}"]`)?.value || "802.3at";
      const nm = card.querySelector(`.v46-poe-dname[data-sw="${sw}"]`)?.value?.trim() || cls;
      try { await fetchOk("/api/v46/poe-planner", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: "add_device", switchId: sw, name: nm, poeClass: cls }) }); mountPoeCard(true); } catch (e) { cardFail(card, e); }
    }));
    card.querySelectorAll(".v46-poe-ddel").forEach((a) => a.addEventListener("click", async (e) => {
      e.preventDefault();
      if (!(await askDelete(a.dataset.name))) return;
      try { await fetchOk("/api/v46/poe-planner", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: "del_device", switchId: a.dataset.sw, deviceId: a.dataset.dev }) }); mountPoeCard(); } catch (e) { cardFail(card, e); }
    }));
    card.querySelectorAll(".v46-poe-sdel").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/poe-planner", { method: "POST", headers: authHeaders(), body: JSON.stringify({ action: "del_switch", switchId: b.dataset.sw }) }); mountPoeCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountPoeCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountPoeCard);
    window.addEventListener("lanmap:signed-in", mountPoeCard);
    window.addEventListener("lanmap:langchange", mountPoeCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
