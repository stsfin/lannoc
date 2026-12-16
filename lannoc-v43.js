/* LAN NOC v4.3 — Phase 3 Features:
 * 1. Inbound Webhook & Event Trigger Bus for Visual Flows (Automation tab)
 * 2. External Secrets Bridge (Env / HashiCorp Vault / Bitwarden / 1Password — Settings > Security)
 * 3. Multi-Floor / Multi-Building Riser Links (Map Tools modal + Map Riser Portal bar)
 * 4. PWA Mobile Quick-Actions & Web Push Alerts (Settings > Alerts + /mobile launcher)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:780px;width:100%;max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
    return m;
  }

  function copyText(txt, btn) {
    navigator.clipboard?.writeText(txt).then(() => {
      if (!btn) return;
      const prev = btn.textContent;
      btn.textContent = "✓";
      setTimeout(() => { btn.textContent = prev; }, 1100);
    }).catch(() => {});
  }

  // ── 1. Inbound Webhook & Event Trigger Bus for Flows (Automation > Flow Builder only) ────
  let _whRenderSeq = 0;
  async function renderFlowWebhooksCard() {
    const view = document.getElementById("flows-view");
    const host = document.getElementById("v41-sub-host");
    // Only render on the Visual Flow Builder sub-tab (never on Self-Heal, Ansible, Vault, Console, WoL)
    if (!view || !host || !document.getElementById("v41-canvas")) {
      document.getElementById("v43-flow-webhooks-card")?.remove();
      return;
    }
    const seq = ++_whRenderSeq;
    const ensureCard = () => {
      if (!document.getElementById("v41-canvas")) return null;
      const h = document.getElementById("v41-sub-host");
      if (!h) return null;
      let c = document.getElementById("v43-flow-webhooks-card");
      if (!c) {
        c = document.createElement("div");
        c.id = "v43-flow-webhooks-card";
        c.className = "stats-chart-card";
        c.style.cssText = "max-width:1540px;margin:14px auto 0";
      }
      if (!c.isConnected || c.parentElement !== h) {
        h.appendChild(c);
      }
      return c;
    };
    let card = ensureCard();
    if (!card) return;
    try {
      const d = await fetchJson("/api/v43/flow-webhooks");
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      const origin = window.location.origin;
      const rows = (d.webhooks || []).map((w) => {
        const fullUrl = `${origin}${w.endpoint}`;
        const curlCmd = `curl -X POST "${fullUrl}" -H "X-Webhook-Secret: ${w.secret}" -H "Content-Type: application/json" -d '{"source":"homeassistant","event":"trigger"}'`;
        return `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:8px;background:var(--surface,var(--panel-2))">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:5px">
              <div style="display:flex;align-items:center;gap:8px">
                <b style="font-size:12.5px">⚡ ${esc(w.flowName)}</b>
                <span class="badge" style="color:${w.webhookEnabled ? "#22c55e" : "#94a3b8"};border-color:${w.webhookEnabled ? "#22c55e" : "var(--border)"}">${w.webhookEnabled ? esc(t("v43WhActive", "Active")) : esc(t("v43WhPaused", "Paused"))}</span>
              </div>
              <div style="display:flex;gap:5px;flex-wrap:wrap">
                <button type="button" class="btn xs v43-wh-copy-url" data-val="${esc(fullUrl)}">📋 ${esc(t("v43WhCopyUrl", "Copy URL"))}</button>
                <button type="button" class="btn xs v43-wh-copy-curl" data-val="${esc(curlCmd)}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("terminal", 13, false) : ""}${esc(t("v43WhCopyCurl", "Copy cURL"))}</button>
                <button type="button" class="btn xs v43-wh-test" data-fid="${esc(w.flowId)}" data-sec="${esc(w.secret)}">▶ ${esc(t("v43WhTest", "Test"))}</button>
                <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="${w.webhookEnabled ? "0" : "1"}">${w.webhookEnabled ? "⏸" : "▶"}</button>
                <button type="button" class="btn xs v43-wh-rotate" data-fid="${esc(w.flowId)}" title="${esc(t("v43WhRotate", "Rotate Secret"))}">🔑</button>
                <button type="button" class="btn xs danger v43-wh-del" data-fid="${esc(w.flowId)}" title="${esc(t("v24DelBtn", "Delete"))}">🗑</button>
              </div>
            </div>
            <div style="font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--muted);word-break:break-all">
              POST ${esc(fullUrl)} · <span style="color:var(--accent)">X-Webhook-Secret:</span> ${esc(w.secret.slice(0, 8))}••••••••
            </div>
          </div>`;
      }).join("") || `<div class="hint">${esc(t("v43WhEmpty", "Create a Visual Flow above to generate its inbound webhook trigger URL."))}</div>`;

      const logRows = (d.log || []).slice(0, 6).map((l) => `
        <div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(l.flowName)}</b> · <span class="hint">${esc(l.event)} (${esc(l.sourceIp || "local")})</span>${l.dryRun ? ` <span class="badge">${esc(t("v45DryRunBtn", "Dry-Run"))}</span>` : ""}</span>
          <span class="hint">${l.steps} steps · ${esc((window.LanMapI18n?.formatTs?.(l.ts, { seconds: true }) ?? (l.ts || "").replace("T", " ").slice(0, 19)))}</span>
        </div>`).join("");

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v43WhSub", "Trigger LAN NOC Visual Flows automatically from Home Assistant, UPS NUT, Grafana Alerts, Zabbix, or Uptime Kuma using per-flow secret tokens."))}</div>
        ${rows}
        <div id="v43-wh-msg" class="hint" style="font-size:11.5px;margin:4px 0"></div>
        ${logRows ? `<div style="margin-top:8px"><div class="hint" style="font-weight:700;margin-bottom:4px">📜 ${esc(t("v43WhRecent", "Recent Inbound Triggers"))}</div>${logRows}</div>` : ""}
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
      card.querySelectorAll(".v43-wh-copy-url,.v43-wh-copy-curl").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.val, b)));
      card.querySelectorAll(".v43-wh-rotate").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v43/flow-webhooks/rotate", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-toggle").forEach((b) => b.addEventListener("click", async () => {
        await fetchJson("/api/v43/flow-webhooks/toggle", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid, enabled: b.dataset.en === "1" }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-del").forEach((b) => b.addEventListener("click", async () => {
        if (!window.confirm(t("v43WhDelConfirm", "Remove this inbound webhook trigger? (The Visual Flow itself is kept.)"))) return;
        await fetchJson("/api/v43/flow-webhooks/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      }));
      card.querySelectorAll(".v43-wh-test").forEach((b) => b.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-wh-msg");
        try {
          const r = await fetchJson(`/api/v41/flows/webhook/${encodeURIComponent(b.dataset.fid)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Webhook-Secret": b.dataset.sec },
            body: JSON.stringify({ source: "ui-test", event: "dry-run-test", dryRun: true }),
          });
          if (msg) msg.textContent = `✓ ${r.flowName}: ${(r.trace || []).length} steps traced`;
          renderFlowWebhooksCard();
        } catch (e) {
          if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`;
        }
      }));
    } catch (err) {
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;color:var(--danger-text,#f87171)">⚠ ${esc(trMsg(err?.message || "Failed to load flow webhooks"))}</div>
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
    }
  }

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  // ── 2. External Secrets Bridge (Settings > Security) ─────────────────────
  async function renderSecretsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-secrets-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-secrets-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "security";
      card.dataset.v26Cat = "security";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v43/secrets/config");
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>🔐 ${esc(t("v43SecTitle", "External Secrets Bridge"))}</h2>
          <span class="badge">${d.activeRefCount || 0} ${esc(t("v43SecRefs", "refs"))}</span>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43SecSub", "Reference secrets dynamically via ${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, or ${OP:op://vault/item/field} so plaintext tokens never sit in settings.json."))}</div>
        <div style="display:grid;gap:8px;font-size:12px">
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-env" ${d.envEnabled ? "checked" : ""} /> <b>ENV</b> <input id="v43-sec-prefix" type="text" value="${esc(d.envPrefix || "LANNOC_")}" placeholder="LANNOC_" style="width:120px;padding:3px 6px;font-size:11.5px" /> <span class="hint">${(d.matchingEnvVars || []).length} ${esc(t("v43SecVarsFound", "vars"))}</span></label>
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-vault" ${d.vaultEnabled ? "checked" : ""} /> <b>HashiCorp Vault</b> ${d.hasVaultToken ? `<span class="badge" style="color:#22c55e;border-color:#22c55e">Token OK</span>` : ""}</label>
          <div style="display:grid;grid-template-columns:1fr 90px 100px;gap:6px">
            <input id="v43-sec-vurl" type="text" value="${esc(d.vaultUrl || "")}" placeholder="https://vault.lan:8200" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vmount" type="text" value="${esc(d.vaultMount || "secret")}" placeholder="secret" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vns" type="text" value="${esc(d.vaultNamespace || "")}" placeholder="namespace" style="padding:4px 7px;font-size:11.5px" />
          </div>
          <input id="v43-sec-vtok" type="password" placeholder="${d.hasVaultToken ? "•••••••• (saved — leave blank to keep)" : "hvs.•••••••• (Vault Token or VAULT_TOKEN env)"}" style="padding:4px 7px;font-size:11.5px" />
          <div style="display:flex;gap:14px;flex-wrap:wrap">
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-bw" ${d.bwEnabled ? "checked" : ""} /> Bitwarden CLI (<code>bw</code>: ${d.bwCliAvailable ? "✓" : "–"})</label>
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-op" ${d.opEnabled ? "checked" : ""} /> 1Password CLI (<code>op</code>: ${d.opCliAvailable ? "✓" : "–"})</label>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-sec-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <input id="v43-sec-test-in" type="text" placeholder="\${ENV:LANNOC_API_KEY}" style="flex:1;min-width:160px;padding:4px 7px;font-size:11.5px;font-family:ui-monospace,Consolas,monospace" />
            <button type="button" class="btn xs" id="v43-sec-test-btn">🧪 ${esc(t("v43SecTest", "Test Ref"))}</button>
          </div>
          <div id="v43-sec-msg" class="hint" style="font-size:11.5px"></div>
        </div>
      `;
      card.querySelector("#v43-sec-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        try {
          await fetchJson("/api/v43/secrets/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              envEnabled: card.querySelector("#v43-sec-env")?.checked,
              envPrefix: card.querySelector("#v43-sec-prefix")?.value || "",
              vaultEnabled: card.querySelector("#v43-sec-vault")?.checked,
              vaultUrl: card.querySelector("#v43-sec-vurl")?.value || "",
              vaultMount: card.querySelector("#v43-sec-vmount")?.value || "secret",
              vaultNamespace: card.querySelector("#v43-sec-vns")?.value || "",
              vaultToken: card.querySelector("#v43-sec-vtok")?.value || "",
              bwEnabled: card.querySelector("#v43-sec-bw")?.checked,
              opEnabled: card.querySelector("#v43-sec-op")?.checked,
            }),
          });
          if (msg) msg.textContent = "✓ " + t("v43SecSaved", "Secrets Bridge configuration saved");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-sec-test-btn")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        const ref = card.querySelector("#v43-sec-test-in")?.value?.trim() || "";
        try {
          const r = await fetchJson("/api/v43/secrets/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ ref }) });
          if (msg) msg.textContent = r.ok ? `✓ [${r.provider}] ${r.masked} (${r.length} chars)` : `⚠ [${r.provider}] ${r.error}`;
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
    } catch (_) {}
  }

  // ── 3. Multi-Floor / Multi-Building Riser Links ──────────────────────────
  function jumpToFloorNode(floor, nodeId) {
    document.getElementById("tab-map")?.click();
    if (floor) {
      const pill = Array.from(document.querySelectorAll("#floor-tabs-bar .floor-tab-pill"))
        .find((b) => b.dataset.floor === floor);
      if (pill) pill.click();
    }
    setTimeout(() => {
      if (window.LanMapLive?.jumpToDeviceOnMap) {
        window.LanMapLive.jumpToDeviceOnMap(nodeId);
      } else if (window.LanMapApp?.setSelected) {
        window.LanMapApp.setSelected({ kind: "node", id: nodeId });
        window.LanMapApp.render?.();
        window.LanMapApp.renderInspector?.();
      }
    }, 120);
  }

  async function renderMapRiserStrip() {
    const mapView = document.getElementById("map-view");
    if (!mapView) return;
    try {
      const d = await fetchJson("/api/v43/risers");
      const risers = d.risers || [];
      let strip = document.getElementById("v43-riser-strip");
      if (!risers.length) {
        if (strip) strip.remove();
        return;
      }
      if (!strip) {
        strip = document.createElement("div");
        strip.id = "v43-riser-strip";
        strip.style.cssText = "position:absolute;left:14px;bottom:14px;z-index:25;display:flex;gap:6px;flex-wrap:wrap;max-width:64vw;pointer-events:auto";
        mapView.appendChild(strip);
      }
      strip.innerHTML = risers.slice(0, 6).map((r) => `
        <button type="button" class="btn xs v43-riser-jump" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}" title="${esc(r.medium)} ${esc(r.speed)}" style="background:var(--panel);border-color:var(--accent)">
          🏢 ${esc(r.fromFloor)} → ${esc(r.toFloor)}: <b>${esc(r.toLabel)}</b> ↗
        </button>`).join("");
      strip.querySelectorAll(".v43-riser-jump").forEach((b) => {
        b.addEventListener("click", () => jumpToFloorNode(b.dataset.floor, b.dataset.nid));
      });
    } catch (_) {}
  }

  async function openRisersModal() {
    const m = openModal("v43-risers-modal", `🏢 ${esc(t("v43RisersTitle", "Multi-Floor & Multi-Building Riser Links"))}`, `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`);
    const body = m.querySelector(".modal-card > div:last-child");
    const refresh = async () => {
      try {
        const d = await fetchJson("/api/v43/risers");
        const nodeOpts = (d.nodes || []).map((n) => `<option value="${esc(n.id)}">${esc(n.label)}${n.floor ? ` (${esc(n.floor)})` : ""}</option>`).join("");
        const rows = (d.risers || []).map((r) => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:6px;background:var(--surface,var(--panel-2))">
            <div style="font-size:12px">
              <b>${esc(r.label || `${r.fromFloor} ↔ ${r.toFloor}`)}</b>
              ${r.auto ? `<span class="badge">Auto</span>` : ""}
              <div class="hint" style="font-size:11px">${esc(r.fromLabel)} (${esc(r.fromFloor)}) ⇄ ${esc(r.toLabel)} (${esc(r.toFloor)}) · ${esc(r.medium)} ${esc(r.speed)}</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.fromFloor)}" data-nid="${esc(r.fromNodeId)}">↗ ${esc(r.fromFloor)}</button>
              <button type="button" class="btn xs v43-r-go" data-floor="${esc(r.toFloor)}" data-nid="${esc(r.toNodeId)}">↗ ${esc(r.toFloor)}</button>
              ${r.auto ? "" : `<button type="button" class="btn xs danger v43-r-del" data-id="${esc(r.id)}">✕</button>`}
            </div>
          </div>`).join("") || `<div class="hint">${esc(t("v43RisersEmpty", "No vertical riser links defined yet. Add a riser below to jump between floors or buildings."))}</div>`;

        body.innerHTML = `
          <div class="hint" style="margin-bottom:10px">${esc(t("v43RisersSub", "Connect core switches and routers across floors or buildings with 1-click vertical riser portal jumps."))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:8px">
            <select id="v43-r-from" style="padding:5px">${nodeOpts}</select>
            <select id="v43-r-to" style="padding:5px">${nodeOpts}</select>
            <input id="v43-r-ff" type="text" placeholder="${esc(t("v43RiserFromFl", "From Floor / Building (e.g. Floor 1)"))}" style="padding:5px" />
            <input id="v43-r-tf" type="text" placeholder="${esc(t("v43RiserToFl", "To Floor / Building (e.g. Floor 2)"))}" style="padding:5px" />
            <input id="v43-r-med" type="text" value="10G SFP+ Fiber" placeholder="Medium" style="padding:5px" />
            <div style="display:flex;gap:6px">
              <input id="v43-r-spd" type="text" value="10 Gbps" placeholder="Speed" style="flex:1;padding:5px" />
              <button type="button" class="btn xs primary" id="v43-r-add">＋ ${esc(t("v43RiserAdd", "Add Riser"))}</button>
            </div>
          </div>
          <div id="v43-r-msg" class="hint" style="margin-bottom:6px"></div>
          ${rows}
        `;
        body.querySelector("#v43-r-add")?.addEventListener("click", async () => {
          const msg = body.querySelector("#v43-r-msg");
          try {
            await fetchJson("/api/v43/risers", {
              method: "POST",
              headers: adminHeaders(),
              body: JSON.stringify({
                fromNodeId: body.querySelector("#v43-r-from")?.value,
                toNodeId: body.querySelector("#v43-r-to")?.value,
                fromFloor: body.querySelector("#v43-r-ff")?.value || "Floor 1",
                toFloor: body.querySelector("#v43-r-tf")?.value || "Floor 2",
                medium: body.querySelector("#v43-r-med")?.value || "10G SFP+ Fiber",
                speed: body.querySelector("#v43-r-spd")?.value || "10 Gbps",
              }),
            });
            refresh();
            renderMapRiserStrip();
          } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
        });
        body.querySelectorAll(".v43-r-del").forEach((b) => b.addEventListener("click", async () => {
          await fetchJson("/api/v43/risers/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          refresh();
          renderMapRiserStrip();
        }));
        body.querySelectorAll(".v43-r-go").forEach((b) => b.addEventListener("click", () => {
          m.remove();
          jumpToFloorNode(b.dataset.floor, b.dataset.nid);
        }));
      } catch (e) { body.innerHTML = `<div class="hint">⚠ ${esc(trMsg(e.message))}</div>`; }
    };
    refresh();
  }

  // ── 4. PWA Mobile Quick-Actions & Web Push Card (Settings > Alerts/Backups)
  async function renderPushCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-push-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-push-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "backups";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v43/push/config");
      const mobileUrl = `${window.location.origin}/mobile`;
      card.innerHTML = `
        <div class="settings-card-head">
          <h2>📱 ${esc(t("v43PushTitle", "PWA Mobile Quick-Actions & Web Push"))}</h2>
          <a href="/mobile" target="_blank" rel="noopener" class="btn xs">📱 ${esc(t("v43OpenMobile", "Open /mobile"))} ↗</a>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43PushSub", "Install LAN NOC on your phone home screen for 1-tap WoL, Smart Plugs, Flows & instant browser push alerts."))}</div>
        <div style="display:grid;gap:7px;font-size:12px">
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <code style="font-size:11px;padding:3px 7px;border-radius:6px;background:var(--surface,var(--panel-2))">${esc(mobileUrl)}</code>
            <button type="button" class="btn xs" id="v43-push-copy">📋</button>
          </div>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-crit" ${d.notifyCriticalOffline ? "checked" : ""} /> ${esc(t("v43PushCrit", "Push on Critical Device Offline"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-flow" ${d.notifyFlowTrigger ? "checked" : ""} /> ${esc(t("v43PushFlow", "Push on Inbound Flow Webhook Trigger"))}</label>
          <label style="display:flex;align-items:center;gap:7px"><input type="checkbox" id="v43-p-arp" ${d.notifyRogueArp ? "checked" : ""} /> ${esc(t("v43PushArp", "Push on Rogue ARP / MAC Flap"))}</label>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-p-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <button type="button" class="btn xs" id="v43-p-perm">🔔 ${esc(t("v43PushEnable", "Enable Browser Alerts"))}</button>
            <button type="button" class="btn xs" id="v43-p-test">🧪 ${esc(t("v43PushTest", "Send Test Push"))}</button>
          </div>
          <div id="v43-p-msg" class="hint" style="font-size:11.5px"></div>
        </div>
      `;
      card.querySelector("#v43-push-copy")?.addEventListener("click", (e) => copyText(mobileUrl, e.currentTarget));
      card.querySelector("#v43-p-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          await fetchJson("/api/v43/push/config", {
            method: "POST",
            headers: adminHeaders(),
            body: JSON.stringify({
              notifyCriticalOffline: card.querySelector("#v43-p-crit")?.checked,
              notifyFlowTrigger: card.querySelector("#v43-p-flow")?.checked,
              notifyRogueArp: card.querySelector("#v43-p-arp")?.checked,
            }),
          });
          if (msg) msg.textContent = "✓ " + t("v43PushSaved", "Push alert preferences saved");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-p-perm")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        if (!("Notification" in window)) { if (msg) msg.textContent = "Browser notifications not supported"; return; }
        const perm = await Notification.requestPermission();
        if (perm === "granted") {
          await fetchJson("/api/v43/push/config", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ enabled: true, subscription: { endpoint: "browser://" + (navigator.userAgent || "desktop").slice(0, 48) }, ua: navigator.userAgent }) }).catch(() => {});
          if (msg) msg.textContent = "✓ " + t("v43PushPermOk", "Browser push alerts enabled");
        } else if (msg) {
          msg.textContent = `Permission: ${perm}`;
        }
      });
      card.querySelector("#v43-p-test")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-p-msg");
        try {
          const r = await fetchJson("/api/v43/push/test", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ title: "LAN NOC Alert", message: "Web Push & Mobile Quick-Actions test OK!" }) });
          if (window.Notification && Notification.permission === "granted") {
            try { new Notification(r.event.title, { body: r.event.message }); } catch (_) {}
          }
          if (msg) msg.textContent = "✓ " + t("v43PushTestSent", "Test push alert recorded");
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
    } catch (_) {}
  }

  function openMobileQuickActions() {
    window.open("/mobile", "_blank", "noopener");
  }

  // ── 5. Unified Report Center inside Settings > Alerts, Backups & Reports ─
  function mountUnifiedReportCenter() {
    // Replaced by the report library in the same card (lannoc-v57.js), which has every report plus schedules.
    if (document.getElementById("p17-reports-center") || window.LanMapV57) { document.getElementById("v43-report-center")?.remove(); return; }
    const repCard = document.getElementById("btn-send-report-now")?.closest?.(".settings-card");
    if (!repCard || document.getElementById("v43-report-center")) return;
    const box = document.createElement("div");
    box.id = "v43-report-center";
    box.style.cssText = "margin-top:12px;padding-top:10px;border-top:1px solid var(--border)";
    box.innerHTML = `
      <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("barChart", 14, false) : ""}${esc(t("v43RepCenterTitle", "Unified Report & Export Center"))}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <a href="/api/v40/exec-report" target="_blank" rel="noopener" class="btn xs" style="text-decoration:none">📄 ${esc(t("v40ExecRepBtn", "Exec Report"))}</a>
        <button type="button" class="btn xs" id="v43-rep-health">🩺 ${esc(t("healthReportBtn", "Health Report"))}</button>
        <button type="button" class="btn xs" id="v43-rep-binder">📘 ${esc(t("v43RepBinder", "Runbook Binder (PDF)"))}</button>
        <a href="/api/v40/assets.csv" download class="btn xs" style="text-decoration:none">📋 ${esc(t("v43RepAssetsCsv", "Asset Register (CSV)"))}</a>
        <a href="/api/v44/compliance-pack" download class="btn xs" style="text-decoration:none">📦 ${esc(t("v44CompPackBtn", "Compliance & MSP Audit Pack (ZIP)"))}</a>
      </div>
    `;
    const msg = repCard.querySelector("#set-reports-msg");
    if (msg) repCard.insertBefore(box, msg);
    else repCard.appendChild(box);
    box.querySelector("#v43-rep-health")?.addEventListener("click", () => document.getElementById("btn-health-report")?.click());
    box.querySelector("#v43-rep-binder")?.addEventListener("click", () => (window.LanMapV29?.openPrintableBinder ? window.LanMapV29.openPrintableBinder() : document.getElementById("btn-v29-binder")?.click()));
  }

  function refreshAll() {
    renderFlowWebhooksCard();
    renderSecretsCard();
    renderPushCard();
    renderMapRiserStrip();
    mountUnifiedReportCenter();
  }

  window.LanMapV43 = {
    openRisersModal,
    openMobileQuickActions,
    renderFlowWebhooksCard,
    refreshLanguage: refreshAll,
  };

  async function updateDevVersionBadge() {
    try {
      const h = await fetchJson("/api/ping");
      const branch = String(h.buildBranch || "").trim();
      const sha = String(h.buildSha || "").trim();
      const ver = String(h.version || "3.7.0").trim();
      const isDev = branch === "dev" || (branch && branch !== "main" && branch !== "master" && !/^v?\d+\.\d+/.test(branch) && branch !== "HEAD");
      const badge = document.getElementById("app-version-badge");
      if (badge && isDev) {
        badge.textContent = sha ? `v${ver} ${branch} · ${sha}` : `v${ver} ${branch}`;
        badge.title = `LAN NOC v${ver} (${branch}${sha ? ` @ ${sha}` : ""})`;
        badge.style.borderColor = "var(--amber, #f59e0b)";
        badge.style.color = "var(--amber, #fbbf24)";
        badge.style.background = "rgba(217, 119, 6, 0.14)";
        badge.style.fontWeight = "700";
        badge.style.opacity = "1";
      }
    } catch (_) {}
  }

  function boot() {
    updateDevVersionBadge();
    setTimeout(refreshAll, 500);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderSecretsCard(); renderPushCard(); mountUnifiedReportCenter(); }, 120));
    document.getElementById("tab-map")?.addEventListener("click", () => setTimeout(renderMapRiserStrip, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
