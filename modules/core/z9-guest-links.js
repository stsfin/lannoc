/* Z9 Control Center — Guest links: addresses that show the map without a sign-in and without changing anything, and the page that they open (?guest=…). */
(() => {
  "use strict";

  const { t, esc, press, copyText, fetchJson } = window.LanMapCore;
  const { addBox, boxHead, redText, loadingText, get, post } = window.LanMapNocSuite;
  const PATH = "/api/noc/guest-tokens";

  function showBanner(text) {
    const banner = document.createElement("div");
    banner.className = "nocp-ro-banner";
    banner.textContent = text;
    document.body.appendChild(banner);
  }

  // The page of a guest: nothing on it can be changed. The server refuses changes too, whatever the page shows.
  async function initGuestMode() {
    const guest = new URLSearchParams(window.location.search).get("guest");
    if (!guest) return;
    window.LanMapViewLock.setViewReadOnly();
    document.body.classList.add("nocp-readonly");
    let valid = true;
    try { valid = (await fetchJson(`/api/noc/guest/check?guest=${encodeURIComponent(guest)}`)).readOnly !== false; } catch (_) {}
    showBanner(valid ? t("readOnlyGuestBanner", "Read-Only Guest Mode — editing, credentials, and control actions are disabled")
      : t("guestLinkOver", "This guest link has ended or was revoked. Ask for a new one."));
  }
  window.addEventListener("DOMContentLoaded", initGuestMode);

  const day = (sec) => window.LanMapI18n.formatTs(sec);
  const linkEnd = (tk) => (!tk.endsTs ? t("guestNoEnd", "No end date")
    : tk.ended ? t("guestEnded", "Ended {when}", { when: day(tk.endsTs) }) : t("guestUntil", "Works until {when}", { when: day(tk.endsTs) }));

  const rowHtml = (tk, i) => `<tr><td>${esc(tk.label)}</td><td><code>${esc(tk.preview)}</code></td><td><span class="${tk.ended ? "badge warn" : "hint"}">${esc(linkEnd(tk))}</span></td><td class="hint">${esc(tk.usedTs ? t("guestUsed", "Last used {when}", { when: day(tk.usedTs) }) : t("guestUnused", "Not used yet"))}</td><td><button type="button" class="btn xs nocp-gt-rev" data-idx="${i}">${esc(t("revokeBtn", "Revoke"))}</button></td></tr>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("key", t("guestLinksTitle", "RBAC / Read-Only Guest Share Links"), t("guestLinksDesc", "Create revocable, strictly read-only shareable URLs for family TVs, clients, or managers without giving them admin PIN access."))}
      <div class="nocp-row">
        <input type="text" id="nocp-gt-label" required placeholder="${esc(t("guestLabelPh", "Label (e.g. Family TV)"))}" />
        <select id="nocp-gt-days" title="${esc(t("guestDays", "How long the link works"))}" aria-label="${esc(t("guestDays", "How long the link works"))}">${[7, 30, 90, 365].map((n) => `<option value="${n}" ${n === 30 ? "selected" : ""}>${esc(t("ipamDays", "{n} days", { n }))}</option>`).join("")}<option value="0">${esc(t("guestNoEnd", "No end date"))}</option></select>
        <button type="button" class="btn primary xs" id="nocp-gt-create">${esc(t("createGuestLinkBtn", "Generate Read-Only Link"))}</button>
      </div>
      <div id="nocp-gt-created"></div>
      <div id="nocp-gt-list">${loadingText()}</div>
    `;
    const q = (sel) => box.querySelector(sel);

    async function showLinks() {
      const el = q("#nocp-gt-list");
      let tokens;
      try { tokens = (await get(PATH)).tokens || []; } catch (e) { el.innerHTML = redText(e.message); return; }
      el.innerHTML = tokens.length ? `<table class="nocp-table"><tbody>${tokens.map(rowHtml).join("")}</tbody></table>`
        : `<span class="hint">${esc(t("noGuestTokens", "No active guest links."))}</span>`;
      el.querySelectorAll(".nocp-gt-rev").forEach((b) => press(b, async () => {
        const tk = tokens[Number(b.dataset.idx)];
        if (!(await window.LanMapUI.confirm(t("guestRevokeAsk", "Revoke the link “{name}”? Whoever uses it can no longer open the map.", { name: tk.label }), { danger: true }))) return;
        await post(PATH, { action: "revoke", id: tk.id });
        await showLinks();
      }));
    }
    showLinks();

    press(q("#nocp-gt-create"), async () => {
      const label = q("#nocp-gt-label");
      if (!label.reportValidity()) return;
      const d = await post(PATH, { action: "create", label: label.value.trim(), days: Number(q("#nocp-gt-days").value) });
      const url = `${window.location.origin}${window.location.pathname}?guest=${encodeURIComponent(d.token)}`;
      q("#nocp-gt-created").innerHTML = `<div class="nocp-disclaimer">${esc(t("copyGuestLinkOnce", "Copy this read-only link now (shown once):"))} <br><code>${esc(url)}</code> <button type="button" class="btn xs">${esc(t("v43WhCopyUrl", "Copy URL"))}</button></div>`;
      q("#nocp-gt-created button").onclick = () => copyText(url);
      label.value = "";
      await showLinks();
    });
  }

  addBox("views", 20, draw);

  window.LanMapHelp.registerTopic("guest", "v90HelpTGuest", "Read-only view", [["v90HelpGuest1", "You opened a read-only link: you can look at the map, its history and the racks, but you cannot change anything."], ["v90HelpGuest2", "Ask whoever runs this Z9 Control Center for an account or the Admin PIN if you need to make changes."]]);
})();
