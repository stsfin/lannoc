/* Z9 Control Center — Firewall Rule & VLAN Matrix on Audit: notes compared against live rules from OPNsense, pfSense, UniFi, and MikroTik. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;
  let _viewMode = "notes"; // "notes" | "live" | "diff"

  async function mountFwMatrixCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v45-fw-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-fw-matrix-card";
      grid.appendChild(card);
    }
    let data = { vlans: [], rules: [], warnings: [], liveRules: [], liveSources: [], configuredFirewalls: [] };
    data = await loadCard(card, "/api/v45/fw-matrix", data);
    if (!data) return;
    const vlans = data.vlans || [];
    const rules = data.rules || [];
    const liveRules = data.liveRules || [];
    const comp = data.comparison || null;
    const fwDevs = data.configuredFirewalls || [];
    const activeRules = _viewMode === "live" ? liveRules : rules;
    const ruleMap = new Map();
    activeRules.forEach((r) => {
      const k = `${r.srcVlan}|||${r.dstVlan}`;
      if (!ruleMap.has(k)) ruleMap.set(k, r);
    });

    const actName = (a) => (a === "allow" ? t("v45FwAllow", "Allow") : (a === "limited" ? t("v45FwLimited", "Limited") : t("v56RmmUpdBlockBtn", "Block")));
    const headerCells = vlans.map((v) => `<th style="padding:5px;border:1px solid var(--border);font-size:11px">${esc(v)}</th>`).join("");
    const matrixRows = vlans.map((src) => {
      const cells = vlans.map((dst) => {
        if (src === dst) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;color:var(--muted);font-size:11px">—</td>`;
        const r = ruleMap.get(`${src}|||${dst}`) || ruleMap.get(`ANY|||${dst}`) || ruleMap.get(`${src}|||ANY`) || ruleMap.get("ANY|||ANY");
        if (!r) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;color:var(--muted)">·</td>`;
        const col = r.action === "allow" ? "rgba(34,197,94,.22);color:var(--green)" : (r.action === "limited" ? "rgba(245,158,11,.22);color:var(--amber)" : "rgba(239,68,68,.20);color:var(--red)");
        return `<td title="${esc(r.ports || "")} ${esc(r.note || "")}" style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;font-weight:700;background:${col}">${esc(actName(r.action))}${r.ports && r.ports !== "ANY" && r.ports !== "ALL" ? `<div style="font-weight:400;font-size:9.5px">${esc(r.ports)}</div>` : ""}</td>`;
      }).join("");
      return `<tr><th style="padding:5px;border:1px solid var(--border);text-align:left;font-size:11px">${esc(src)}</th>${cells}</tr>`;
    }).join("");

    const warnHtml = (data.warnings || []).length
      ? `<div style="margin-bottom:8px;padding:7px 10px;border:1px solid #ef4444;border-radius:8px;background:rgba(239,68,68,.12);color:var(--red);font-size:11.5px">⚠️ ${(data.warnings || []).map((w) => esc(t("v45FwWarn", "Risky rule: {src} → {dst}", w))).join(" · ")}</div>`
      : "";

    let compHtml = "";
    if (comp && comp.summary) {
      const s = comp.summary;
      const misRows = (comp.mismatches || []).map((m) =>
        `<div style="padding:4px 7px;border:1px solid rgba(239,68,68,.45);border-radius:6px;background:rgba(239,68,68,.10);font-size:11.5px">⚠️ <b>${esc(m.srcVlan)} → ${esc(m.dstVlan)}</b>: ${esc(t("v45FwNotesLbl", "Notes"))} = <b>${esc(actName(m.noteAction))}</b>, ${esc(m.device || "Firewall")} = <b>${esc(actName(m.liveAction))}</b> ${esc(m.livePorts || "")}</div>`
      ).join("");
      const missRows = (comp.missingLive || []).map((m) =>
        `<div style="padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">ℹ️ <b>${esc(m.srcVlan)} → ${esc(m.dstVlan)}</b> (${esc(actName(m.noteAction))}) — ${esc(t("v45FwMissingLive", "In your notes, not found on firewall"))}</div>`
      ).join("");
      const undocRows = (comp.undocumentedLive || []).slice(0, 30).map((m) =>
        `<div style="padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">➕ <b>${esc(m.srcVlan)} → ${esc(m.dstVlan)}</b> (${esc(actName(m.liveAction))} ${esc(m.livePorts || "")}) · <span class="hint">${esc(m.device || "")} — ${esc(t("v45FwUndocLive", "On firewall, not in your notes"))}</span></div>`
      ).join("");
      compHtml = `
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
          <span class="badge" style="background:rgba(34,197,94,.2);color:var(--green)">✓ ${esc(t("v45FwMatched", "Matches"))}: ${s.matches || 0}</span>
          <span class="badge" style="${(s.mismatches || 0) > 0 ? "background:rgba(239,68,68,.22);color:var(--red)" : ""}">✕ ${esc(t("v45FwMismatches", "Mismatches"))}: ${s.mismatches || 0}</span>
          <span class="badge">${esc(t("v45FwMissingCnt", "Missing on firewall"))}: ${s.missingLive || 0}</span>
          <span class="badge">${esc(t("v45FwUndocCnt", "Undocumented on firewall"))}: ${s.undocumentedLive || 0}</span>
        </div>
        ${_viewMode === "diff" ? `<div style="display:flex;flex-direction:column;gap:4px;max-height:220px;overflow:auto;margin-bottom:8px">${misRows}${missRows}${undocRows || (!misRows && !missRows ? `<div class="hint">${esc(t("v45FwAllMatch", "Live firewall rules match your notes."))}</div>` : "")}</div>` : (misRows ? `<div style="display:flex;flex-direction:column;gap:4px;margin-bottom:8px">${misRows}</div>` : "")}`;
    }

    const ruleList = (_viewMode === "live" ? liveRules : rules).map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(r.srcVlan)}</b> → <b>${esc(r.dstVlan)}</b> · <span class="badge">${esc(actName(r.action))}</span> ${esc(r.ports || "")} <span class="hint">${esc(r.device ? `[${r.device}] ` : "")}${esc(r.note || "")}</span></span>
        ${_viewMode === "notes" ? `<button type="button" class="btn xs danger v45-fw-del" data-id="${esc(r.id)}" data-name="${esc(`${r.srcVlan} → ${r.dstVlan}`)}">✕</button>` : ""}
      </div>`).join("");

    const modeBtn = (id, label) => `<button type="button" class="btn xs ${_viewMode === id ? "primary" : ""}" data-v45-mode="${id}">${esc(label)}</button>`;
    const subtitle = data.liveSyncedAt
      ? `${t("v45FwSyncedDesc", "Compares your VLAN notes against live rules read from OPNsense, pfSense, UniFi, and MikroTik.")} (${new Date(data.liveSyncedAt).toLocaleString()})`
      : t("v45FwSyncedDesc", "Compares your VLAN notes against live rules read from OPNsense, pfSense, UniFi, and MikroTik.");

    card.innerHTML = `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:6px">
        <h3>🧱 ${esc(t("v45FwMatrixTitle", "Firewall Rule & VLAN Matrix"))}</h3>
        <div style="display:flex;gap:4px;flex-wrap:wrap;align-items:center">
          ${modeBtn("notes", t("v45FwNotesLbl", "Notes"))}
          ${modeBtn("live", `${t("v45FwLiveLbl", "Live Firewall")} (${liveRules.length})`)}
          ${comp ? modeBtn("diff", t("v45FwDiffLbl", "Compare")) : ""}
          <button type="button" class="btn xs primary" id="v45-fw-sync" ${fwDevs.length ? "" : `title="${esc(t("v45FwNoDevices", "No enabled OPNsense, pfSense, UniFi, or MikroTik RouterOS devices are configured in Settings → Hardware."))}"`}>🔄 ${esc(t("v45FwSyncBtn", "Read from Firewall"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 6px">${esc(subtitle)}</p>
      ${warnHtml}
      ${compHtml}
      ${_viewMode !== "diff" && vlans.length ? `<div style="overflow:auto;margin-bottom:8px">
        <table style="width:100%;border-collapse:collapse"><thead><tr><th style="padding:5px;border:1px solid var(--border);font-size:10.5px;color:var(--muted)">SRC ↓ / DST →</th>${headerCells}</tr></thead><tbody>${matrixRows}</tbody></table>
      </div>` : ""}
      ${_viewMode === "notes" ? `<div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-fw-src" type="text" placeholder="SRC VLAN / ANY" style="flex:1;min-width:110px" />
        <input id="v45-fw-dst" type="text" placeholder="DST VLAN / ANY" style="flex:1;min-width:110px" />
        <select id="v45-fw-act" class="btn xs">${["allow", "limited", "block"].map((a) => `<option value="${a}">${esc(actName(a))}</option>`).join("")}</select>
        <input id="v45-fw-ports" type="text" placeholder="TCP 443 / ANY" style="width:110px" />
        <button type="button" class="btn xs primary" id="v45-fw-add">＋</button>
      </div>` : ""}
      ${_viewMode !== "diff" ? `<div style="display:flex;flex-direction:column;gap:4px;max-height:160px;overflow:auto">${ruleList || `<div class="hint">${esc(t("v45FwEmpty", "No rules between VLANs noted yet. Add one above."))}</div>`}</div>` : ""}
      <div id="v45-fw-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-fw-msg");
    card.querySelectorAll("[data-v45-mode]").forEach((b) => b.addEventListener("click", () => { _viewMode = b.dataset.v45Mode; mountFwMatrixCard(); }));
    card.querySelector("#v45-fw-sync")?.addEventListener("click", async () => {
      if (msg) msg.textContent = "⏳ …";
      try {
        const res = await fetchOk("/api/v45/fw-matrix/sync", { method: "POST", headers: authHeaders(), body: "{}" });
        if (!res.ok) throw new Error(res.error || "Sync failed");
        _viewMode = "diff";
        mountFwMatrixCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelector("#v45-fw-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchOk("/api/v45/fw-matrix", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            srcVlan: card.querySelector("#v45-fw-src")?.value?.trim(),
            dstVlan: card.querySelector("#v45-fw-dst")?.value?.trim(),
            action: card.querySelector("#v45-fw-act")?.value,
            ports: card.querySelector("#v45-fw-ports")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountFwMatrixCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelectorAll(".v45-fw-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v45/fw-matrix/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFwMatrixCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    }));
  }

  function boot() {
    mountFwMatrixCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountFwMatrixCard);
    window.addEventListener("lanmap:signed-in", mountFwMatrixCard);
    window.addEventListener("lanmap:langchange", mountFwMatrixCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
