/* Z9 Control Center — Several technicians in one live session: joining it from the session log, and the line that shows who else is there (z9_live_guests.py). */
(() => {
  "use strict";

  const { t, esc, toast, postJson, postConfirmed } = window.Z9Core;
  const API = "/api/v56/rmm-agent/";

  // The session of an entry of the session log, or null when the technician did not confirm.
  async function join(entry) {
    const url = `${API}${entry.kind}/join`, label = `${t("lgJoin", "Join")} (${entry.hostname || entry.agent_id})`;
    if (!(await window.ensureRmmStepUp(label, url))) return null;
    return (await postConfirmed(url, { session_id: entry.id }, label))?.session || null;
  }

  // The line in host. kind: "rd" or "pty"; who(): the session and the key of this page. Returns update(answer of a poll).
  function line(host, kind, who) {
    host.style.cssText += ";align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px";
    let drawn = "", watched = null;
    host.addEventListener("click", async (ev) => {
      const b = ev.target.closest("[data-lg]");
      if (!b) return;
      b.disabled = true;
      try { await postJson(`${API}${kind}/guest`, { ...who(), guest: b.dataset.guest, control: b.dataset.lg === "let", remove: b.dataset.lg === "remove" }); }
      catch (e) { b.disabled = false; toast(e.message, "err"); }
    });
    return (p) => {
      if (!Array.isArray(p.people)) return;
      if (p.guest && watched && !p.watching) toast(t("lgNowMay", "{name} lets you use this session too.", { name: p.operator }), "ok");
      watched = p.watching;
      const now = JSON.stringify([p.people, p.guest, p.watching, p.operator]);
      if (now === drawn) return;
      drawn = now;
      host.hidden = !p.people.length;
      host.style.display = p.people.length ? "flex" : "none";
      const others = p.guest ? `<strong>${esc(p.operator)}</strong>` : p.people.map((g) => `
        <span style="display:inline-flex;align-items:center;gap:4px"><strong>${esc(g.name)}</strong>
          <button type="button" class="btn xs" data-lg="${g.control ? "take" : "let"}" data-guest="${esc(g.id)}">${esc(g.control ? t("lgTake", "Only let them watch") : t("lgLet", "Let them use it"))}</button>
          <button type="button" class="btn xs" data-lg="remove" data-guest="${esc(g.id)}">${esc(t("lgRemove", "Send out"))}</button></span>`).join("");
      host.innerHTML = `${p.guest ? `<span class="v24-pill ${p.watching ? "warn" : "ok"}">${esc(p.watching ? t("lgWatching", "Only watching") : t("lgMayUse", "You can use it too"))}</span>` : ""}
        <span class="hint" style="margin:0">${esc(t("lgAlso", "Also here:"))}</span> ${others}`;
    };
  }

  window.Z9LiveGuests = { join, line };
})();
