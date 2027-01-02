/* Z9 Control Center — The box Runbook, Layer-1 & Quick Launch in the device panel, the QR label of a device, and the address ?node= that such a label opens. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, nodeIp, urlHost, qrSvg, toast } = window.Z9Core;

  function openQrLabelModal(node) {
    document.getElementById("v25-qr-modal")?.remove();
    const ip = nodeIp(node);
    const l1 = node.layer1 || {};
    const url = `${location.origin}${location.pathname}?node=${encodeURIComponent(node.id)}`;
    const code = qrSvg(url, 156);
    const modal = document.createElement("div");
    modal.id = "v25-qr-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:2600;background:rgba(2,6,23,0.72);display:flex;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;padding:18px 20px;max-width:420px;width:100%;box-shadow:0 24px 60px rgba(0,0,0,0.6)">
        <div class="v24-head" style="margin-bottom:12px">
          <h3>🏷 ${esc(t("devRunbookQrLabelTitle", "QR Device & Cable Label"))}</h3>
          <button type="button" class="btn xs" id="v25-qr-close">✕</button>
        </div>
        <div id="v25-qr-print-area" style="background:#fff;color:#0f172a;border-radius:10px;padding:14px;display:flex;gap:14px;align-items:center">
          <div style="flex-shrink:0">${code}</div>
          <div style="font-size:12px;line-height:1.45;word-break:break-word">
            <div style="font-size:15px;font-weight:800;margin-bottom:4px">${esc(node.label || node.id)}</div>
            ${ip ? `<div><b>IP:</b> ${esc(ip)}</div>` : ""}
            ${node.mac ? `<div><b>MAC:</b> ${esc(node.mac)}</div>` : ""}
            ${l1.cableType ? `<div><b>${esc(t("devRunbookCableTypeLbl", "Cable"))}:</b> ${esc(l1.cableType)} ${esc(l1.cableLength || "")}</div>` : ""}
            ${l1.wallJack ? `<div><b>${esc(t("devRunbookWallJackLbl", "Wall Jack"))}:</b> ${esc(l1.wallJack)}</div>` : ""}
            ${l1.patchPort ? `<div><b>${esc(t("devRunbookPatchPortLbl", "Patch Port"))}:</b> ${esc(l1.patchPort)}</div>` : ""}
          </div>
        </div>
        <div class="v24-row" style="margin-top:12px;justify-content:flex-end">
          <button type="button" class="btn primary" id="v25-qr-print">🖨 ${esc(t("devRunbookPrintLabelBtn", "Print Label"))}</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
    modal.querySelector("#v25-qr-close")?.addEventListener("click", () => modal.remove());
    modal.querySelector("#v25-qr-print")?.addEventListener("click", () => {
      const area = modal.querySelector("#v25-qr-print-area");
      const w = window.open("", "_blank", "width=460,height=320");
      if (!w) return toast(t("popupBlocked", "The browser blocked the new window. Allow pop-ups for this page and try again."), "warn");
      w.document.write(`<html><head><title>${esc(node.label || node.id)}</title><style>body{font-family:Arial,sans-serif;margin:16px}</style></head><body>${area.outerHTML}<script>window.print();<\/script></body></html>`);
      w.document.close();
    });
  }

  function enhanceInspector() {
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.Z9App?.getSelectedNode?.();
    if (!node || insp.querySelector("#v25-runbook-box")) return;

    const ip = nodeIp(node);
    const at = urlHost(ip);
    const l1 = node.layer1 || {};
    const box = document.createElement("div");
    box.id = "v25-runbook-box";
    box.className = "v24-card";
    box.style.marginTop = "12px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>📘 ${esc(t("devRunbookTitle", "Runbook, Layer-1 & Quick Launch"))}</h3>
        <span style="display:inline-flex;gap:6px;flex-wrap:wrap">${window.Z9CmdbLink.button(`device:${node.id}`)}<button type="button" class="btn xs primary" id="v25-btn-qr">🏷 ${esc(t("devRunbookQrBtn", "QR Label"))}</button></span>
      </div>
      ${ip ? `
        <div class="v24-row" style="margin-bottom:8px">
          <a class="btn xs" href="http://${esc(at)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTP</a>
          <a class="btn xs" href="https://${esc(at)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">HTTPS</a>
          <a class="btn xs" href="ssh://${esc(at)}" style="text-decoration:none">SSH</a>
          <a class="btn xs" href="rdp://full%20address=s:${esc(at)}" style="text-decoration:none">RDP</a>
          <a class="btn xs" href="vnc://${esc(at)}" style="text-decoration:none">VNC</a>
        </div>
      ` : ""}
      <div class="v24-grid" style="grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
        <input id="v25-l1-type" type="text" value="${esc(l1.cableType || "")}" placeholder="${esc(t("devRunbookCableTypePh", "Cable (Cat6A / OM4 / DAC)"))}" />
        <input id="v25-l1-len" type="text" value="${esc(l1.cableLength || "")}" placeholder="${esc(t("devRunbookCableLenPh", "Length (e.g. 2m)"))}" />
        <input id="v25-l1-jack" type="text" value="${esc(l1.wallJack || "")}" placeholder="${esc(t("devRunbookWallJackPh", "Wall Jack (e.g. W-12)"))}" />
        <input id="v25-l1-patch" type="text" value="${esc(l1.patchPort || "")}" placeholder="${esc(t("devRunbookPatchPortPh", "Patch Port (e.g. PP1-04)"))}" />
      </div>
      <textarea id="v25-runbook-txt" rows="3" style="width:100%;box-sizing:border-box;font-size:12px" placeholder="${esc(t("devRunbookPh", "Recovery notes, reset steps, warranty/serial info…"))}">${esc(node.runbook || "")}</textarea>
      <div class="v24-row" style="margin-top:6px;justify-content:space-between">
        <span class="hint" id="v25-runbook-msg"></span>
        <button type="button" class="btn xs primary" id="v25-runbook-save">💾 ${esc(t("commonSave", "Save"))}</button>
      </div>
    `;
    insp.appendChild(box);

    box.querySelector("#v25-btn-qr")?.addEventListener("click", () => openQrLabelModal(node));
    box.querySelector("#v25-runbook-save")?.addEventListener("click", async () => {
      const msg = box.querySelector("#v25-runbook-msg");
      const payload = {
        nodeId: node.id,
        runbook: box.querySelector("#v25-runbook-txt")?.value || "",
        layer1: {
          cableType: box.querySelector("#v25-l1-type")?.value || "",
          cableLength: box.querySelector("#v25-l1-len")?.value || "",
          wallJack: box.querySelector("#v25-l1-jack")?.value || "",
          patchPort: box.querySelector("#v25-l1-patch")?.value || "",
        },
      };
      try {
        const j = await fetchJson("/api/v25/runbook", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
        node.runbook = j.node.runbook;
        node.layer1 = j.node.layer1;
        const meta = window.Z9App?.getData?.()?.meta;
        if (meta && j.version === Number(meta.version || 0) + 1) meta.version = j.version;  // this page has the change already
        if (msg) msg.textContent = t("commonSavedTick", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });
  }

  function refreshLanguage() {
    document.getElementById("v25-runbook-box")?.remove();
    enhanceInspector();
  }

  function boot() {
    // Observe Inspector changes so Runbook/QR/Layer-1 panel attaches whenever a device is inspected
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v25Obs) {
      insp.dataset.v25Obs = "1";
      new MutationObserver(() => enhanceInspector()).observe(insp, { childList: true, subtree: false });
    }
    window.addEventListener("z9:langchange", refreshLanguage);
    // A scanned label opens ?node=<id>; stickers printed before v5.35 have #focus=<id>. The device is there once the map has loaded, which may take a sign-in first.
    // The label of a cable has &cable=<id> too: a connection of the map, or an entry of the cable book.
    const asked = new URLSearchParams(location.search), cable = asked.get("cable");
    const nid = asked.get("node") || new URLSearchParams(location.hash.slice(1)).get("focus") || "";
    if (!nid && !cable) return;
    const agent = nid.startsWith("rmm:") ? nid.slice(4) : ""; // an endpoint that was not on the map (z9-asset-picker.js)
    let tries = 0;
    const timer = setInterval(() => {
      const app = window.Z9App, { nodes = [], links = [] } = app?.getData?.() || {};
      const link = links.find((l) => l.id === cable), inBook = !link && cable?.startsWith("cb-") && nodes.length;
      const onMap = nodes.some((n) => n.id === nid);
      const found = link || inBook || onMap || (agent && window.Z9RmmStore?.S.agents.some((a) => a.agent_id === agent));
      if (link) {
        app.inspectNode(link.to);
        app.setSelected({ kind: "link", id: cable });
        app.render();
        app.renderInspector();
      } else if (inBook) {
        window.Z9CmdbLink.go(`cable:${cable}`);
      } else if (onMap) app.inspectNode(nid);
      else if (found) window.Z9RmmConsole.openAgent(agent);
      if (found || ++tries > 300) clearInterval(timer);
    }, 1000);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
