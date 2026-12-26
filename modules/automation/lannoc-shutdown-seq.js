/* Z9 Control Center — The settings card Graceful Shutdown Sequencer. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;

  let _sdPoll = 0;
  let _editing = null;  // the saved sequence that is open in the form
  let _draft = [];      // its steps, or those of a new one that are written out

  const FIELDS = { method: "ssh", label: "", host: "", webhookUrl: "", user: "root", keyId: "", command: "sudo shutdown -h now", delaySec: 0 };

  // What the form shows goes back into the draft. A step only shows the fields of its method; the others stay as they were.
  function readDraft(card) {
    card.querySelectorAll("[data-sd-field]").forEach((el) => {
      const [i, name] = el.dataset.sdField.split(".");
      if (_draft[i]) _draft[i][name] = name === "delaySec" ? Math.max(0, Math.min(600, Number(el.value) || 0)) : el.value.trim();
    });
  }

  function drawDraft(card, keys) {
    const box = card.querySelector("#v45-sd-steps-box");
    const field = (i, name, more) => `id="v45-sd-st${i}-${name}" data-sd-field="${i}.${name}" value="${esc(_draft[i][name])}" ${more}`;
    const say = (key, english) => { const text = esc(t(key, english)); return `placeholder="${text}" title="${text}" aria-label="${text}"`; };
    box.style.display = _draft.length ? "flex" : "none";
    box.innerHTML = _draft.map((st, i) => `
      <div style="display:flex;flex-wrap:wrap;gap:5px;align-items:center;padding:5px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span class="badge">#${i + 1}</span>
        <select id="v45-sd-st${i}-method" data-sd-field="${i}.method" style="width:92px"><option value="ssh">SSH</option><option value="webhook" ${st.method === "webhook" ? "selected" : ""}>Webhook</option></select>
        <input type="text" ${field(i, "label", say("v259ColName", "Name"))} style="width:110px" />
        ${st.method === "webhook" ? `<input type="text" ${field(i, "webhookUrl", 'placeholder="https://hook.example/shutdown" aria-label="URL"')} style="flex:1;min-width:180px" />` : `
        <input type="text" ${field(i, "host", say("v75Ip", "IP address"))} style="width:125px" />
        <input type="text" ${field(i, "user", say("v41CfgUser", "User"))} style="width:76px" />
        <select id="v45-sd-st${i}-keyId" data-sd-field="${i}.keyId" style="max-width:130px"><option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>${keys.map((k) => `<option value="${esc(k.id)}" ${k.id === st.keyId ? "selected" : ""}>${esc(k.name || k.id)}</option>`).join("")}</select>
        <input type="text" ${field(i, "command", say("v45SdCmd", "Command"))} style="flex:1;min-width:150px" />`}
        <label style="display:inline-flex;align-items:center;gap:3px;font-size:11px">${esc(t("v45SdWaitSec", "Wait (s)"))} <input type="number" min="0" max="600" ${field(i, "delaySec", "")} style="width:58px" /></label>
        <button type="button" class="btn xs" data-sd-move="${i},-1" ${i ? "" : "disabled"}>↑</button>
        <button type="button" class="btn xs" data-sd-move="${i},1" ${i < _draft.length - 1 ? "" : "disabled"}>↓</button>
        <button type="button" class="btn xs danger" data-sd-move="${i},0">✕</button>
      </div>`).join("");
    box.querySelectorAll('select[id$="-method"]').forEach((el) => el.addEventListener("change", () => { readDraft(card); drawDraft(card, keys); }));
    box.querySelectorAll("[data-sd-move]").forEach((b) => b.addEventListener("click", () => {
      const [i, by] = b.dataset.sdMove.split(",").map(Number);
      readDraft(card);
      const [step] = _draft.splice(i, 1);
      if (by) _draft.splice(i + by, 0, step);
      drawDraft(card, keys);
    }));
  }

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
            <div class="hint" style="font-size:11px">${(s.steps || []).map((x) => esc(`${x.delaySec ? `+${x.delaySec} s ` : ""}${x.method === "webhook" ? `${x.label} (webhook)` : `${x.user}@${x.host}`}`)).join(" → ")}</div>
            ${upsLine(s)}
          </div>
          <div style="display:flex;gap:5px">
            <button type="button" class="btn xs v45-sd-edit" data-id="${esc(s.id)}">✎ ${esc(t("v45SdEditBtn", "Edit"))}</button>
            <button type="button" class="btn xs v45-sd-dry" data-id="${esc(s.id)}">🧪 ${esc(t("v45DryRunBtn", "Dry-Run"))}</button>
            <button type="button" class="btn xs danger v45-sd-live" data-id="${esc(s.id)}" data-name="${esc(s.name)}" ${s.running ? "disabled" : ""}>⏻</button>
            <button type="button" class="btn xs danger v45-sd-del" data-id="${esc(s.id)}" data-name="${esc(s.name)}">✕</button>
          </div>
        </div>
        ${lastRun(s)}
      </div>`).join("");

    if (keep === true) readDraft(card);
    else { _editing = null; _draft = []; }
    const typed = keep === true ? [...card.querySelectorAll("input, select")].map((el) => [el.id, el.type === "checkbox" ? "checked" : "value", el.type === "checkbox" ? el.checked : el.value]) : [];
    const focused = card.contains(document.activeElement) ? document.activeElement.id : "";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔋 ${esc(t("v45ShutdownTitle", "Graceful Shutdown Sequencer (UPS Playbook)"))}</h2>
      </div>
      <p class="hint">${esc(t("v45ShutdownHint", "Order dependency power-off steps (e.g. Proxmox VMs → TrueNAS → Core Switches) for UPS low-battery events. Test safely with Dry-Run before executing live."))}</p>
      ${_editing ? `<div class="hint" style="margin-bottom:6px;font-size:11.5px;color:var(--accent,#38bdf8)">✎ ${esc(t("v45SdEditing", "Editing"))}: ${esc(_editing.name)}</div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-sd-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:150px" />
        <input id="v45-sd-hosts" type="text" placeholder="192.168.0.10, 192.168.0.20" style="flex:1.5;min-width:190px" />
        <input id="v45-sd-user" type="text" value="root" title="${esc(t("v41CfgUser", "User"))}" aria-label="${esc(t("v41CfgUser", "User"))}" style="width:90px" />
        <select id="v45-sd-key" class="btn xs"><option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>${keys.map((k) => `<option value="${esc(k.id)}">${esc(k.name || k.id)}</option>`).join("")}</select>
      </div>
      <div id="v45-sd-steps-box" style="display:none;flex-direction:column;gap:5px;margin-bottom:6px"></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap;align-items:center">
        <label class="chk" style="margin:0"><input type="checkbox" id="v45-sd-auto" /> <span>${esc(t("v45SdAuto", "Start by itself when the UPS is on battery and at or below"))}</span></label>
        <input id="v45-sd-pct" type="number" min="5" max="90" value="20" style="width:62px" aria-label="UPS %" /> %
        <input id="v45-sd-ups" type="text" placeholder="${esc(t("v45SdUpsHost", "IP address of the UPS server (NUT)"))}" style="flex:1;min-width:190px" />
        <button type="button" class="btn xs" id="v45-sd-step-add">${esc(t("v45SdAddStep", "+ Step"))}</button>
        ${_editing ? `<button type="button" class="btn xs" id="v45-sd-cancel">${esc(t("v45SdCancel", "Cancel"))}</button>` : ""}
        <button type="button" class="btn xs primary" id="v45-sd-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v45ShutdownEmpty", "No graceful shutdown playbooks saved yet."))}</div>`}</div>
      <pre id="v45-sd-out" class="hint" style="margin-top:6px;white-space:pre-wrap;font-size:11px"></pre>
    `;
    drawDraft(card, keys);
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
    // The hosts of the quick field as steps after the ones that are written out.
    const takeHosts = () => {
      readDraft(card);
      val("#v45-sd-hosts").split(",").map((h) => h.trim()).filter(Boolean).forEach((h) => _draft.push({ ...FIELDS, label: h, host: h,
        user: val("#v45-sd-user") || "root", keyId: val("#v45-sd-key"), delaySec: _draft.length ? 10 : 0 }));
      card.querySelector("#v45-sd-hosts").value = "";
    };
    card.querySelector("#v45-sd-step-add")?.addEventListener("click", () => {
      const before = _draft.length;
      takeHosts();
      if (_draft.length === before) _draft.push({ ...FIELDS, user: val("#v45-sd-user") || "root", keyId: val("#v45-sd-key"), delaySec: before ? 10 : 0 });
      drawDraft(card, keys);
    });
    card.querySelector("#v45-sd-cancel")?.addEventListener("click", () => mountShutdownSeqCard());
    card.querySelectorAll(".v45-sd-edit").forEach((b) => b.addEventListener("click", async () => {
      const seq = data.sequences.find((s) => s.id === b.dataset.id);
      _editing = seq;
      _draft = seq.steps.map((st, i) => ({ ...FIELDS, ...st, was: i }));
      card.querySelector("#v45-sd-steps-box").innerHTML = "";  // the fields there belong to the draft before
      card.querySelector("#v45-sd-name").value = seq.name;
      card.querySelector("#v45-sd-hosts").value = "";
      card.querySelector("#v45-sd-auto").checked = Boolean(seq.autoRun);
      card.querySelector("#v45-sd-pct").value = seq.upsThresholdPct;
      card.querySelector("#v45-sd-ups").value = seq.upsHost || "";
      await mountShutdownSeqCard(true);
      document.getElementById("v45-sd-name")?.focus();
    }));
    card.querySelector("#v45-sd-add")?.addEventListener("click", async () => {
      takeHosts();
      drawDraft(card, keys);
      try {
        await post("/api/v45/shutdown-seqs", {
          id: _editing?.id,
          name: val("#v45-sd-name"),
          autoRun: !!card.querySelector("#v45-sd-auto")?.checked,
          upsHost: val("#v45-sd-ups"),
          upsThresholdPct: Number(val("#v45-sd-pct") || 20),
          steps: _draft,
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
    document.getElementById("tab-settings")?.addEventListener("click", () => mountShutdownSeqCard(true));
    window.addEventListener("lanmap:signed-in", () => mountShutdownSeqCard(true));
    window.addEventListener("lanmap:langchange", () => mountShutdownSeqCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
