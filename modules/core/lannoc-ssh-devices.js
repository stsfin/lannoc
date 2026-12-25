// Settings card Known SSH Devices: the devices whose SSH host key Z9 remembers, and a button to forget one that was replaced.
(function () {
  "use strict";
  const { esc, fetchJson, adminHeaders } = window.LanMapCore;
  const t = (key, english) => window.LanMapI18n?.t?.(`ui.${key}`, english) ?? english;

  async function render() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-ssh-devices-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-ssh-devices-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      const tls = document.getElementById("settings-v56-tls-card");
      if (tls && tls.parentElement === grid) tls.insertAdjacentElement("afterend", card);
      else grid.appendChild(card);
    }
    const show = (inner) => {
      card.innerHTML = `<div class="settings-card-head"><h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${window.LanMapIcons?.svgIcon?.("key", 16, true) || ""} ${esc(t("sshDevTitle", "Known SSH Devices"))}</h3></div>
        <p class="hint">${esc(t("sshDevHint", "Z9 remembers the SSH key of each device from the first sign-in. If a device later has another key, Z9 does not sign in. Forget a device only when you have replaced or reinstalled it."))}</p>${inner}`;
    };
    const list = (devices) => {
      show(devices.length ? devices.map((d) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:5px 0;border-top:1px solid var(--border)">
          <span style="min-width:0"><b>${esc(d.host)}</b><br><code class="hint" style="font-size:10.5px;word-break:break-all">${esc(d.fingerprint)}</code></span>
          <button type="button" class="btn xs" data-host="${esc(d.host)}">${esc(t("sshDevForget", "Forget"))}</button>
        </div>`).join("") : `<div class="hint">${esc(t("sshDevNone", "No devices yet."))}</div>`);
      card.querySelectorAll("[data-host]").forEach((btn) => btn.addEventListener("click", async () => {
        try {
          list((await fetchJson("/api/ssh/known-devices/forget", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ host: btn.dataset.host }) })).devices);
        } catch (e) {
          btn.insertAdjacentText("beforebegin", e.message);
        }
      }));
    };
    try {
      list((await fetchJson("/api/ssh/known-devices", { headers: adminHeaders() })).devices);
    } catch (e) {
      show(`<div class="hint">${esc(e.message)}</div>`);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(render, 60));
  });
})();