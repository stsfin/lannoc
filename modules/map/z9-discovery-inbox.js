/* Z9 Control Center — The window with the devices that were found but are not on the map. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast, openModal } = window.LanMapCore;

  async function openDiscoveryInboxModal() {
    let d;
    try { d = await fetchJson("/api/v42/inbox"); } catch (e) { toast(e.message, "err"); return; }
    const items = d.items || [];
    const svgI = (n, sz = 14) => (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : "");
    const m = openModal("v42-inbox-modal", `${svgI("inbox", 15)} ${esc(t("v42InboxTitle", "Discovered Devices Inbox"))} (${d.total || 0})`, (items.length ? items.map((it) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span><b>${esc(it.ip)}</b> · <code>${esc(it.mac)}</code></span>
        <button type="button" class="btn xs v42-inb-ign" data-k="${esc(it.mac)}">✕ ${esc(t("v47IgnoreBtn", "Ignore"))}</button>
      </div>
    `).join("") : `<div class="hint" style="display:flex;align-items:center;gap:6px">${svgI("check", 14)}<span>${esc(t("v42InboxEmpty", "No unplaced LAN devices waiting in the inbox!"))}</span></div>`) + (d.ignoredCount ? `<div><button type="button" class="btn xs" id="v42-inb-reset">${esc(t("resetIgnored", "↺ Reset Ignored"))} (${d.ignoredCount})</button></div>` : ""));
    const ignore = async (body) => {
      try { await fetchJson("/api/v42/inbox/ignore", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) }); } catch (e) { toast(e.message, "err"); return; }
      openDiscoveryInboxModal();
    };
    m.querySelector("#v42-inb-reset")?.addEventListener("click", () => ignore({ reset: true }));
    m.querySelectorAll(".v42-inb-ign").forEach((b) => b.addEventListener("click", () => ignore({ key: b.dataset.k })));
  }

  window.LanMapInbox = { open: openDiscoveryInboxModal };
})();
