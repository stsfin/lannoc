/* Z9 Control Center — The settings card with the self-healing rules. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, ensureCardVisibility, say, askDelete, sendUnlessLocked } = window.LanMapCore;

  let _healRules = null;

  function mountSelfHealCard(again) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-selfheal-card");
    if (card && !again) return;
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-selfheal-card";
      card.dataset.v26Cat = "automation";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🤖 ${esc(t("v40HealTitle", "Self-Healing Automation Rules"))}</h2>
          <span class="badge" id="v40-sh-count"></span>
        </div>
        <button type="button" class="btn xs primary" id="v40-sh-add">＋ ${esc(t("v40HealAddBtn", "Add Rule"))}</button>
      </div>
      <p class="hint">${esc(t("v40HealHint", "Automatically recover offline devices via Ansible Playbook, Semaphore/AWX template, Smart Plug power-cycle, Docker restart, Proxmox VM reboot, or routed alert."))}</p>
      <div class="v24-row">
        <input id="v40-sh-tgt" type="text" placeholder="${esc(t("v40HealTgtPh", "Monitored device (e.g. Fiber ONT)"))}" style="flex:1.1;min-width:150px" />
        <input id="v40-sh-min" type="number" min="1" max="120" value="2" title="${esc(t("v40HealMinutes", "Minutes offline"))}" style="width:66px" />
        <select id="v40-sh-act" style="width:195px">
          ${Object.entries(healActions()).map(([v, label]) => `<option value="${v}">${esc(label)}</option>`).join("")}
        </select>
        <input id="v40-sh-atgt" type="text" placeholder="${esc(t("v40HealActTgtPh", "Playbook.yml / Template ID / Plug / Container"))}" style="flex:1;min-width:150px" />
      </div>
      <div id="v40-sh-list" style="margin-top:8px;display:flex;flex-direction:column;gap:4px"></div>
      <div class="hint" id="v40-sh-msg" style="margin-top:6px"></div>
    `;
    card.querySelector("#v40-sh-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/self-heal", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-sh-tgt")?.value?.trim() || "",
            offlineMin: Number(card.querySelector("#v40-sh-min")?.value || 2),
            action: card.querySelector("#v40-sh-act")?.value || "ansible_playbook",
            actionTarget: card.querySelector("#v40-sh-atgt")?.value?.trim() || "",
          }),
        });
        _healRules = res.rules || [];
        ["tgt", "atgt"].forEach((x) => { card.querySelector(`#v40-sh-${x}`).value = ""; });
        renderHealRules();
      } catch (e) { say("v40-sh-msg", "❌ " + e.message); }
    });
    renderHealRules();
  }

  const healActions = () => ({
    ansible_playbook: t("v41BlkAnsible", "Ansible Playbook"),
    ansible_semaphore: t("v41BlkSemaphore", "Semaphore / AWX"),
    power_cycle: t("v41BlkPlug", "Smart Plug Cycle"),
    docker_restart: t("v41BlkDocker", "Docker Restart"),
    proxmox_reboot: t("v41BlkProxmox", "Proxmox Reboot"),
    alert: t("v41BlkAlert", "Routed Alert"),
  });

  function renderHealRules() {
    const list = document.getElementById("v40-sh-list");
    if (!list || !_healRules) return;
    const active = _healRules.filter((r) => r.enabled).length;
    const count = document.getElementById("v40-sh-count");
    count.className = `badge ${active ? "ok" : ""}`;
    count.textContent = `${active} ${t("v37TotpOn", "Enabled")}`;
    say("v40-sh-msg", "");
    list.innerHTML = _healRules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>${esc(t("v40HealRule", "{device} offline for more than {n} min")).replace("{device}", () => `<b>${esc(r.target)}</b>`).replace("{n}", () => esc(r.offlineMin))} → <code>${esc(healActions()[r.action] || r.action)}</code> ${esc(r.actionTarget || "")}${r.lastRun ? ` <span class="hint">(${esc((window.LanMapI18n?.formatTs?.(r.lastRun) ?? r.lastRun.slice(0, 16).replace("T", " ")))})</span>` : ""}</span>
        <span style="display:flex;gap:4px">
          <button type="button" class="btn xs v40-sh-run" data-id="${esc(r.id)}" title="${esc(t("v56RmmRunNowBtn", "Run Now"))}">▶</button>
          <button type="button" class="btn xs danger v40-sh-del" data-id="${esc(r.id)}">✕</button>
        </span>
      </div>
    `).join("");
    list.querySelectorAll(".v40-sh-run").forEach((b) => {
      b.addEventListener("click", async () => {
        say("v40-sh-msg", t("v24Loading", "Loading…"));
        try {
          const res = await sendUnlessLocked((extra) => postJson("/api/v40/self-heal/run", { id: b.dataset.id, ...extra }, authHeaders()));
          if (!res) return say("v40-sh-msg", "");
          _healRules = res.rules || _healRules;
          renderHealRules();
          say("v40-sh-msg", (res.ok ? "✅ " : "❌ ") + (res.message || ""));
        } catch (e) { say("v40-sh-msg", "❌ " + e.message); }
      });
    });
    list.querySelectorAll(".v40-sh-del").forEach((b) => {
      b.addEventListener("click", async () => {
        if (!(await askDelete(_healRules.find((r) => r.id === b.dataset.id)?.target || ""))) return;
        try {
          const res = await fetchJson("/api/v40/self-heal/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          _healRules = res.rules || [];
          renderHealRules();
        } catch (e) { say("v40-sh-msg", "❌ " + e.message); }
      });
    });
  }

  function loadHealRules() {
    mountSelfHealCard();
    fetchJson("/api/v40/self-heal").then((h) => { _healRules = h.rules || []; renderHealRules(); }).catch((e) => say("v40-sh-msg", "❌ " + e.message));
  }

  function boot() {
    loadHealRules();
    document.getElementById("tab-settings")?.addEventListener("click", loadHealRules);
    window.addEventListener("lanmap:signed-in", loadHealRules);
    window.addEventListener("lanmap:langchange", () => mountSelfHealCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
