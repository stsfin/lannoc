/* Z9 Control Center — A tab of the window "Deep Control": FileVault, SIP, Gatekeeper, firewall and MDM of the Macs, and their recovery keys. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postConfirmed, press } = window.LanMapCore;
  const { addTab, agentOf } = window.LanMapDeepControl;

  // Not reported is neither on nor off.
  const flag = (name, on, off = "warn") => `<span class="badge ${on === true ? "ok" : on === false ? off : ""}">${esc(name)} ${esc(on === true ? t("v74DcOn", "ON") : on === false ? t("v74DcOff", "OFF") : t("unknown", "Unknown"))}</span>`;

  async function render(box) {
    const post = await fetchJson("/api/v59/macos/posture", { headers: rmmHeaders() });
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.hostname || m.agent_id)}</b> ·
                  ${flag("FileVault:", m.filevault_enabled, "err")}
                  ${flag("SIP:", m.sip_enabled)}
                  ${flag("Gatekeeper:", m.gatekeeper_enabled)}
                  ${flag(t("v74DcFirewall", "Firewall:"), m.firewall_enabled)}
                  ${m.mdm_enrolled && m.mdm_vendor ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor)}</span>` : flag("MDM:", m.mdm_enrolled, "")}
                </div>
                ${m.has_escrow_key ? `<button type="button" class="btn xs" data-fv-rev="${esc(m.agent_id)}">${esc(t("v74DcRevealPrk", "Reveal PRK ({hint})").replace("{hint}", m.key_hint ?? ""))}</button>` : ""}
              </div>
            `).join("") || `<div class="hint">${esc(t("dcNoMacs", "No Mac has the agent yet."))}</div>`}
          </div>
    `;
    box.querySelectorAll("[data-fv-rev]").forEach((b) => press(b, async () => {
      const r = await postConfirmed("/api/v59/macos/filevault/reveal", { agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }, "FileVault");
      if (r) window.LanMapUI.alert(`FileVault PRK (${agentOf(r.agent_id)?.hostname || r.agent_id}):\n${r.recovery_key}`);
    }));
  }

  addTab("macos", () => "macOS FileVault", render);
})();
