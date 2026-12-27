/* Z9 Control Center — The card that writes a post-mortem of an outage, on Audit. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, statsCard, onClick, printHtml, saveFile } = window.LanMapCore;

  let _postMortems = [];

  function mountPostMortemCard(again) {
    if (document.getElementById("v49-postmortem-card") && !again) return loadPostMortems();
    const card = statsCard("audit-grid", "v49-postmortem-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📝 ${esc(t("v49PmTitle", "Automated Incident Post-Mortem Generator"))}</h3>
        <button type="button" class="btn xs primary" id="v49-pm-gen">✨ ${esc(t("v49PmGenBtn", "Generate"))}</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input id="v49-pm-title" type="text" placeholder="${esc(t("v49PmTitlePh", "Incident title (e.g. WAN Outage)"))}" style="flex:1;min-width:140px;font-size:11.5px" />
        <input id="v49-pm-node" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="width:110px;font-size:11.5px" />
        <input id="v49-pm-dur" type="number" min="1" value="15" style="width:62px;font-size:11.5px" title="${esc(t("v41CfgDurMin", "Duration (min)"))}" />
        <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" id="v49-pm-ai" /> Ollama AI</label>
      </div>
      <div id="v49-pm-list" style="max-height:150px;overflow:auto"></div>
      <div class="hint" id="v49-pm-msg"></div>
    `;
    onClick(card, "#v49-pm-gen", "#v49-pm-msg", async () => {
      const msg = card.querySelector("#v49-pm-msg");
      msg.textContent = t("v24Loading", "Loading…");
      await postJson("/api/v49/postmortem/generate", {
        title: card.querySelector("#v49-pm-title").value || "Network Outage Post-Mortem",
        nodeId: card.querySelector("#v49-pm-node").value || "",
        durationMin: Number(card.querySelector("#v49-pm-dur").value || 15),
        useOllama: card.querySelector("#v49-pm-ai").checked,
      }, authHeaders());
      msg.textContent = "";
      loadPostMortems();
    });
    loadPostMortems();
  }

  async function loadPostMortems() {
    const box = document.getElementById("v49-pm-list");
    if (!box) return;
    try { _postMortems = (await fetchJson("/api/v49/postmortem/list")).postmortems || []; }
    catch (e) { document.getElementById("v49-pm-msg").textContent = `⚠ ${e.message}`; return; }
    const list = _postMortems;
    box.innerHTML = list.map((pm, idx) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span><b>${esc(pm.title)}</b> <span class="hint">(${esc(pm.device)} · ${pm.durationMin}m · SLA -${pm.slaImpactPct}%)</span></span>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs v49-pm-md" data-idx="${idx}">⬇ MD</button>
          <button type="button" class="btn xs v49-pm-html" data-idx="${idx}">🖨️ PDF</button>
        </div>
      </div>
    `).join("") || `<div class="hint">${esc(t("v49PmEmpty", "Generate a Markdown or printable PDF post-mortem with timeline, blast radius, and SLA impact."))}</div>`;
    box.querySelectorAll(".v49-pm-md").forEach((b) => b.addEventListener("click", () => {
      const pm = list[Number(b.dataset.idx)];
      saveFile(`${pm.id || "postmortem"}.md`, new Blob([pm.markdown || ""], { type: "text/markdown;charset=utf-8" }));
    }));
    box.querySelectorAll(".v49-pm-html").forEach((b) => b.addEventListener("click", () => printHtml(list[Number(b.dataset.idx)].html)));
  }

  function boot() {
    mountPostMortemCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => mountPostMortemCard());
    window.addEventListener("lanmap:signed-in", loadPostMortems);
    window.addEventListener("lanmap:langchange", () => mountPostMortemCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
