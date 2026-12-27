/* Z9 Control Center — The card that looks for old encryption in HTTPS and SSH, on Audit. */
(() => {
  "use strict";

  const { t, esc, fetchJson, statsCard } = window.LanMapCore;

  function mountCryptoAuditCard(again) {
    if (document.getElementById("v49-crypto-audit-card") && !again) return;
    const card = statsCard("audit-grid", "v49-crypto-audit-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔐 ${esc(t("v49CryptoTitle", "SSL/TLS & SSH Weak-Cipher Scanner"))}</h3>
        <button type="button" class="btn xs primary" id="v49-cr-scan">🔍 ${esc(t("v49CryptoScanBtn", "Scan Now"))}</button>
      </div>
      <div id="v49-cr-body" class="hint" style="font-size:11.5px">${esc(t("v49CryptoHint", "Inspect HTTPS & SSH endpoints for TLS 1.0/1.1, weak ciphers, and deprecated ssh-rsa / KEX algorithms."))}</div>
    `;
    const runScan = async () => {
      const body = card.querySelector("#v49-cr-body");
      body.textContent = t("v79SvcScanning", "Scanning…");
      try {
        const d = await fetchJson("/api/v49/crypto-audit");
        const gCol = !d.checkedCount ? "var(--muted)" : d.weakCount === 0 ? "var(--green)" : "var(--amber)";
        const rows = (d.findings || []).map((f) => `
          <div style="display:flex;justify-content:space-between;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11px">
            <span><b>${esc(f.host)}</b> <span class="badge">${esc(f.proto)}</span> <span class="hint">${esc(f.version)}</span></span>
            <span style="color:${f.ok ? "var(--green)" : "var(--red)"};font-weight:700">${esc(f.grade)} ${f.issues?.length ? `· ${esc(f.issues.join(" · "))}` : "✓"}</span>
          </div>
        `).join("");
        body.innerHTML = `
          <div style="margin-bottom:6px"><span class="badge" style="color:${gCol};border-color:${gCol};font-weight:700">${esc(t("v83ScGrade", "Grade"))} ${esc(d.grade || "—")}</span> <span class="hint">${d.checkedCount} ${esc(t("v271Endpoints", "endpoints"))} · ${d.weakCount} ${esc(t("v49CryptoWeak", "weak"))}</span></div>
          <div style="max-height:170px;overflow:auto">${rows || `<div class="hint">${esc(t("v49CryptoNone", "No TLS or SSH service on the map answered."))}</div>`}</div>
        `;
      } catch (e) { body.textContent = `⚠ ${e.message}`; }
    };
    card.querySelector("#v49-cr-scan")?.addEventListener("click", runScan);
  }

  function boot() {
    mountCryptoAuditCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => mountCryptoAuditCard());
    window.addEventListener("lanmap:langchange", () => mountCryptoAuditCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
