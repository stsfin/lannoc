/* Z9 Control Center — The war room for a larger outage: the card on Audit. The note over the map is in z9-warroom-note.js. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, postJson, loadOrSay, drawCard, moreRows, askDelete, onClick, errorFrom, saveFile, serverText } = window.Z9Core;

  async function mountWarRoomCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v53-warroom-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v53-warroom-card";
      card.className = "stats-chart-card full-span";
      grid.prepend(card);
    }
    await refreshWarRoomCard(card);
  }

  async function refreshWarRoomCard(card, fresh) {
    if (!card) return;
    const d = await loadOrSay(card, `${ico("alert", 15)} ${esc(t("toolsWrTitle", "Live Incident War Room (Multi-User)"))}`, "/api/v53/warroom", () => refreshWarRoomCard(card));
    if (!d) return;
    window.Z9WarRoomNote.draw(d);

    const nodes = window.Z9App?.getData?.()?.nodes || [];
    const nodeOpts = nodes.map((n) => `<option value="${esc(n.id)}" data-lbl="${esc(n.label || n.id)}">${esc(n.label || n.id)}</option>`).join("");
    const inc = d.incident;
    const locksHtml = (d.locks || []).map((l) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid #f59e0b;border-radius:7px;font-size:11.5px">
        <span>🔒 <b>${esc(l.nodeLabel)}</b> — ${window.Z9People.tag(l.owner)} (${esc(l.action)}, ${l.remainingSec}s)</span>
        <button type="button" class="btn xs" data-wr-unlock="${esc(l.nodeId)}">🔓 ${esc(t("warRoomUnlock", "Unlock"))}</button>
      </div>`).join("");
    const notesHtml = (d.notes || []).slice(0, 8).map((n) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;gap:8px">
        <span>📌 <b>${esc(n.nodeLabel)}</b>: ${esc(n.text)} <small class="hint">· ${window.Z9People.tag(n.author)} ${(n.ts || "").slice(11, 16)}</small></span>
        <button type="button" class="btn xs" data-wr-delnote="${esc(n.id)}" data-name="${esc(n.text)}">✕</button>
      </div>`).join("") + moreRows((d.notes || []).length, 8);

    drawCard(card, `
      <div class="v24-head" style="margin-bottom:6px">
        <h3 style="display:inline-flex;align-items:center;gap:6px">${ico("alert", 15)} ${esc(t("toolsWrTitle", "Live Incident War Room (Multi-User)"))} ${d.active ? `<span class="badge" style="background:#dc2626;color:#fff">${esc(t("warRoomActive", "ACTIVE"))} · ${esc(inc?.owner || "Admin")}</span>` : `<span class="badge">${esc(t("warRoomStandby", "STANDBY"))}</span>`}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <label style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;color:var(--muted)" title="${esc(t("warRoomEngineerTip", "Your name shown on incident ownership, device locks, and pinned War Room notes"))}">
            <span style="display:inline-flex;align-items:center;gap:4px">${ico("user", 13)} ${esc(t("warRoomEngineerLbl", "Engineer"))}:</span>
            <input id="v53-wr-actor" type="text" value="${esc(localStorage.getItem("lannoc_wr_actor") || "Admin")}" placeholder="${esc(t("warRoomEngineerPh", "Your name"))}" style="width:120px" />
          </label>
          ${d.active
            ? `<button type="button" class="btn xs" id="v53-wr-claim" style="display:inline-flex;align-items:center;gap:4px">${ico("user", 12)} ${esc(t("warRoomClaimBtn", "Claim Ownership"))}</button>
               <button type="button" class="btn xs primary" id="v53-wr-resolve" style="display:inline-flex;align-items:center;gap:4px">${ico("check", 12)} ${esc(t("warRoomResolveBtn", "Resolve Incident"))}</button>`
            : `<input id="v53-wr-title" type="text" placeholder="${esc(t("warRoomTitlePh", "Outage title (e.g. Core Switch Down)"))}" style="width:210px" />
               <button type="button" class="btn xs danger" id="v53-wr-open" style="display:inline-flex;align-items:center;gap:4px">${ico("alert", 12)} ${esc(t("warRoomOpenBtn", "Open War Room"))}</button>`}
          ${d.active || (d.history || []).length ? `<button type="button" class="btn xs" data-wr-report="md" title="${esc(t("flowBlkPostmortem", "Post-Mortem Report"))}" style="display:inline-flex;align-items:center;gap:4px">${ico("fileText", 12)} Markdown</button>
          <button type="button" class="btn xs" data-wr-report="html" title="${esc(t("flowBlkPostmortem", "Post-Mortem Report"))}" style="display:inline-flex;align-items:center;gap:4px">${ico("printer", 12)} ${esc(t("commonBillPrint", "Print / PDF"))}</button>` : ""}
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("toolsWrHint", "Coordinate active outages across multiple engineers: assign incident ownership, lock switches/routers to prevent simultaneous reboots, and pin live War Room notes directly onto affected Map nodes."))}</p>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px">
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("lock", 13)} ${esc(t("warRoomLocksHdr", "Device Action Collision Locks (Anti-Double-Reboot)"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-lock-node" class="btn xs" style="flex:1">${nodeOpts}</select>
            <input id="v53-wr-lock-act" type="text" value="${esc(t("warRoomDefaultAct", "Reboot / Maintenance"))}" style="width:135px" />
            <button type="button" class="btn xs danger" id="v53-wr-lock-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("lock", 12)} ${esc(t("warRoomLockBtn", "Lock (5m)"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${locksHtml || `<div class="hint" style="font-size:11px">${esc(t("warRoomNoLocks", "No devices currently locked."))}</div>`}</div>
        </div>
        <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px;display:inline-flex;align-items:center;gap:6px">${ico("pin", 13)} ${esc(t("warRoomNotesHdr", "Pinned Map-Node War Room Notes"))}</div>
          <div class="v24-row" style="margin-bottom:6px;gap:6px">
            <select id="v53-wr-note-node" class="btn xs" style="width:140px"><option value="">—</option>${nodeOpts}</select>
            <input id="v53-wr-note-txt" type="text" placeholder="${esc(t("warRoomNotePh", "Pin live status note onto node…"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v53-wr-note-btn" style="display:inline-flex;align-items:center;gap:4px">${ico("pin", 12)} ${esc(t("warRoomPinBtn", "Pin"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">${notesHtml || `<div class="hint" style="font-size:11px">${esc(t("warRoomNoNotes", "No War Room notes pinned yet."))}</div>`}</div>
        </div>
      </div>
      <div id="v53-wr-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `, fresh);

    const getActor = () => {
      const a = card.querySelector("#v53-wr-actor")?.value?.trim() || "Admin";
      try { localStorage.setItem("lannoc_wr_actor", a); } catch (_) {}
      return a;
    };
    const msg = card.querySelector("#v53-wr-msg");
    const WM = "#v53-wr-msg";
    const incident = (action, more) => async () => {
      await postJson("/api/v53/warroom/incident", { action, owner: getActor(), ...(more ? more() : {}) }, authHeaders());
      await refreshWarRoomCard(card, true);
    };
    onClick(card, card.querySelector("#v53-wr-open"), WM, incident("open", () => ({ title: card.querySelector("#v53-wr-title")?.value?.trim() || t("wrOutage", "Network outage") })));
    onClick(card, card.querySelector("#v53-wr-claim"), WM, incident("claim"));
    onClick(card, card.querySelector("#v53-wr-resolve"), WM, incident("resolve"));
    const picked = (sel) => { const el = card.querySelector(sel); return { nodeId: el?.value || "", nodeLabel: el?.selectedOptions?.[0]?.dataset?.lbl || el?.value || "" }; };
    onClick(card, card.querySelector("#v53-wr-lock-btn"), WM, async () => {
      await postJson("/api/v53/warroom/lock", { ...picked("#v53-wr-lock-node"), owner: getActor(), action: card.querySelector("#v53-wr-lock-act")?.value?.trim(), ttlSec: 300 }, authHeaders());
      await refreshWarRoomCard(card, true);
    });
    card.querySelectorAll("[data-wr-unlock]").forEach((b) => onClick(card, b, WM, async () => {
      const unlock = (force) => postJson("/api/v53/warroom/unlock", { nodeId: b.dataset.wrUnlock, owner: getActor(), force }, authHeaders());
      try { await unlock(false); } catch (e) {
        if (e.key !== "wrLocked") throw e;
        const ask = `${e.message} ${t("wrLockAnyway", "Do it anyway?")}`;
        if (!(window.Z9UI?.confirm ? await window.Z9UI.confirm(ask, { danger: true }) : window.confirm(ask))) return;
        await unlock(true);
      }
      await refreshWarRoomCard(card, true);
    }));
    onClick(card, card.querySelector("#v53-wr-note-btn"), WM, async () => {
      await postJson("/api/v53/warroom/note", { ...picked("#v53-wr-note-node"), author: getActor(), text: card.querySelector("#v53-wr-note-txt")?.value?.trim() || "" }, authHeaders());
      await refreshWarRoomCard(card, true);
    });
    card.querySelectorAll("[data-wr-report]").forEach((b) => {
      b.addEventListener("click", async () => {
        const fmt = b.dataset.wrReport;
        const page = fmt === "html" ? window.open("", "_blank") : null;  // before the wait, or the browser blocks it
        try {
          const r = await fetch(`/api/v63/warroom/postmortem?format=${fmt}`, { headers: authHeaders() });
          if (!r.ok) throw errorFrom(await r.json().catch(() => null), r.status);
          const blob = await r.blob();
          if (page) page.location = URL.createObjectURL(blob);
          else saveFile("z9-incident-postmortem.md", blob);
        } catch (e) { page?.close(); if (msg) msg.textContent = e.message; }
      });
    });
    card.querySelectorAll("[data-wr-delnote]").forEach((b) => onClick(card, b, WM, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await postJson("/api/v53/warroom/note/delete", { id: b.dataset.wrDelnote }, authHeaders());
      await refreshWarRoomCard(card, true);
    }));
  }

  function boot() {
    mountWarRoomCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountWarRoomCard);
    window.addEventListener("z9:signed-in", mountWarRoomCard);
    window.addEventListener("z9:langchange", mountWarRoomCard);
  }

  boot();
})();
