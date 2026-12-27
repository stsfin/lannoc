/* Z9 Control Center — The card that shows who is at home, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, statsCard, onClick, askDelete } = window.LanMapCore;

  async function mountPresenceCard() {
    const card = statsCard("stats-grid", "v49-presence-card");
    if (!card) return;
    let d = { homeCount: 0, totalCount: 0, members: [], events: [] };
    let failed = "";
    try { d = await fetchJson("/api/v49/presence"); } catch (e) { failed = `⚠ ${e.message}`; }
    const rows = (d.members || []).map((m) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <span>
          <b style="color:${m.isHome ? "var(--green)" : "var(--muted)"}">●</b>
          <b>${esc(m.name)}</b> <span class="hint">${m.device && m.device !== "Phone" ? `${esc(m.device)} ` : ""}(${esc(m.ip || m.mac)})</span>
        </span>
        <div style="display:flex;align-items:center;gap:5px">
          <span class="badge">${Math.round(m.minutesToday || 0)}m</span>
          <button type="button" class="btn xs v49-pr-pause" data-id="${esc(m.id)}" data-paused="${m.paused ? "1" : "0"}" title="${esc(t("v49PresPauseTip", "Pause or continue counting the time. This does not block the device."))}">${m.paused ? "▶" : "⏸"}</button>
          <button type="button" class="btn xs v49-pr-del" data-id="${esc(m.id)}">✕</button>
        </div>
      </div>
    `).join("");
    const evs = (d.events || []).slice(0, 4).map((e) => `<div class="hint" style="font-size:10.5px">${esc(e.ts)} · ${esc(e.name)} ${e.event === "arrived" ? `🏠 ${esc(t("v49PresArrived", "arrived"))}` : `🚪 ${esc(t("v49PresLeft", "left"))}`}</div>`).join("");
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🏠 ${esc(t("v49PresTitle", "Family / Presence & Screen-Time"))} <span class="badge">${d.homeCount}/${d.totalCount}</span></h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs primary" id="v49-pr-add">＋</button>
          <button type="button" class="btn xs" id="v49-pr-ref">↻</button>
        </div>
      </div>
      <div style="max-height:140px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint">${esc(failed || t("v49PresEmpty", "Add a phone/laptop IP or MAC to see arrivals, departures and the time spent on the home network each day."))}</div>`}</div>
      ${evs}
      <div class="hint" id="v49-pr-msg"></div>
    `;
    card.querySelector("#v49-pr-ref")?.addEventListener("click", mountPresenceCard);
    onClick(card, "#v49-pr-add", "#v49-pr-msg", async () => {
      const said = [];
      for (const [key, english] of [["v49PresPromptName", "Person / Member name:"], ["v49PresPromptIp", "Device IP (optional if MAC set):"], ["v49PresPromptMac", "Device MAC (optional if IP set):"], ["v49PresPromptHa", "Home Assistant Webhook URL (optional):"]]) {
        const answer = await window.LanMapUI.prompt(t(key, english), "", { title: t("v49PresTitle", "Family / Presence & Screen-Time") });
        if (answer == null || (!said.length && !answer.trim())) return;
        said.push(answer.trim());
      }
      const [name, ip, mac, haWebhookUrl] = said;
      await postJson("/api/v49/presence/members", { name, ip, mac, haWebhookUrl }, authHeaders());
      mountPresenceCard();
    });
    const eachButton = (sel, fn) => card.querySelectorAll(sel).forEach((b) => b.addEventListener("click", async () => {
      try { if (await fn(b) !== false) mountPresenceCard(); } catch (e) { card.querySelector("#v49-pr-msg").textContent = `⚠ ${e.message}`; }
    }));
    eachButton(".v49-pr-pause", (b) => postJson("/api/v49/presence/pause", { id: b.dataset.id, paused: b.dataset.paused !== "1" }, authHeaders()));
    eachButton(".v49-pr-del", async (b) => {
      if (!(await askDelete(d.members.find((m) => m.id === b.dataset.id)?.name || ""))) return false;
      return postJson("/api/v49/presence/members", { deleteId: b.dataset.id }, authHeaders());
    });
  }

  function boot() {
    mountPresenceCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountPresenceCard);
    window.addEventListener("lanmap:signed-in", mountPresenceCard);
    window.addEventListener("lanmap:langchange", mountPresenceCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
