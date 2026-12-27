/* Z9 Control Center — The settings card that starts, stops and restarts Docker containers and machines of Proxmox. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, postJson, serverText, redrawCard, say, setPlaceholder } = window.LanMapCore;

  function mountQuickActionsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    if (document.getElementById("settings-v37-quick-actions-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v37-quick-actions-card";
    card.dataset.v26Cat = "automation";
    grid.appendChild(card);
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>⚡ ${esc(t("v37QaTitle", "Docker & Proxmox VE Quick-Actions"))}</h2>
      </div>
      <p class="hint">${esc(t("v37QaHint", "Start, stop, or restart Docker containers (local socket or TCP :2375) and Proxmox VE QEMU VMs / LXC containers directly from Z9 Control Center (Admin / Engineer only)."))}</p>
      <div class="v24-row">
        <select id="v37-qa-target" style="width:140px">
          <option value="docker">🐳 Docker</option>
          <option value="proxmox">🖥️ Proxmox VE</option>
        </select>
        <input id="v37-qa-a" type="text" placeholder="${esc(t("qaPhContainer", "Container name or ID"))}" style="flex:1;min-width:150px" />
        <input id="v37-qa-b" type="text" placeholder="${esc(t("qaPhHost", "Docker address (optional), host:port"))}" style="flex:1;min-width:140px" />
        <select id="v37-qa-vt" style="width:95px;display:none">
          <option value="qemu">QEMU</option>
          <option value="lxc">LXC</option>
        </select>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <button type="button" class="btn xs" data-qa="start">▶ ${esc(t("v37QaStart", "Start"))}</button>
        <button type="button" class="btn xs" data-qa="restart">🔄 ${esc(t("v37QaRestart", "Restart / Reboot"))}</button>
        <button type="button" class="btn xs danger" data-qa="stop">⏹ ${esc(t("v37QaStop", "Stop"))}</button>
      </div>
      <div class="hint" id="v37-qa-msg" style="margin-top:6px"></div>
      <div id="v37-pve" style="display:none;margin-top:10px;padding-top:8px;border-top:1px solid var(--border)">
        <b style="font-size:12px">${esc(t("pveConn", "Connection to Proxmox"))}</b>
        <p class="hint">${esc(t("pveHint", "The address and an API token that may start and stop machines (VM.PowerMgmt). Flows and automation rules use the same connection."))}</p>
        <div class="v24-row">
          <input id="v37-pve-host" type="text" placeholder="pve.example.com:8006" style="flex:1;min-width:140px" />
          <input id="v37-pve-tid" type="text" placeholder="root@pam!z9" autocomplete="off" style="flex:1;min-width:120px" />
          <input id="v37-pve-sec" type="password" autocomplete="new-password" style="flex:1;min-width:140px" />
          <label class="checkbox-row" style="margin:0;font-size:12px"><input id="v37-pve-tls" type="checkbox" checked /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
          <button type="button" class="btn xs primary" id="v37-pve-save" disabled>${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
    `;
    const tgt = card.querySelector("#v37-qa-target");
    const vt = card.querySelector("#v37-qa-vt");
    const ph = setPlaceholder;
    const fillPve = (c) => {
      card.querySelector("#v37-pve-host").value = c.host ? `${c.host}:${c.port}` : "";
      card.querySelector("#v37-pve-tid").value = c.tokenId || "";
      card.querySelector("#v37-pve-tls").checked = c.verifyTls;
      const sec = card.querySelector("#v37-pve-sec");
      sec.value = "";
      card.querySelector("#v37-pve-save").disabled = false;
      ph(sec, c.hasSecret ? t("savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : t("tokenSecretPh", "API Token Secret"));
    };
    tgt?.addEventListener("change", async () => {
      const pve = tgt.value === "proxmox";
      if (vt) vt.style.display = pve ? "" : "none";
      card.querySelector("#v37-pve").style.display = pve ? "" : "none";
      ph(card.querySelector("#v37-qa-a"), pve ? t("qaPhNode", "Proxmox node") : t("qaPhContainer", "Container name or ID"));
      ph(card.querySelector("#v37-qa-b"), pve ? t("qaPhVmid", "Number of the VM or container") : t("qaPhHost", "Docker address (optional), host:port"));
      if (!pve) return;
      say("v37-qa-msg", "");
      try { fillPve((await fetchJson("/api/v37/proxmox/config", { headers: authHeaders() })).config); } catch (e) { say("v37-qa-msg", "❌ " + trMsg(e.message)); }
    });
    card.querySelector("#v37-pve-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v37-qa-msg");
      try {
        const r = await postJson("/api/v37/proxmox/config", {
          host: card.querySelector("#v37-pve-host").value, tokenId: card.querySelector("#v37-pve-tid").value, tokenSecret: card.querySelector("#v37-pve-sec").value,
          verifyTls: card.querySelector("#v37-pve-tls").checked,
        });
        fillPve(r.config);
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
    card.querySelectorAll("[data-qa]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const msg = card.querySelector("#v37-qa-msg");
        const target = tgt?.value || "docker";
        const a = card.querySelector("#v37-qa-a")?.value?.trim() || "";
        const b = card.querySelector("#v37-qa-b")?.value?.trim() || "";
        let action = btn.dataset.qa;
        const kind = action;
        if (target === "proxmox") action = { restart: "reboot", stop: "shutdown" }[action] || action;  // "stop" would cut its power
        if (kind !== "start" && a) {  // without a name the server refuses
          const name = target === "proxmox" ? `${a} / ${b}` : a;
          const ask = kind === "stop" ? ["askStop", "Stop {name}?"] : ["askRestart", "Restart {name}?"];
          if (!(await window.LanMapUI.confirm(serverText(ask[0], ask[1], { name }), { danger: true, confirmText: btn.textContent.trim() }))) return;
        }
        if (msg) msg.textContent = t("v24Loading", "Loading…");
        try {
          const body = target === "docker"
            ? { target: "docker", container: a, host: b, action }
            : { target: "proxmox", node: a, vmid: b, vmtype: vt?.value || "qemu", action };
          const res = await postJson("/api/v37/quick-action", body);
          if (msg) msg.textContent = `✅ ${target === "proxmox" ? `${a} / ${b}` : a}: ${btn.textContent.trim()}${res.upid ? " · " + res.upid : ""}`;
        } catch (e) {
          if (msg) msg.textContent = "❌ " + trMsg(e.message);
        }
      });
    });
  }

  function boot() {
    mountQuickActionsCard();
    window.addEventListener("lanmap:signed-in", () => {
      const target = document.getElementById("v37-qa-target");
      if (target?.value === "proxmox") target.dispatchEvent(new Event("change"));  // its settings could not be loaded before
    });
    window.addEventListener("lanmap:langchange", () => redrawCard("settings-v37-quick-actions-card", mountQuickActionsCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
