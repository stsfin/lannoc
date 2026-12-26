/* Z9 Control Center — The settings card Graceful Shutdown Sequencer. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;

  let _sdPoll = 0;

  // keep: the card is drawn again while somebody may be typing in it
  async function mountShutdownSeqCard(keep) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v45-shutdown-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v45-shutdown-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    const keys = (await fetchOk("/api/v41/ssh-keys").catch(() => ({}))).keys || [];
    const data = await loadCard(card, "/api/v45/shutdown-seqs", { sequences: [] });
    if (!data) return;
    const fmtTs = (ts) => window.LanMapI18n?.formatTs?.(ts, { seconds: true }) ?? String(ts || "").replace("T", " ").slice(0, 19);
    const steps = (list) => (list || []).map((s) => `${s.status === "error" ? "✕" : (s.status === "ok" ? "✓" : "•")} #${s.step} ${s.label}: ${s.detail}`).join("\n");
    const lastRun = (s) => {
      const r = s.lastRun;
      if (!r) return "";
      return `<pre class="hint" style="margin:4px 0 0;white-space:pre-wrap;font-size:11px">${esc(`${s.running ? `⏳ ${t("v40MaintRunning", "running")} · ` : ""}${fmtTs(r.startedAt)}${r.reason === "ups" ? " · UPS" : ""}\n${steps(r.steps)}`)}</pre>`;
    };
    const upsLine = (s) => {
      if (!s.autoRun) return "";
      const u = s.ups || {};
      return `<div class="hint" style="font-size:11px">🔌 ${esc(s.upsHost)} · ${u.error ? `❌ ${esc(trMsg(u.error))}` : esc(u.checkedAt ? `${u.status} ${u.chargePct == null ? "" : `${u.chargePct}%`} · ${fmtTs(u.checkedAt)}` : "—")}</div>`;
    };
    const rows = (data.sequences || []).map((s) => `
      <div style="padding:7px 9px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
          <div style="min-width:0"><b>🔋 ${esc(s.name)}</b> ${s.autoRun ? `<span class="badge">UPS ≤ ${esc(s.upsThresholdPct)}%</span>` : ""}
            <div class="hint" style="font-size:11px">${(s.steps || []).map((x) => esc(x.method === "webhook" ? `${x.label} (webhook)` : `${x.user}@${x.host}`)).join(" → ")}</div>
            ${upsLine(s)}
          </div>
          <div style="display:flex;gap:5px">
            <button type="button" class="btn xs v45-sd-dry" data-id="${esc(s.id)}">🧪 ${esc(t("v45DryRunBtn", "Dry-Run"))}</button>
            <button type="button" class="btn xs danger v45-sd-live" data-id="${esc(s.id)}" data-name="${esc(s.name)}" ${s.running ? "disabled" : ""}>⏻</button>
            <button type="button" class="btn xs danger v45-sd-del" data-id="${esc(s.id)}" data-name="${esc(s.name)}">✕</button>
          </div>
        </div>
        ${lastRun(s)}
      </div>`).join("");

    const typed = keep === true ? [...card.querySelectorAll("input, select")].map((el) => [el.id, el.type === "checkbox" ? "checked" : "value", el.type === "checkbox" ? el.checked : el.value]) : [];
    const focused = card.contains(document.activeElement) ? document.activeElement.id : "";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔋 ${esc(t("v45ShutdownTitle", "Graceful Shutdown Sequencer (UPS Playbook)"))}</h2>
      </div>
      <p class="hint">${esc(t("v45ShutdownHint", "Order dependency power-off steps (e.g. Proxmox VMs → TrueNAS → Core Switches) for UPS low-battery events. Test safely with Dry-Run before executing live."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-sd-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:150px" />
        <input id="v45-sd-hosts" type="text" placeholder="192.168.0.10, 192.168.0.20" style="flex:1.5;min-width:190px" />
        <input id="v45-sd-user" type="text" value="root" title="${esc(t("v41CfgUser", "User"))}" aria-label="${esc(t("v41CfgUser", "User"))}" style="width:90px" />
        <select id="v45-sd-key" class="btn xs"><option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>${keys.map((k) => `<option value="${esc(k.id)}">${esc(k.name || k.id)}</option>`).join("")}</select>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap;align-items:center">
        <label class="chk" style="margin:0"><input type="checkbox" id="v45-sd-auto" /> <span>${esc(t("v45SdAuto", "Start by itself when the UPS is on battery and at or below"))}</span></label>
        <input id="v45-sd-pct" type="number" min="5" max="90" value="20" style="width:62px" aria-label="UPS %" /> %
        <input id="v45-sd-ups" type="text" placeholder="${esc(t("v45SdUpsHost", "IP address of the UPS server (NUT)"))}" style="flex:1;min-width:190px" />
        <button type="button" class="btn xs primary" id="v45-sd-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v45ShutdownEmpty", "No graceful shutdown playbooks saved yet."))}</div>`}</div>
      <pre id="v45-sd-out" class="hint" style="margin-top:6px;white-space:pre-wrap;font-size:11px"></pre>
    `;
    for (const [id, prop, value] of typed) {
      const el = document.getElementById(id);
      if (el) el[prop] = value;
    }
    if (typed.length && focused) document.getElementById(focused)?.focus();
    clearTimeout(_sdPoll);
    if ((data.sequences || []).some((s) => s.running)) _sdPoll = setTimeout(() => mountShutdownSeqCard(true), 2000);

    const out = card.querySelector("#v45-sd-out");
    const post = (url, body) => fetchOk(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
    const oops = (e) => { if (out) out.textContent = "❌ " + e.message; };
    const val = (id) => (card.querySelector(id)?.value || "").trim();
    card.querySelector("#v45-sd-add")?.addEventListener("click", async () => {
      try {
        const hosts = val("#v45-sd-hosts").split(",").map((s) => s.trim()).filter(Boolean);
        await post("/api/v45/shutdown-seqs", {
          name: val("#v45-sd-name"),
          autoRun: !!card.querySelector("#v45-sd-auto")?.checked,
          upsHost: val("#v45-sd-ups"),
          upsThresholdPct: Number(val("#v45-sd-pct") || 20),
          steps: hosts.map((h, i) => ({ label: h, method: "ssh", host: h, user: val("#v45-sd-user") || "root", keyId: val("#v45-sd-key"), delaySec: i === 0 ? 0 : 10, command: "sudo shutdown -h now" })),
        });
        mountShutdownSeqCard();
      } catch (e) { oops(e); }
    });
    card.querySelectorAll(".v45-sd-dry").forEach((b) => b.addEventListener("click", async () => {
      try { const res = await post("/api/v45/shutdown-seqs/run", { id: b.dataset.id, dryRun: true }); if (out) out.textContent = steps(res.steps); } catch (e) { oops(e); }
    }));
    card.querySelectorAll(".v45-sd-live").forEach((b) => b.addEventListener("click", async () => {
      const ask = t("v45SdConfirm", "Run the shutdown sequence \"{name}\" now? Its devices will be switched off.", { name: b.dataset.name });
      if (!(window.LanMapUI?.confirm ? await window.LanMapUI.confirm(ask) : window.confirm(ask))) return;
      try { await post("/api/v45/shutdown-seqs/run", { id: b.dataset.id, dryRun: false }); mountShutdownSeqCard(true); } catch (e) { oops(e); }
    }));
    card.querySelectorAll(".v45-sd-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await post("/api/v45/shutdown-seqs/delete", { id: b.dataset.id }); mountShutdownSeqCard(true); } catch (e) { oops(e); }
    }));
  }

  function boot() {
    mountShutdownSeqCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountShutdownSeqCard);
    window.addEventListener("lanmap:signed-in", mountShutdownSeqCard);
    window.addEventListener("lanmap:langchange", mountShutdownSeqCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
