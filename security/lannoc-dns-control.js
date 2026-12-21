/**
 * Z9 Control Center — Domain & DNS Zone Management (DNSControl) + ACME DNS-01 Certificates.
 * Toggleable via the `dns_zones` module flag (Settings -> Customization & Modules).
 */
(function () {
  "use strict";

  const C = window.LanMapCore || {};
  const esc = (s) => (C.escHtml ? C.escHtml(s) : String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const t = (k, fb) => {
    try { return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; } catch (_) { return fb; }
  };
  const tf = (k, fb, vars) => {
    let s = String(t(k, fb) || fb);
    for (const [vk, vv] of Object.entries(vars || {})) s = s.replaceAll(`{${vk}}`, String(vv));
    return s;
  };
  const toast = (m, kind) => {
    if (typeof window.showToast === "function") window.showToast(m, kind || "ok");
    else if (C.showToast) C.showToast(m, kind || "ok");
  };
  const hdrs = (extra) => {
    const h = { "Content-Type": "application/json", ...(extra || {}) };
    try {
      const p = window.getAdminPin ? window.getAdminPin() : "";
      if (p) h["X-LanMap-Pin"] = p;
      const tk = localStorage.getItem("lanmap_auth_token_v1") || "";
      if (tk) h["X-LanMap-Token"] = tk;
      const stp = (typeof window.getRmmStepUpToken === "function" && window.getRmmStepUpToken()) || "";
      if (stp) h["X-LanMap-StepUp-Token"] = stp;
    } catch (_) {}
    return h;
  };
  const api = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      const err = new Error(d.error || `HTTP ${r.status}`);
      err.stepUpRequired = Boolean(d.step_up_required);
      throw err;
    }
    return d;
  };

  let _tab = "zones";
  let _selectedZone = "";
  let _draftRecords = [];
  let _lastOutput = "";
  let _showCfg = false;
  let _provType = "CLOUDFLAREAPI";

  function mountDnsControlCard() {
    const host = document.getElementById("settings-panel") || document.getElementById("settings-content");
    if (!host || host.querySelector("#dns-control-card")) return;

    const card = document.createElement("div");
    card.id = "dns-control-card";
    card.className = "card settings-card";
    card.dataset.settingsCat = "security";
    card.style.marginTop = "12px";
    host.appendChild(card);
    if (typeof window._refreshSettingsHub === "function") window._refreshSettingsHub();

    const render = async () => {
      try {
        const modRes = await api("/api/v56/modules", { headers: hdrs() }).catch(() => null);
        if (modRes && modRes.modules && modRes.modules.dns_zones === false) {
          card.style.display = "none";
          return;
        }
        card.style.display = "";
      } catch (_) {}

      let st = { binaries: {}, provider_catalog: {}, providers: [], zones: [], acme_certs: [], dnsconfig_js: "", record_types: ["A", "AAAA", "CNAME", "TXT", "MX", "SRV", "CAA"], run_history: [] };
      try {
        st = await api("/api/v87/dns/state", { headers: hdrs() });
      } catch (_) {}

      const dcBin = (st.binaries && st.binaries.dnscontrol) || {};
      const legoBin = (st.binaries && st.binaries.lego) || {};
      const catalog = st.provider_catalog || {};
      const providers = st.providers || [];
      const zones = st.zones || [];
      const certs = st.acme_certs || [];

      if (_selectedZone && !zones.find((z) => z.domain === _selectedZone)) {
        _selectedZone = "";
      }
      if (!_selectedZone && zones.length) {
        _selectedZone = zones[0].domain;
        _draftRecords = JSON.parse(JSON.stringify(zones[0].records || []));
      }

      const tabBtn = (id, label) =>
        `<button type="button" class="btn xs ${_tab === id ? "primary" : ""}" data-dc-tab="${id}">${esc(label)}</button>`;

      const binBadge = (name, info) =>
        `<span class="badge ${info.installed ? "ok" : "warn"}" title="${esc(info.path || info.version || "")}">${esc(name)}: ${esc(info.installed ? (info.version || t("v87BinReady", "Ready")) : t("v87BinMissing", "Not installed"))}</span>`;

      let body = "";

      if (_tab === "zones") {
        const provOpts = providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.type)})</option>`).join("");
        const curZone = zones.find((z) => z.domain === _selectedZone) || null;
        const recTypes = st.record_types || ["A", "AAAA", "CNAME", "TXT", "MX", "SRV", "CAA"];

        const zonePills = zones.map((z) =>
          `<button type="button" class="btn xs ${z.domain === _selectedZone ? "primary" : ""}" data-dc-zone="${esc(z.domain)}">${esc(z.domain)} (${(z.records || []).length})</button>`
        ).join("");

        const recRows = (_draftRecords || []).map((r, idx) => `
          <div style="display:grid;grid-template-columns:82px 1fr 1.6fr 72px 72px auto;gap:6px;align-items:center;margin-bottom:5px">
            <select data-rec-idx="${idx}" data-rec-k="type" style="font-size:12px">${recTypes.map((rt) => `<option value="${rt}" ${r.type === rt ? "selected" : ""}>${rt}</option>`).join("")}</select>
            <input type="text" data-rec-idx="${idx}" data-rec-k="name" value="${esc(r.name || "@")}" placeholder="@ / www" style="font-size:12px" />
            <input type="text" data-rec-idx="${idx}" data-rec-k="value" value="${esc(r.value || "")}" placeholder="192.0.2.10" style="font-size:12px" />
            <input type="number" data-rec-idx="${idx}" data-rec-k="ttl" value="${Number(r.ttl || 300)}" min="30" max="86400" title="TTL" style="font-size:12px" />
            <input type="number" data-rec-idx="${idx}" data-rec-k="priority" value="${r.priority != null ? Number(r.priority) : ""}" placeholder="Prio" title="MX/SRV priority" style="font-size:12px" />
            <button type="button" class="btn xs danger" data-rec-del="${idx}" title="Remove">✕</button>
          </div>
        `).join("");

        body = `
          ${providers.length === 0 ? `<div class="hint" style="margin-bottom:8px">${esc(t("v87NoProviders", "No DNS providers configured yet. Add one under DNS Providers first."))}</div>` : ""}
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
            <input type="text" id="dc-new-domain" placeholder="${esc(t("v87DomainPh", "Domain (e.g. example.com)"))}" value="${esc(curZone ? curZone.domain : "")}" style="flex:1;min-width:180px" />
            <select id="dc-new-prov" style="min-width:150px">${provOpts}</select>
            <button type="button" class="btn xs" id="dc-import-zone" ${providers.length ? "" : "disabled"}>${esc(t("v87ImportZone", "Import Zone"))}</button>
            <button type="button" class="btn xs primary" id="dc-save-zone" ${providers.length ? "" : "disabled"}>${esc(t("v87AddZone", "Save Zone"))}</button>
            ${curZone ? `<button type="button" class="btn xs danger" id="dc-del-zone">✕</button>` : ""}
          </div>
          ${zonePills ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${zonePills}</div>` : ""}
          <div style="margin-bottom:8px">
            ${recRows}
            <button type="button" class="btn xs" id="dc-add-rec">${esc(t("v87AddRecord", "+ Record"))}</button>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px">
            <button type="button" class="btn xs" id="dc-preview">${esc(t("v87PreviewDiff", "Preview Diff"))}</button>
            <button type="button" class="btn xs primary" id="dc-push">${esc(t("v87PushChanges", "Push Changes"))}</button>
            <button type="button" class="btn xs" id="dc-toggle-cfg">${esc(t("v87ShowConfig", "Show generated dnsconfig.js"))}</button>
          </div>
          ${_lastOutput ? `<pre style="margin-top:8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);font-size:11.5px;max-height:220px;overflow:auto;white-space:pre-wrap">${esc(_lastOutput)}</pre>` : ""}
          ${_showCfg ? `<pre style="margin-top:8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);font-size:11.5px;max-height:220px;overflow:auto">${esc(st.dnsconfig_js || "")}</pre>` : ""}
        `;
      } else if (_tab === "providers") {
        const typeOpts = Object.entries(catalog).map(([k, v]) => `<option value="${esc(k)}" ${k === _provType ? "selected" : ""}>${esc(v.label || k)}</option>`).join("");
        const fields = (catalog[_provType] && catalog[_provType].fields) || [];
        const fieldInputs = fields.map((f) => `
          <div style="display:flex;flex-direction:column;gap:2px">
            <label class="hint" style="font-size:11px">${esc(f.label)}</label>
            <input type="${f.secret ? "password" : "text"}" data-dc-cred="${esc(f.key)}" placeholder="${f.secret ? "********" : ""}" style="font-size:12px" />
          </div>
        `).join("");

        const provRows = providers.map((p) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div>
              <strong>${esc(p.name)}</strong> <span class="badge">${esc(p.type)}</span>
              <span class="hint" style="margin-left:6px">id: <code>${esc(p.id)}</code>${p.lego_code ? ` · lego: <code>${esc(p.lego_code)}</code>` : ""}</span>
            </div>
            <button type="button" class="btn xs danger" data-dc-del-prov="${esc(p.id)}">✕</button>
          </div>
        `).join("");

        body = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:8px">
            <input type="text" id="dc-prov-id" placeholder="${esc(t("v87ProviderId", "Provider ID (e.g. cloudflare_main)"))}" />
            <input type="text" id="dc-prov-name" placeholder="${esc(t("v87ProviderName", "Display name"))}" />
            <select id="dc-prov-type">${typeOpts}</select>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin-bottom:8px">
            ${fieldInputs}
          </div>
          <button type="button" class="btn xs primary" id="dc-save-prov">${esc(t("v87AddProvider", "Save Provider"))}</button>
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:10px">${provRows}</div>
        `;
      } else {
        const provOpts = providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.lego_code || p.type)})</option>`).join("");
        const certRows = certs.map((c) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px;flex-wrap:wrap">
            <div>
              <strong>${esc((c.domains || []).join(", "))}</strong>
              <span class="badge ${c.last_status === "issued" ? "ok" : (c.last_status === "failed" ? "bad" : "")}" style="margin-left:6px">${esc(c.last_status || "pending")}</span>
              ${c.staging ? `<span class="badge warn" style="margin-left:4px">staging</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(c.provider_id)} · ${esc(c.email)} · ${esc(c.deploy_target || "export_only")}</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-acme-dry="${esc(c.id)}">${esc(t("v87AcmeDryRun", "Dry-Run"))}</button>
              <button type="button" class="btn xs primary" data-acme-renew="${esc(c.id)}">${esc(t("v87AcmeRenew", "Issue / Renew Now"))}</button>
              <button type="button" class="btn xs danger" data-acme-del="${esc(c.id)}">✕</button>
            </div>
          </div>
        `).join("");

        body = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;margin-bottom:8px">
            <input type="text" id="dc-acme-domains" placeholder="${esc(t("v87AcmeDomainsPh", "Domains (e.g. z9.example.com, *.internal.example.com)"))}" />
            <input type="email" id="dc-acme-email" placeholder="${esc(t("v87AcmeEmailPh", "Let's Encrypt contact email"))}" />
            <select id="dc-acme-prov">${provOpts}</select>
          </div>
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
            <label class="chk"><input type="checkbox" id="dc-acme-staging" checked /><span>${esc(t("v87AcmeStaging", "Staging CA (test mode)"))}</span></label>
            <label class="chk"><input type="checkbox" id="dc-acme-auto" checked /><span>${esc(t("v87AcmeAutoRenew", "Auto-renew"))}</span></label>
            <button type="button" class="btn xs primary" id="dc-acme-save" ${providers.length ? "" : "disabled"}>${esc(t("v87AcmeSave", "Save Certificate"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">${certRows || `<div class="hint">${esc(t("v87NoAcme", "No ACME DNS-01 certificates configured yet."))}</div>`}</div>
          ${_lastOutput ? `<pre style="margin-top:8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);font-size:11.5px;max-height:220px;overflow:auto;white-space:pre-wrap">${esc(_lastOutput)}</pre>` : ""}
        `;
      }

      card.innerHTML = `
        <div class="settings-card-head" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <h3 style="margin:0">${esc(t("v87DnsTitle", "Domain & DNS Zones (DNSControl) + ACME DNS-01"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${binBadge("dnscontrol", dcBin)}
            ${binBadge("lego", legoBin)}
          </div>
        </div>
        <p class="hint" style="margin:4px 0 8px;font-size:12px">${esc(t("v87DnsSub", "Manage DNS records across 40+ providers via upstream DNSControl and reuse the same credentials for zero-port-80 Let's Encrypt ACME DNS-01 certificates."))}</p>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
          ${tabBtn("zones", `${t("v87TabZones", "DNS Zones")} (${zones.length})`)}
          ${tabBtn("providers", `${t("v87TabProviders", "DNS Providers")} (${providers.length})`)}
          ${tabBtn("acme", `${t("v87TabAcme", "ACME DNS-01 Certs")} (${certs.length})`)}
        </div>
        ${body}
      `;

      // Wire tab switches
      card.querySelectorAll("[data-dc-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _tab = btn.dataset.dcTab;
          _lastOutput = "";
          render();
        });
      });

      // Wire Zones tab events
      card.querySelectorAll("[data-dc-zone]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _selectedZone = btn.dataset.dcZone;
          const z = zones.find((x) => x.domain === _selectedZone);
          _draftRecords = JSON.parse(JSON.stringify((z && z.records) || []));
          render();
        });
      });
      card.querySelectorAll("[data-rec-idx]").forEach((el) => {
        el.addEventListener("change", () => {
          const i = Number(el.dataset.recIdx);
          const k = el.dataset.recK;
          if (!_draftRecords[i]) return;
          if (k === "ttl" || k === "priority") _draftRecords[i][k] = el.value === "" ? undefined : Number(el.value);
          else _draftRecords[i][k] = el.value;
        });
      });
      card.querySelectorAll("[data-rec-del]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _draftRecords.splice(Number(btn.dataset.recDel), 1);
          render();
        });
      });
      card.querySelector("#dc-add-rec")?.addEventListener("click", () => {
        _draftRecords.push({ type: "A", name: "@", value: "", ttl: 300 });
        render();
      });
      card.querySelector("#dc-save-zone")?.addEventListener("click", async () => {
        const domain = (card.querySelector("#dc-new-domain")?.value || "").trim();
        const provider_id = card.querySelector("#dc-new-prov")?.value || "";
        try {
          const res = await api("/api/v87/dns/zone/save", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domain, provider_id, records: _draftRecords }),
          });
          _selectedZone = res.zone.domain;
          _draftRecords = JSON.parse(JSON.stringify(res.zone.records || []));
          toast(t("v87ZoneSaved", "DNS zone saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-del-zone")?.addEventListener("click", async () => {
        if (!_selectedZone) return;
        try {
          await api("/api/v87/dns/zone/delete", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domain: _selectedZone }),
          });
          _selectedZone = "";
          _draftRecords = [];
          toast(t("v87ZoneDeleted", "DNS zone removed."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-import-zone")?.addEventListener("click", async () => {
        const domain = (card.querySelector("#dc-new-domain")?.value || "").trim();
        const provider_id = card.querySelector("#dc-new-prov")?.value || "";
        try {
          const res = await api("/api/v87/dns/zone/import", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domain, provider_id }),
          });
          _selectedZone = res.zone.domain;
          _draftRecords = JSON.parse(JSON.stringify(res.zone.records || []));
          toast(tf("v87ZoneImported", "Imported {count} record(s).", { count: res.imported_count || 0 }), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-preview")?.addEventListener("click", async () => {
        try {
          const res = await api("/api/v87/dns/preview", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domain: _selectedZone }),
          });
          _lastOutput = res.output || res.dnsconfig_js || "OK";
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-push")?.addEventListener("click", async () => {
        try {
          const res = await api("/api/v87/dns/push", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domain: _selectedZone }),
          });
          _lastOutput = res.output || "OK";
          render();
        } catch (e) {
          toast(e.stepUpRequired ? t("v87StepUpNeeded", "Step-Up verification required — unlock Step-Up in Settings and retry.") : e.message, "err");
        }
      });
      card.querySelector("#dc-toggle-cfg")?.addEventListener("click", () => {
        _showCfg = !_showCfg;
        render();
      });

      // Wire Providers tab events
      card.querySelector("#dc-prov-type")?.addEventListener("change", (ev) => {
        _provType = ev.target.value;
        render();
      });
      card.querySelector("#dc-save-prov")?.addEventListener("click", async () => {
        const id = (card.querySelector("#dc-prov-id")?.value || "").trim();
        const name = (card.querySelector("#dc-prov-name")?.value || "").trim();
        const creds = {};
        card.querySelectorAll("[data-dc-cred]").forEach((el) => {
          if (el.value) creds[el.dataset.dcCred] = el.value;
        });
        try {
          await api("/api/v87/dns/provider/save", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ id, name, type: _provType, creds }),
          });
          toast(t("v87ProviderSaved", "DNS provider saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-dc-del-prov]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api("/api/v87/dns/provider/delete", {
              method: "POST",
              headers: hdrs(),
              body: JSON.stringify({ id: btn.dataset.dcDelProv }),
            });
            toast(t("v87ProviderDeleted", "DNS provider removed."), "ok");
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });

      // Wire ACME tab events
      card.querySelector("#dc-acme-save")?.addEventListener("click", async () => {
        const domains = (card.querySelector("#dc-acme-domains")?.value || "").trim();
        const email = (card.querySelector("#dc-acme-email")?.value || "").trim();
        const provider_id = card.querySelector("#dc-acme-prov")?.value || "";
        const staging = Boolean(card.querySelector("#dc-acme-staging")?.checked);
        const auto_renew = Boolean(card.querySelector("#dc-acme-auto")?.checked);
        try {
          await api("/api/v87/dns/acme/save", {
            method: "POST",
            headers: hdrs(),
            body: JSON.stringify({ domains, email, provider_id, staging, auto_renew }),
          });
          toast(t("v87AcmeSaved", "ACME certificate profile saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-acme-dry]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const res = await api("/api/v87/dns/acme/renew", {
              method: "POST",
              headers: hdrs(),
              body: JSON.stringify({ id: btn.dataset.acmeDry, dry_run: true }),
            });
            _lastOutput = `Dry-run command:\n${res.command_preview}\nEnv keys: ${(res.env_keys || []).join(", ")}`;
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });
      card.querySelectorAll("[data-acme-renew]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const res = await api("/api/v87/dns/acme/renew", {
              method: "POST",
              headers: hdrs(),
              body: JSON.stringify({ id: btn.dataset.acmeRenew, dry_run: false }),
            });
            _lastOutput = res.output || "OK";
            render();
          } catch (e) {
            toast(e.stepUpRequired ? t("v87StepUpNeeded", "Step-Up verification required — unlock Step-Up in Settings and retry.") : e.message, "err");
          }
        });
      });
      card.querySelectorAll("[data-acme-del]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await api("/api/v87/dns/acme/delete", {
              method: "POST",
              headers: hdrs(),
              body: JSON.stringify({ id: btn.dataset.acmeDel }),
            });
            toast(t("v87AcmeDeleted", "ACME certificate profile removed."), "ok");
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });
    };

    render();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(render, 120));
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(mountDnsControlCard, 350));
  } else {
    setTimeout(mountDnsControlCard, 350);
  }
})();
