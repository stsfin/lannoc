/* Z9 Control Center — The card with your notes about the firewall rules between VLANs on the Audit page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;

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
    let data = { vlans: [], rules: [], warnings: [] };
    data = await loadCard(card, "/api/v45/fw-matrix", data);
    if (!data) return;
    const vlans = data.vlans || [];
    const rules = data.rules || [];
    const ruleMap = new Map();
    rules.forEach((r) => ruleMap.set(`${r.srcVlan}|||${r.dstVlan}`, r));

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
    const ruleList = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(r.srcVlan)}</b> → <b>${esc(r.dstVlan)}</b> · <span class="badge">${esc(actName(r.action))}</span> ${esc(r.ports || "")} <span class="hint">${esc(r.note || "")}</span></span>
        <button type="button" class="btn xs danger v45-fw-del" data-id="${esc(r.id)}" data-name="${esc(`${r.srcVlan} → ${r.dstVlan}`)}">✕</button>
      </div>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧱 ${esc(t("v45FwMatrixTitle", "Firewall Rule & VLAN Matrix"))}</h3>
      </div>
      <p class="hint" style="margin:0 0 6px">${esc(t("v45FwOwn", "These are your own notes. Z9 does not read the rules from the firewall."))}</p>
      ${warnHtml}
      ${vlans.length ? `<div style="overflow:auto;margin-bottom:8px">
        <table style="width:100%;border-collapse:collapse"><thead><tr><th style="padding:5px;border:1px solid var(--border);font-size:10.5px;color:var(--muted)">SRC ↓ / DST →</th>${headerCells}</tr></thead><tbody>${matrixRows}</tbody></table>
      </div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-fw-src" type="text" placeholder="SRC VLAN / ANY" style="flex:1;min-width:110px" />
        <input id="v45-fw-dst" type="text" placeholder="DST VLAN / ANY" style="flex:1;min-width:110px" />
        <select id="v45-fw-act" class="btn xs">${["allow", "limited", "block"].map((a) => `<option value="${a}">${esc(actName(a))}</option>`).join("")}</select>
        <input id="v45-fw-ports" type="text" placeholder="TCP 443 / ANY" style="width:110px" />
        <button type="button" class="btn xs primary" id="v45-fw-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:150px;overflow:auto">${ruleList || `<div class="hint">${esc(t("v45FwEmpty", "No rules between VLANs noted yet. Add one above."))}</div>`}</div>
      <div id="v45-fw-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-fw-msg");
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
