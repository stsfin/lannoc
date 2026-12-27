/* Z9 Control Center — The settings card LLDP / CDP Physical Link Discovery. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility, serverText } = window.LanMapCore;

  function mountLldpCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-lldp-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-lldp-card";
      card.dataset.v26Cat = "discovery";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔗 ${esc(t("v39LldpTitle", "LLDP / CDP Physical Link Discovery"))}</h2>
        <button type="button" class="btn xs primary" id="v39-lldp-scan">🔎 ${esc(t("v39LldpScanBtn", "Discover Links"))}</button>
      </div>
      <p class="hint">${esc(t("v39LldpHint", "Walk SNMP LLDP-MIB / CDP neighbor tables on your switches and routers to discover physical switch-to-switch and switch-to-AP links, then review and apply them in 1 click."))}</p>
      <div id="v39-lldp-results" class="hint" style="margin-top:6px"></div>
    `;
    card.querySelector("#v39-lldp-scan")?.addEventListener("click", async () => {
      const out = card.querySelector("#v39-lldp-results");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v39/lldp/discover");
        const links = res.links || [];
        const missing = (res.notOnMap || []).map((m) => `${m.name || m.mac || "?"}${m.port ? ` (${m.port})` : ""}${m.seenBy ? ` ↔ ${m.seenBy}` : ""}`);
        const missingText = missing.length ? serverText("lldpNotOnMap", "Not on the map yet, so no link can be drawn: {list}", { list: missing.join(", ") }) : "";
        if (!links.length) {
          if (missingText) { out.textContent = missingText; return; }
          if (out && res.probedSwitches && !res.answered) {
            out.textContent = `⚠ ${serverText("lldpNoAnswer", "None of the {n} network devices answered over SNMP. Turn SNMP on in them and check the community in Settings.", { n: res.probedSwitches })}`;
            return;
          }
          if (out) out.textContent = `✓ ${t("v39LldpNone", "Probed switches — no new unwired LLDP/CDP links found.")} (${res.answered || 0} / ${res.probedSwitches || 0})`;
          return;
        }
        const rows = links.map((l, idx) => `
          <label class="chk" style="padding:4px 8px;border:1px solid var(--border);border-radius:6px;display:flex;justify-content:space-between">
            <span style="display:inline-flex;align-items:center;gap:8px">
              <input type="checkbox" class="v39-lldp-chk" data-idx="${idx}" ${l.alreadyExists ? "" : "checked"} ${l.alreadyExists ? "disabled" : ""} />
              <span><b>${esc(l.srcLabel)}</b> ${l.srcPort ? `(${esc(l.srcPort)})` : ""} ↔ <b>${esc(l.dstLabel)}</b> ${l.dstPort ? `(${esc(l.dstPort)})` : ""}</span>
            </span>
            <span class="badge ${l.alreadyExists ? "ok" : ""}">${l.alreadyExists ? esc(t("v39LldpOnMap", "On the map")) : esc(l.protocol)}</span>
          </label>
        `).join("");
        out.innerHTML = `
          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:8px">${rows}</div>
          ${missingText ? `<p class="hint">${esc(missingText)}</p>` : ""}
          <button type="button" class="btn xs primary" id="v39-lldp-apply">✅ ${esc(t("v39LldpApplyBtn", "Apply Selected Links"))}</button>
        `;
        const applyBtn = out.querySelector("#v39-lldp-apply");
        const anyTicked = () => { applyBtn.disabled = !out.querySelector(".v39-lldp-chk:checked"); };
        out.querySelectorAll(".v39-lldp-chk").forEach((c) => c.addEventListener("change", anyTicked));
        anyTicked();
        applyBtn.addEventListener("click", async () => {
          const chosen = [];
          out.querySelectorAll(".v39-lldp-chk:checked").forEach((c) => {
            const item = links[Number(c.dataset.idx)];
            if (item) chosen.push(item);
          });
          try {
            const r2 = await fetchJson("/api/v39/lldp/apply", {
              method: "POST",
              headers: authHeaders(),
              body: JSON.stringify({ links: chosen }),
            });
            out.textContent = `✅ ${t("v39LldpAdded", "Links added to the map: {n}").replace("{n}", r2.added)}`;
          } catch (e) { out.textContent = "❌ " + e.message; }
        });
      } catch (e) {
        if (out) out.textContent = "❌ " + e.message;
      }
    });
  }

  function boot() {
    mountLldpCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountLldpCard);
    window.addEventListener("lanmap:langchange", mountLldpCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
