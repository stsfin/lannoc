/* Z9 Control Center — HTTPS of the server: its domain, and a certificate from Let's Encrypt, of your own or self-signed (Settings → Security). */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, serverText, postJson, authHeaders, newSettingsCard, ensureCardStyles, drawCard, loadOrSay, keepCard } = window.LanMapCore;

  // A saved certificate is no HTTPS yet: another program may hold the port.
  const httpsToast = (r, done) => (r.listener_error
    ? toast(serverText("v89TlsListen", "Saved, but HTTPS did not start: {detail}", { detail: r.listener_error }), "err")
    : toast(done));

  // The server refuses first when agents would be cut off, and says why. null: the user left it.
  async function postUnlessCutOff(url, body) {
    try {
      return await postJson(url, body, authHeaders());
    } catch (e) {
      if (!["tlsAgentsImport", "tlsAgentsSelf", "tlsKeyLost"].includes(e.key)) throw e;
      return (await window.LanMapUI.confirm(e.message, { danger: true })) ? postJson(url, { ...body, sure: true }, authHeaders()) : null;
    }
  }

  function certHtml(cert) {
    const names = { letsencrypt: "Let's Encrypt", selfsigned: t("v83SelfSigned", "Self-signed") };
    const days = cert.expired ? ` · ${esc(t("v27SslExpired", "Expired"))}`
      : typeof cert.days_remaining === "number" ? ` · ${esc(serverText("v86LapsDaysLeft", "{n}d left", { n: cert.days_remaining }))}` : "";
    return cert.present
      ? `<div style="padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--panel2);display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;font-size:12px">
          <div style="display:flex;flex-direction:column;gap:3px;min-width:220px;flex:1">
            <div><strong>${esc(t("v56TlsActiveCert", "Active Certificate"))}:</strong> <code>${esc(cert.cn || (cert.sans || [])[0] || "—")}</code> <span class="v24-pill ${cert.expired ? "err" : ((cert.days_remaining ?? 99) < 30 ? "warn" : "ok")}" style="font-size:10.5px;margin-left:4px">${esc(names[cert.source] || t("v56TlsSourceCustom", "Custom SSL"))}${days}</span></div>
            ${(cert.sans && cert.sans.length) ? `<div class="hint" style="margin:0">SANs: ${esc(cert.sans.join(", "))}</div>` : ""}
            <div class="hint" style="margin:0">${esc(t("v56TlsIssuer", "Issuer"))}: ${esc(cert.issuer || "—")} · ${esc(t("v56TlsExpires", "Expires"))}: ${esc(window.LanMapI18n.formatTs(cert.not_after) || "—")}</div>
            ${cert.fingerprint_sha256 ? `<div class="hint" style="margin:0;font-family:monospace;font-size:10.5px;word-break:break-all">SHA-256: ${esc(cert.fingerprint_sha256)}</div>` : ""}
          </div>
          <button type="button" class="btn xs" id="v56-tls-clear" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${ico("trash", 12)} ${esc(t("v56TlsRemoveCert", "Remove Cert"))}</button>
        </div>`
      : `<div class="hint" style="padding:8px 10px;border-radius:8px;border:1px dashed var(--border);margin:0">${esc(t("v56TlsNoCert", "No SSL certificate installed yet. Issue one automatically via Let's Encrypt or import your own PEM certificate and private key below."))}</div>`;
  }

  function guideHtml(httpPort, httpsPort) {
    return `
      <details style="margin-top:4px;border:1px solid var(--border);border-radius:10px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12.5px;display:flex;align-items:center;gap:6px">${ico("info", 14)} ${esc(t("v56TlsGuideTitle", "Setup & Port-Opening Guide (Let's Encrypt, Router NAT, Docker & Firewall)"))}</summary>
        <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px;font-size:12px;line-height:1.5">
          <div><strong>1. ${esc(t("v56TlsGuideStep1", "DNS Record"))}:</strong> ${esc(t("v56TlsGuideStep1Desc", "Create a DNS A (IPv4) or AAAA (IPv6) record for your domain (e.g. noc.example.com) pointing to your public IP address. Private .local/.lan names cannot use Let's Encrypt."))}</div>
          <div><strong>2. ${esc(t("v56TlsGuideStep2", "Router / NAT Port Forwarding"))}:</strong> ${esc(t("v56TlsGuideStep2Desc", "Let's Encrypt HTTP-01 validation always connects to external TCP port 80 on your public IP:"))}
            <ul style="margin:4px 0 0 18px;padding:0">
              <li><code>TCP 80 (External) → Z9 Control Center Host:${esc(httpPort)}</code> — ${esc(t("v56TlsGuidePort80", "Required for Let's Encrypt /.well-known/acme-challenge/ validation & automatic 60-day renewal."))}</li>
              <li><code>TCP 443 (External) → Z9 Control Center Host:${esc(httpsPort)}</code> — ${esc(t("v56TlsGuidePort443", "Required for clean https://your-domain/ browser access without a port number."))}</li>
            </ul>
          </div>
          <div><strong>3. ${esc(t("v56TlsGuideStep3", "Docker / Firewall"))}:</strong>
            <div style="font-family:monospace;font-size:11px;padding:6px 8px;border-radius:6px;background:var(--panel);border:1px solid var(--border);margin-top:4px">
              docker run -p 80:${esc(httpPort)} -p 443:${esc(httpsPort)} -v lannoc_data:/data ghcr.io/stsfin/lannoc:latest<br/>
              # Linux UFW: sudo ufw allow 80/tcp &amp;&amp; sudo ufw allow 443/tcp
            </div>
          </div>
          <div><strong>4. ${esc(t("v56TlsGuideStep4", "Behind a Reverse Proxy (Nginx / Caddy / Traefik)"))}:</strong> ${esc(t("v56TlsGuideStep4Desc", "If a reverse proxy already owns ports 80/443, either let the proxy handle TLS or forward /.well-known/acme-challenge/ to Z9 Control Center's HTTP port."))}</div>
          <div><strong>5. ${esc(t("v56TlsGuideStep5", "Rate-Limit Tip"))}:</strong> ${esc(t("v56TlsGuideStep5Desc", "Enable 'Let's Encrypt Staging' first and click 'Run DNS & Port Check' to verify port 80 forwarding before issuing a Production certificate."))}</div>
        </div>
      </details>
    `;
  }

  async function mountCard(fresh) {
    ensureCardStyles();
    const card = newSettingsCard("settings-v56-tls-card", "security");
    if (!card) return;
    const pinCard = document.getElementById("settings-access-pin-card");
    if (pinCard && !card.dataset.placed) pinCard.after(card);
    card.dataset.placed = "1";
    const title = `${ico("lock", 16)}${esc(t("v56TlsTitle", "Domain, HTTPS & SSL/TLS (Let's Encrypt / Custom Keys)"))}`;
    const st = await loadOrSay(card, title, "/api/tls/status", mountCard);
    if (!st) return;

    const cfg = st.config || {};
    const cert = st.certificate || {};
    const httpPort = Number(st.http_port || 8765);
    const httpsPort = Number(cfg.https_port || 8443);
    if (fresh === true) delete card.dataset.pane;
    const curMode = card.dataset.pane || ( cfg.mode === "custom" ? "custom" : (cfg.mode === "selfsigned" || (!cert.present && !cfg.domain) ? "selfsigned" : "letsencrypt"));
    const pins = st.pins || {};
    const statusBadge = st.running
      ? `<span class="v24-pill ok" style="font-size:11px">${ico("check", 12)} ${esc(t("v56TlsRunning", "HTTPS Active"))} :${esc(st.running_port)}</span>`
      : `<span class="v24-pill" style="font-size:11px;opacity:.8">${esc(t("v56TlsStopped", "HTTPS Inactive"))}</span>`;

    drawCard(card, `
      <div class="settings-card-head" style="flex-wrap:wrap;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${title}</h3>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          ${statusBadge}
          ${st.https_url ? `<a href="${esc(st.https_url)}" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">${ico("external", 12)} ${esc(st.https_url)}</a>` : ""}
        </div>
      </div>
      <p class="hint" style="margin:0">${esc(t("v56TlsDesc", "Configure a hostname/domain for Z9 Control Center, enable the built-in HTTPS listener, obtain free auto-renewing Let's Encrypt certificates (ACME HTTP-01), or import your own SSL/TLS certificate & private key."))}</p>
      ${st.listener_error ? `<div style="padding:8px 10px;border-radius:8px;border:1px solid var(--danger,#ef4444);color:var(--danger,#ef4444);font-size:12px">${esc(st.listener_error)}</div>` : ""}
      ${certHtml(cert)}

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-top:4px">
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsDomainLbl", "Primary Hostname / Domain"))}</span>
          <input id="v56-tls-domain" type="text" value="${esc(cfg.domain || "")}" placeholder="noc.example.com" />
        </label>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsSanLbl", "Additional SAN Domains (optional, comma-separated)"))}</span>
          <input id="v56-tls-sans" type="text" value="${esc((cfg.san_domains || []).join(", "))}" placeholder="lan.example.com" />
        </label>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;max-width:160px">
          <span class="hint" style="margin:0">${esc(t("v56TlsPortLbl", "HTTPS Port"))}</span>
          <input id="v56-tls-port" type="number" min="1" max="65535" value="${esc(httpsPort)}" />
        </label>
      </div>

      <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-top:2px">
        <label class="check-row"><input type="checkbox" id="v56-tls-enabled" ${cfg.https_enabled ? "checked" : ""}/> ${esc(t("v56TlsEnableHttps", "Enable HTTPS Listener"))}</label>
        <label class="check-row"><input type="checkbox" id="v56-tls-redirect" ${cfg.redirect_http ? "checked" : ""}/> ${esc(t("v56TlsRedirectHttp", "Redirect HTTP → HTTPS (exempts ACME & /api/ping)"))}</label>
        <button type="button" class="btn xs primary" id="v56-tls-save-cfg">${ico("save", 12)} ${esc(t("v56TlsSaveCfg", "Save Domain & HTTPS Settings"))}</button>
      </div>

      <div style="display:flex;gap:6px;border-bottom:1px solid var(--border);padding-bottom:6px;margin-top:4px">
        <button type="button" class="btn xs ${curMode === "letsencrypt" ? "primary" : ""}" data-tls-tab="letsencrypt">${ico("shield", 12)} ${esc(t("v56TlsTabLe", "Let's Encrypt (Automatic)"))}</button>
        <button type="button" class="btn xs ${curMode === "custom" ? "primary" : ""}" data-tls-tab="custom">${ico("key", 12)} ${esc(t("v56TlsTabCustom", "Import Own SSL Keys"))}</button>
        <button type="button" class="btn xs ${curMode === "selfsigned" ? "primary" : ""}" data-tls-tab="selfsigned">${ico("lock", 12)} ${esc(t("v56TlsTabSelf", "Self-signed (LAN / IP only)"))}</button>
      </div>

      <div id="v56-tls-pane-self" style="display:${curMode === "selfsigned" ? "flex" : "none"};flex-direction:column;gap:10px">
        <p class="hint" style="margin:0">${esc(t("v56TlsSelfDesc", "For a server reached by IP address or a LAN-only name (no public DNS, no port 80 from the internet). Z9 Control Center makes its own certificate for every IP address of this host, its host name, host.local and the names below. Browsers show a one-time warning until you trust the certificate; RMM agents installed with the commands from this page trust it through a pin. It is renewed automatically, with the same key, 30 days before it expires."))}</p>
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
          <span class="hint" style="margin:0">${esc(t("v56TlsSelfNamesLbl", "Extra LAN names or IP addresses (optional, comma-separated)"))}</span>
          <input id="v56-tls-self-names" type="text" value="${esc((cfg.selfsigned_names || []).join(", "))}" placeholder="noc.lan, 192.168.0.50" />
        </label>
        <label class="check-row"><input type="checkbox" id="v56-tls-self-redirect" ${cfg.mode === "selfsigned" ? (cfg.redirect_http ? "checked" : "") : "checked"}/> ${esc(t("v56TlsSelfForce", "Force HTTPS for browsers (agents and installers keep working over HTTP)"))}</label>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="btn xs primary" id="v56-tls-self-btn">${ico("lock", 12)} ${esc(cfg.mode === "selfsigned" ? t("v56TlsSelfRegen", "Update certificate") : t("v56TlsSelfBtn", "Create self-signed certificate & enable HTTPS"))}</button>
          <span id="v56-tls-self-msg" class="hint" style="margin:0"></span>
        </div>
        ${pins.spki_sha256 ? `<div class="hint" style="margin:0;font-size:11.5px;line-height:1.5">
          ${esc(t("v56TlsSelfPinHint", "Agents installed from the HTTPS address get this public-key pin automatically. Compare the certificate fingerprint when your browser asks:"))}
          <div style="font-family:monospace;font-size:10.5px;word-break:break-all">SHA-256: ${esc(cert.fingerprint_sha256 || "")}</div>
          <div style="font-family:monospace;font-size:10.5px;word-break:break-all">${esc(t("v56TlsSelfPinLbl", "Agent pin"))}: ${esc(pins.spki_sha256)}</div>
        </div>` : ""}
      </div>

      <div id="v56-tls-pane-le" style="display:${curMode === "letsencrypt" ? "flex" : "none"};flex-direction:column;gap:10px">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span class="hint" style="margin:0">${esc(t("v56TlsAcmeEmail", "Contact e-mail for Let's Encrypt (optional)"))}</span>
            <input id="v56-tls-email" type="email" value="${esc(cfg.acme_email || "")}" placeholder="admin@example.com" />
          </label>
          <div style="display:flex;flex-direction:column;gap:6px;justify-content:center">
            <label class="check-row"><input type="checkbox" id="v56-tls-autorenew" ${cfg.auto_renew !== false ? "checked" : ""}/> ${esc(t("v56TlsAutoRenew", "Auto-renew when < 30 days left"))}</label>
            <label class="check-row"><input type="checkbox" id="v56-tls-staging" ${cfg.acme_staging ? "checked" : ""}/> ${esc(t("v56TlsStaging", "Use Let's Encrypt Staging (test without rate limits)"))}</label>
          </div>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="btn xs" id="v56-tls-preflight">${ico("activity", 12)} ${esc(t("v56TlsPreflightBtn", "Run DNS & Port Check"))}</button>
          <button type="button" class="btn xs primary" id="v56-tls-issue">${ico("lock", 12)} ${esc(t("v56TlsIssueBtn", "Issue / Renew Let's Encrypt Certificate"))}</button>
          <span id="v56-tls-le-msg" class="hint" style="margin:0">${cfg.last_acme_error ? `<span style="color:var(--danger,#ef4444)">${esc(cfg.last_acme_error)}</span>` : ""}</span>
        </div>
        <div id="v56-tls-preflight-out" style="display:none;flex-direction:column;gap:6px;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);font-size:12px"></div>
      </div>

      <div id="v56-tls-pane-custom" style="display:${curMode === "custom" ? "flex" : "none"};flex-direction:column;gap:10px">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsCertPemLbl", "Certificate / Fullchain PEM"))}</span>
              <input type="file" id="v56-tls-cert-file" accept=".pem,.crt,.cer" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-cert-pem" rows="5" placeholder="-----BEGIN CERTIFICATE-----&#10;...&#10;-----END CERTIFICATE-----" style="font-family:monospace;font-size:11px"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsKeyPemLbl", "Private Key PEM"))}</span>
              <input type="file" id="v56-tls-key-file" accept=".key,.pem" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-key-pem" rows="5" placeholder="-----BEGIN PRIVATE KEY-----&#10;...&#10;-----END PRIVATE KEY-----" style="font-family:monospace;font-size:11px"></textarea>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
          <div style="display:flex;flex-direction:column;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <span class="hint" style="margin:0">${esc(t("v56TlsChainPemLbl", "Intermediate CA Chain PEM (optional)"))}</span>
              <input type="file" id="v56-tls-chain-file" accept=".pem,.crt,.cer" style="font-size:11px;max-width:170px" />
            </div>
            <textarea id="v56-tls-chain-pem" rows="3" placeholder="-----BEGIN CERTIFICATE----- (optional intermediate)" style="font-family:monospace;font-size:11px"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;justify-content:flex-end">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span class="hint" style="margin:0">${esc(t("v56TlsPassphraseLbl", "Private Key Passphrase (optional)"))}</span>
              <input id="v56-tls-passphrase" type="password" placeholder="${esc(t("v56TlsPassphrasePh", "Leave blank if unencrypted"))}" />
            </label>
            <div style="display:flex;gap:8px;align-items:center">
              <button type="button" class="btn xs primary" id="v56-tls-import-btn">${ico("upload", 12)} ${esc(t("v56TlsImportBtn", "Validate & Import Certificate"))}</button>
              <span id="v56-tls-import-msg" class="hint" style="margin:0"></span>
            </div>
          </div>
        </div>
      </div>

      ${guideHtml(httpPort, httpsPort)}
    `, fresh);

    const $ = (id) => card.querySelector(`#v56-tls-${id}`);
    const val = (id) => $(id).value;
    const on = (id) => $(id).checked;

    card.querySelectorAll("[data-tls-tab]").forEach((btn) => btn.addEventListener("click", () => {
      const mode = btn.dataset.tlsTab;
      card.dataset.pane = mode;
      card.querySelectorAll("[data-tls-tab]").forEach((b) => b.classList.toggle("primary", b === btn));
      for (const [id, name] of [["pane-le", "letsencrypt"], ["pane-custom", "custom"], ["pane-self", "selfsigned"]]) $(id).style.display = mode === name ? "flex" : "none";
    }));

    // Runs a button's work and says next to it what went wrong. msgId: the id of that text.
    const run = (id, msgId, busy, work) => $(id)?.addEventListener("click", async () => {
      const btn = $(id);
      const say = (text, bad) => {
        const el = msgId && $(msgId);
        if (el) { el.textContent = text; el.style.color = bad ? "var(--danger,#ef4444)" : ""; }
      };
      btn.disabled = true;
      say(busy);
      try {
        await work();
        say("");
      } catch (e) {
        say(trMsg(e.message), true);
        toast(trMsg(e.message), "err");
      } finally {
        btn.disabled = false;
      }
    });

    run("self-btn", "self-msg", t("v56TlsSelfWorking", "Creating certificate…"), async () => {
      const names = val("self-names").split(/[\s,;]+/).filter(Boolean);
      const r = await postUnlessCutOff("/api/tls/self-signed", { names, enable_https: true, redirect_http: on("self-redirect") });
      if (!r) return;
      httpsToast(r, serverText("v56TlsSelfDone", "Self-signed certificate created. HTTPS is on: {url}", { url: r.https_url || "" }));
      await mountCard(true);
    });

    for (const part of ["cert", "key", "chain"]) {
      $(`${part}-file`).addEventListener("change", async (ev) => {
        const f = ev.target.files?.[0];
        if (f) $(`${part}-pem`).value = await f.text();
      });
    }

    run("save-cfg", "", "", async () => {
      const sent = ["domain", "sans", "port", "enabled", "redirect", "email", "autorenew", "staging"];
      const r = await postJson("/api/tls/config", {
        domain: val("domain"), san_domains: val("sans"), https_port: Number(val("port") || 8443),
        https_enabled: on("enabled"), redirect_http: on("redirect"),
        acme_email: val("email"), auto_renew: on("autorenew"), acme_staging: on("staging"),
      }, authHeaders());
      httpsToast(r, t("v56TlsSavedToast", "Domain & HTTPS settings saved."));
      // These are saved now; what was pasted into the other fields and is not sent yet stays.
      for (const el of sent.map($)) { el.defaultValue = el.value; el.defaultChecked = el.checked; }
      await mountCard();
    });

    run("preflight", "", "", async () => {
      const out = $("preflight-out");
      out.style.display = "flex";
      out.innerHTML = `<span class="hint">${esc(t("v24Loading", "Loading…"))}</span>`;
      try {
        const res = await postJson("/api/tls/preflight", { domain: val("domain"), https_port: Number(val("port") || 8443) }, authHeaders());
        const labels = { domain: t("v56TlsDomainLbl", "Primary Hostname / Domain"), dns: t("v56TlsGuideStep1", "DNS Record"), port80: "TCP 80", https_port: t("v56TlsPortLbl", "HTTPS Port") };
        out.innerHTML = res.checks.map((c) => `<div style="display:flex;gap:8px;align-items:flex-start"><span class="v24-pill ${!c.ok ? "err" : c.warn ? "warn" : "ok"}" style="font-size:10.5px;flex-shrink:0">${!c.ok ? ico("x", 11) : c.warn ? "!" : ico("check", 11)}</span><div><strong>${esc(labels[c.id] || c.id)}:</strong> ${esc(serverText(c.detail_key, c.detail, c.detail_params))}</div></div>`).join("");
      } catch (e) {
        out.innerHTML = `<span style="color:var(--danger,#ef4444)">${esc(trMsg(e.message))}</span>`;
      }
    });

    run("issue", "le-msg", t("v56TlsIssuing", "Contacting Let's Encrypt ACME v2 & validating HTTP-01…"), async () => {
      const r = await postJson("/api/tls/letsencrypt/issue", { domain: val("domain"), san_domains: val("sans"), email: val("email"), staging: on("staging") }, authHeaders());
      httpsToast(r, t("v56TlsIssuedToast", "Let's Encrypt certificate issued & HTTPS activated!"));
      await mountCard(true);
    });

    run("import-btn", "import-msg", t("v24Loading", "Loading…"), async () => {
      const r = await postUnlessCutOff("/api/tls/import", { cert_pem: val("cert-pem"), key_pem: val("key-pem"), chain_pem: val("chain-pem"), passphrase: val("passphrase"), enable_https: true });
      if (!r) return;
      httpsToast(r, t("v56TlsImportedToast", "Custom SSL certificate validated, imported & HTTPS activated!"));
      await mountCard(true);
    });

    run("clear", "", "", async () => {
      if (!(await window.LanMapUI.confirm(t("v89TlsRemoveAsk", "Remove the certificate and turn HTTPS off? Browsers and agents that use the HTTPS address lose their connection."), { danger: true }))) return;
      await postJson("/api/tls/clear", {}, authHeaders());
      toast(t("v56TlsClearedToast", "SSL certificate removed and HTTPS listener stopped."));
      await mountCard(true);
    });
  }

  keepCard(mountCard);
})();
