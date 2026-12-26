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
    // The shared toast lives on LanMapUI (lannoc-shell.js replaces LanMapCore without a toast).
    const ui = window.LanMapUI;
    if (ui && typeof ui.toast === "function") ui.toast(m, kind || "ok");
    else console.log("[Z9 Control Center]", m);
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
  // Server errors carry error_key + error_params; a param "x" with a sibling "x_key" is itself translated.
  const errText = (d, status) => {
    const fb = d.error || `HTTP ${status}`;
    if (!d.error_key) return fb;
    const params = { ...(d.error_params || {}) };
    for (const k of Object.keys(params)) {
      if (k.endsWith("_key") && params[k]) {
        const base = k.slice(0, -4);
        params[base] = t(params[k], params[base] || "");
      }
    }
    return tf(d.error_key, fb, params);
  };
  const api = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) {
      const err = new Error(errText(d, r.status));
      err.stepUpRequired = Boolean(d.step_up_required);
      err.data = d;
      throw err;
    }
    return d;
  };
  const post = (url, body) => api(url, { method: "POST", headers: hdrs(), body: JSON.stringify(body || {}) });

  const STATUS = {
    pending: () => t("v87StPending", "Pending"),
    issued: () => t("v87StIssued", "Issued"),
    failed: () => t("v87StFailed", "Failed"),
  };

  let _tab = "zones";
  let _selectedZone = "";
  let _draftRecords = [];
  let _draftPurge = false;
  let _lastOutput = "";
  let _showCfg = false;
  let _provType = "CLOUDFLAREAPI";
  let _editProv = null; // provider being edited (redacted copy from the server)

  function mountDnsControlCard() {
    // Settings cards live in the settings grid; the settings hub shows or hides them by category.
    const host = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!host || document.getElementById("dns-control-card")) return;

    const card = document.createElement("div");
    card.id = "dns-control-card";
    card.className = "settings-card hidden";
    card.dataset.v26Cat = "security";
    card.dataset.settingsCat = "security";
    card.dataset.searchWords = "dns zone zones module domain domains records acme dnscontrol lego certificate letsencrypt dns-01";
    host.appendChild(card);
    window._refreshSettingsHub?.();

    const pre = (txt) => `<pre style="margin-top:8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);font-size:11.5px;max-height:220px;overflow:auto;white-space:pre-wrap">${esc(txt)}</pre>`;
    const numIn = (idx, k, val, label, w) =>
      `<input type="number" data-rec-idx="${idx}" data-rec-k="${k}" value="${val != null && val !== "" ? Number(val) : ""}" min="0" max="65535" placeholder="${esc(label)}" title="${esc(label)}" aria-label="${esc(label)}" style="font-size:12px;width:${w || 70}px" />`;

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

      if (_selectedZone && !zones.find((z) => z.domain === _selectedZone)) _selectedZone = "";
      if (!_selectedZone && zones.length) {
        _selectedZone = zones[0].domain;
        _draftRecords = JSON.parse(JSON.stringify(zones[0].records || []));
        _draftPurge = Boolean(zones[0].purge);
      }

      const tabBtn = (id, label) =>
        `<button type="button" class="btn xs ${_tab === id ? "primary" : ""}" data-dc-tab="${id}">${esc(label)}</button>`;
      const binBadge = (name, info) =>
        `<span class="badge ${info.installed ? "ok" : "warn"}" title="${esc(info.path || info.version || "")}">${esc(name)}: ${esc(info.installed ? (info.version || t("v87BinReady", "Ready")) : t("v87BinMissing", "Not installed"))}</span>`;
      const provLabel = (k, v) => (v && v.label_key ? t(v.label_key, v.label || k) : (v && v.label) || k);

      let body = "";

      if (_tab === "zones") {
        const curZone = zones.find((z) => z.domain === _selectedZone) || null;
        const provOpts = providers.map((p) => `<option value="${esc(p.id)}" ${curZone && curZone.provider_id === p.id ? "selected" : ""}>${esc(p.name)} (${esc(p.type)})</option>`).join("");
        const recTypes = st.record_types || ["A", "AAAA", "CNAME", "TXT", "MX", "SRV", "CAA"];
        const zonePills = zones.map((z) =>
          `<button type="button" class="btn xs ${z.domain === _selectedZone ? "primary" : ""}" data-dc-zone="${esc(z.domain)}">${esc(z.domain)} (${(z.records || []).length})</button>`
        ).join("");

        const extras = (r, idx) => {
          if (r.type === "MX") return numIn(idx, "priority", r.priority ?? 10, t("v87Prio", "Priority"));
          if (r.type === "SRV") {
            return numIn(idx, "priority", r.priority ?? 10, t("v87Prio", "Priority"), 62)
              + numIn(idx, "weight", r.weight ?? 5, t("v87Weight", "Weight"), 62)
              + numIn(idx, "port", r.port ?? 443, t("v87Port", "Port"), 70);
          }
          if (r.type === "CAA") {
            return `<select data-rec-idx="${idx}" data-rec-k="tag" title="${esc(t("v87Tag", "Tag"))}" aria-label="${esc(t("v87Tag", "Tag"))}" style="font-size:12px">${["issue", "issuewild", "iodef"].map((g) => `<option value="${g}" ${(r.tag || "issue") === g ? "selected" : ""}>${g}</option>`).join("")}</select>`;
          }
          return "";
        };
        const recRows = (_draftRecords || []).map((r, idx) => `
          <div style="display:flex;gap:6px;align-items:center;margin-bottom:5px;flex-wrap:wrap">
            <select data-rec-idx="${idx}" data-rec-k="type" style="font-size:12px;width:82px">${recTypes.map((rt) => `<option value="${rt}" ${r.type === rt ? "selected" : ""}>${rt}</option>`).join("")}</select>
            <input type="text" data-rec-idx="${idx}" data-rec-k="name" value="${esc(r.name || "@")}" placeholder="${esc(t("v87RecNamePh", "@ or www"))}" style="font-size:12px;flex:1;min-width:90px" />
            <input type="text" data-rec-idx="${idx}" data-rec-k="value" value="${esc(r.value || "")}" placeholder="192.0.2.10" style="font-size:12px;flex:1.6;min-width:140px" />
            <input type="number" data-rec-idx="${idx}" data-rec-k="ttl" value="${Number(r.ttl || 300)}" min="1" max="86400" title="${esc(t("v87Ttl", "TTL"))}" aria-label="${esc(t("v87Ttl", "TTL"))}" style="font-size:12px;width:76px" />
            ${extras(r, idx)}
            <button type="button" class="btn xs danger" data-rec-del="${idx}" title="${esc(t("v87RemoveRec", "Remove record"))}" aria-label="${esc(t("v87RemoveRec", "Remove record"))}">✕</button>
          </div>
        `).join("");

        body = `
          ${providers.length === 0 ? `<div class="hint" style="margin-bottom:8px">${esc(t("v87NoProviders", "No DNS providers configured yet. Add one under DNS Providers first."))}</div>` : ""}
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
            <input type="text" id="dc-new-domain" placeholder="${esc(t("v87DomainPh", "Domain (e.g. example.com)"))}" value="${esc(curZone ? curZone.domain : "")}" style="flex:1;min-width:180px" />
            <select id="dc-new-prov" style="min-width:150px">${provOpts}</select>
            <button type="button" class="btn xs" id="dc-import-zone" ${providers.length ? "" : "disabled"}>${esc(t("v87ImportZone", "Import Zone"))}</button>
            <button type="button" class="btn xs primary" id="dc-save-zone" ${providers.length ? "" : "disabled"}>${esc(t("v87AddZone", "Save Zone"))}</button>
            ${curZone ? `<button type="button" class="btn xs danger" id="dc-del-zone" title="${esc(t("v87ZoneDeleted", "DNS zone removed."))}">✕</button>` : ""}
          </div>
          <textarea id="dc-zone-text" rows="2" placeholder="${esc(t("v87ZoneText", "To import without dnscontrol: paste the zone file here (BIND or DNSControl)"))}" aria-label="${esc(t("v87ZoneText", "To import without dnscontrol: paste the zone file here (BIND or DNSControl)"))}" style="width:100%;box-sizing:border-box;font-size:12px;margin-bottom:8px"></textarea>
          ${zonePills ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${zonePills}</div>` : ""}
          <div style="margin-bottom:8px">
            ${recRows}
            <button type="button" class="btn xs" id="dc-add-rec">${esc(t("v87AddRecord", "+ Record"))}</button>
          </div>
          <label class="chk" style="margin:6px 0"><input type="checkbox" id="dc-purge" ${_draftPurge ? "checked" : ""} /><span>${esc(t("v87PurgeLabel", "Full sync: delete records at the provider that are not listed here"))}</span></label>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px">
            <button type="button" class="btn xs" id="dc-preview">${esc(t("v87PreviewDiff", "Preview Diff"))}</button>
            <button type="button" class="btn xs primary" id="dc-push">${esc(t("v87PushChanges", "Push Changes"))}</button>
            <button type="button" class="btn xs" id="dc-toggle-cfg">${esc(t("v87ShowConfig", "Show generated dnsconfig.js"))}</button>
          </div>
          ${_lastOutput ? pre(_lastOutput) : ""}
          ${_showCfg ? pre(st.dnsconfig_js || "") : ""}
        `;
      } else if (_tab === "providers") {
        const typeOpts = Object.entries(catalog).map(([k, v]) => `<option value="${esc(k)}" ${k === _provType ? "selected" : ""}>${esc(provLabel(k, v))}</option>`).join("");
        const fields = (catalog[_provType] && catalog[_provType].fields) || [];
        const editCreds = (_editProv && _editProv.type === _provType && _editProv.creds) || {};
        const fieldInputs = fields.map((f) => {
          const label = t(f.label_key, f.label) + (f.required ? "" : ` ${t("v87Optional", "(optional)")}`);
          const ph = f.secret ? (_editProv ? t("v87SecretKeep", "Leave empty to keep the saved value") : "") : (f.placeholder || "");
          const val = !f.secret && editCreds[f.key] ? editCreds[f.key] : "";
          return `
          <div style="display:flex;flex-direction:column;gap:2px">
            <label class="hint" style="font-size:11px">${esc(label)}</label>
            <input type="${f.secret ? "password" : "text"}" data-dc-cred="${esc(f.key)}" value="${esc(val)}" placeholder="${esc(ph)}" autocomplete="off" style="font-size:12px" />
          </div>`;
        }).join("");

        const provRows = providers.map((p) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
            <div>
              <strong>${esc(p.name)}</strong> <span class="badge">${esc(provLabel(p.type, catalog[p.type]))}</span>
              <span class="hint" style="margin-left:6px">${esc(t("v87IdLbl", "ID"))}: <code>${esc(p.id)}</code>${p.lego_code ? ` · lego: <code>${esc(p.lego_code)}</code>` : ""}</span>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-dc-edit-prov="${esc(p.id)}">${esc(t("v87EditProv", "Edit"))}</button>
              <button type="button" class="btn xs danger" data-dc-del-prov="${esc(p.id)}" title="${esc(t("v87ProviderDeleted", "DNS provider removed."))}">✕</button>
            </div>
          </div>
        `).join("");

        body = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:8px">
            <input type="text" id="dc-prov-id" value="${esc(_editProv ? _editProv.id : "")}" ${_editProv ? "readonly" : ""} placeholder="${esc(t("v87ProviderId", "Provider ID (e.g. cloudflare_main)"))}" />
            <input type="text" id="dc-prov-name" value="${esc(_editProv ? _editProv.name : "")}" placeholder="${esc(t("v87ProviderName", "Display name"))}" />
            <select id="dc-prov-type">${typeOpts}</select>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin-bottom:8px">
            ${fieldInputs}
          </div>
          <button type="button" class="btn xs primary" id="dc-save-prov">${esc(t("v87AddProvider", "Save Provider"))}</button>
          ${_editProv ? `<button type="button" class="btn xs" id="dc-cancel-edit">${esc(t("v87CancelEdit", "Cancel"))}</button>` : ""}
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:10px">${provRows}</div>
        `;
      } else {
        const provOpts = providers.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.lego_code || p.type)})</option>`).join("");
        const certRows = certs.map((c) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px;flex-wrap:wrap">
            <div>
              <strong>${esc((c.domains || []).join(", "))}</strong>
              <span class="badge ${c.last_status === "issued" ? "ok" : (c.last_status === "failed" ? "bad" : "")}" style="margin-left:6px">${esc((STATUS[c.last_status] || STATUS.pending)())}</span>
              ${c.staging ? `<span class="badge warn" style="margin-left:4px">${esc(t("v87StagingBadge", "Staging"))}</span>` : ""}
              ${c.auto_renew ? `<span class="badge" style="margin-left:4px">${esc(t("v87AcmeAutoRenew", "Auto-renew"))}</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(c.provider_id)} · ${esc(c.email)}${c.last_renewed_at ? ` · ${esc(new Date(c.last_renewed_at).toLocaleString())}` : ""}</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-acme-dry="${esc(c.id)}">${esc(t("v87AcmeDryRun", "Dry-Run"))}</button>
              <button type="button" class="btn xs primary" data-acme-renew="${esc(c.id)}">${esc(t("v87AcmeRenew", "Issue / Renew Now"))}</button>
              <button type="button" class="btn xs danger" data-acme-del="${esc(c.id)}" title="${esc(t("v87AcmeDeleted", "ACME certificate profile removed."))}">✕</button>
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
            <label class="chk"><input type="checkbox" id="dc-acme-tos" /><span>${esc(t("v87AcmeTos", "I accept the Let's Encrypt Subscriber Agreement"))} (<a href="https://letsencrypt.org/repository/" target="_blank" rel="noopener noreferrer">letsencrypt.org</a>)</span></label>
            <button type="button" class="btn xs primary" id="dc-acme-save" ${providers.length ? "" : "disabled"}>${esc(t("v87AcmeSave", "Save Certificate"))}</button>
          </div>
          <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(tf("v87AcmeAutoHint", "Auto-renew checks every {hours} hours and renews certificates issued here that expire within 30 days. Issue the first certificate with Issue / Renew Now.", { hours: st.auto_renew_interval_hours || 12 }))}<br>${esc(tf("v87AcmeStoredAt", "Certificates and keys are saved on this server in {path}.", { path: st.acme_dir || "acme/certificates" }))}</p>
          <div style="display:flex;flex-direction:column;gap:6px">${certRows || `<div class="hint">${esc(t("v87NoAcme", "No ACME DNS-01 certificates configured yet."))}</div>`}</div>
          ${_lastOutput ? pre(_lastOutput) : ""}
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

      card.querySelectorAll("[data-dc-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _tab = btn.dataset.dcTab;
          _lastOutput = "";
          render();
        });
      });

      // ── Zones ──
      const readDraftInputs = () => {
        card.querySelectorAll("[data-rec-idx]").forEach((el) => {
          const i = Number(el.dataset.recIdx);
          const k = el.dataset.recK;
          if (!_draftRecords[i]) return;
          if (["ttl", "priority", "weight", "port"].includes(k)) _draftRecords[i][k] = el.value === "" ? undefined : Number(el.value);
          else _draftRecords[i][k] = el.value;
        });
        const pg = card.querySelector("#dc-purge");
        if (pg) _draftPurge = pg.checked;
      };
      // Saves what is on screen, so Preview and Push always act on it.
      const saveZoneDraft = async () => {
        readDraftInputs();
        const domain = (card.querySelector("#dc-new-domain")?.value || "").trim();
        const provider_id = card.querySelector("#dc-new-prov")?.value || "";
        const res = await post("/api/v87/dns/zone/save", { domain, provider_id, records: _draftRecords, purge: _draftPurge });
        _selectedZone = res.zone.domain;
        _draftRecords = JSON.parse(JSON.stringify(res.zone.records || []));
        _draftPurge = Boolean(res.zone.purge);
        return res.zone;
      };

      card.querySelectorAll("[data-dc-zone]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _selectedZone = btn.dataset.dcZone;
          const z = zones.find((x) => x.domain === _selectedZone);
          _draftRecords = JSON.parse(JSON.stringify((z && z.records) || []));
          _draftPurge = Boolean(z && z.purge);
          _lastOutput = "";
          render();
        });
      });
      card.querySelectorAll("[data-rec-idx]").forEach((el) => {
        el.addEventListener("change", () => {
          readDraftInputs();
          if (el.dataset.recK === "type") render(); // show the fields this record type needs
        });
      });
      card.querySelector("#dc-purge")?.addEventListener("change", readDraftInputs);
      card.querySelectorAll("[data-rec-del]").forEach((btn) => {
        btn.addEventListener("click", () => {
          readDraftInputs();
          _draftRecords.splice(Number(btn.dataset.recDel), 1);
          render();
        });
      });
      card.querySelector("#dc-add-rec")?.addEventListener("click", () => {
        readDraftInputs();
        _draftRecords.push({ type: "A", name: "@", value: "", ttl: 300 });
        render();
      });
      card.querySelector("#dc-save-zone")?.addEventListener("click", async () => {
        try {
          await saveZoneDraft();
          toast(t("v87ZoneSaved", "DNS zone saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-del-zone")?.addEventListener("click", async () => {
        if (!_selectedZone) return;
        try {
          await post("/api/v87/dns/zone/delete", { domain: _selectedZone });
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
          const res = await post("/api/v87/dns/zone/import", { domain, provider_id, zone_text: card.querySelector("#dc-zone-text")?.value || "" });
          _selectedZone = res.zone.domain;
          _draftRecords = JSON.parse(JSON.stringify(res.zone.records || []));
          _draftPurge = Boolean(res.zone.purge);
          toast(tf("v87ZoneImported", "Imported {count} record(s).", { count: res.imported_count || 0 }), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-preview")?.addEventListener("click", async () => {
        try {
          const zone = await saveZoneDraft();
          const res = await post("/api/v87/dns/preview", { domain: zone.domain });
          _lastOutput = res.output || res.dnsconfig_js || t("v87Done", "Done.");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelector("#dc-push")?.addEventListener("click", async () => {
        try {
          const zone = await saveZoneDraft();
          const mode = zone.purge
            ? t("v87PushPurge", "Records at the provider that are not listed here will be DELETED.")
            : t("v87PushKeep", "Records at the provider that are not listed here are left alone.");
          if (!window.confirm(`${tf("v87PushConfirm", "Push {count} record(s) for {domain} to the live DNS provider?", { count: (zone.records || []).length, domain: zone.domain })}\n\n${mode}`)) {
            render();
            return;
          }
          if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(zone.domain, "/api/v87/dns/push"))) { render(); return; }
          const res = await post("/api/v87/dns/push", { domain: zone.domain, confirm: true });
          _lastOutput = res.output || t("v87Done", "Done.");
          render();
        } catch (e) {
          toast(e.stepUpRequired ? t("v87StepUpNeeded", "Step-Up verification required — unlock Step-Up in Settings and retry.") : e.message, "err");
        }
      });
      card.querySelector("#dc-toggle-cfg")?.addEventListener("click", () => {
        readDraftInputs();
        _showCfg = !_showCfg;
        render();
      });

      // ── Providers ──
      card.querySelector("#dc-prov-type")?.addEventListener("change", (ev) => {
        _provType = ev.target.value;
        render();
      });
      card.querySelectorAll("[data-dc-edit-prov]").forEach((btn) => {
        btn.addEventListener("click", () => {
          _editProv = providers.find((p) => p.id === btn.dataset.dcEditProv) || null;
          if (_editProv) _provType = _editProv.type;
          render();
        });
      });
      card.querySelector("#dc-cancel-edit")?.addEventListener("click", () => {
        _editProv = null;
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
          await post("/api/v87/dns/provider/save", { id, name, type: _provType, creds });
          _editProv = null;
          toast(t("v87ProviderSaved", "DNS provider saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-dc-del-prov]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await post("/api/v87/dns/provider/delete", { id: btn.dataset.dcDelProv });
            if (_editProv && _editProv.id === btn.dataset.dcDelProv) _editProv = null;
            toast(t("v87ProviderDeleted", "DNS provider removed."), "ok");
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });

      // ── ACME ──
      card.querySelector("#dc-acme-save")?.addEventListener("click", async () => {
        const domains = (card.querySelector("#dc-acme-domains")?.value || "").trim();
        const email = (card.querySelector("#dc-acme-email")?.value || "").trim();
        const provider_id = card.querySelector("#dc-acme-prov")?.value || "";
        const staging = Boolean(card.querySelector("#dc-acme-staging")?.checked);
        const auto_renew = Boolean(card.querySelector("#dc-acme-auto")?.checked);
        const accept_tos = Boolean(card.querySelector("#dc-acme-tos")?.checked);
        try {
          await post("/api/v87/dns/acme/save", { domains, email, provider_id, staging, auto_renew, accept_tos });
          toast(t("v87AcmeSaved", "ACME certificate profile saved."), "ok");
          render();
        } catch (e) { toast(e.message, "err"); }
      });
      card.querySelectorAll("[data-acme-dry]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const res = await post("/api/v87/dns/acme/renew", { id: btn.dataset.acmeDry, dry_run: true });
            _lastOutput = tf("v87DryRunOut", "Command:\n{cmd}\n\nCredentials passed as environment variables: {env}", { cmd: res.command_preview || "", env: (res.env_keys || []).join(", ") || "—" });
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });
      card.querySelectorAll("[data-acme-renew]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(btn.textContent.trim(), "/api/v87/dns/acme/renew"))) return;
            const res = await post("/api/v87/dns/acme/renew", { id: btn.dataset.acmeRenew, dry_run: false });
            _lastOutput = res.output || t("v87Done", "Done.");
            render();
          } catch (e) {
            if (e.data && e.data.output) _lastOutput = e.data.output;
            toast(e.stepUpRequired ? t("v87StepUpNeeded", "Step-Up verification required — unlock Step-Up in Settings and retry.") : e.message, "err");
            render();
          }
        });
      });
      card.querySelectorAll("[data-acme-del]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await post("/api/v87/dns/acme/delete", { id: btn.dataset.acmeDel });
            toast(t("v87AcmeDeleted", "ACME certificate profile removed."), "ok");
            render();
          } catch (e) { toast(e.message, "err"); }
        });
      });
    };

    render();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(render, 120));
    window.addEventListener("lanmap:langchange", () => setTimeout(render, 120));
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(mountDnsControlCard, 350));
  } else {
    setTimeout(mountDnsControlCard, 350);
  }
})();
