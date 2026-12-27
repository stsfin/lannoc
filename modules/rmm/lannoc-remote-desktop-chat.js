/* Z9 Control Center — Remote Desktop, the chat with the person at the endpoint. */
(() => {
  "use strict";

  const { t, esc, toast, fetchJson, postJson, rmmHeaders } = window.LanMapCore;

  function chat(rd) {
    const { stage } = rd;
    const drawer = document.createElement("div");
    drawer.id = "v2516-rd-chat-drawer";
    drawer.style.cssText = "display:none;width:290px;flex-shrink:0;min-height:0;max-height:100%;border:1px solid var(--border);border-radius:8px;background:var(--panel2);flex-direction:column;overflow:hidden";
    drawer.innerHTML = `
      <div style="padding:8px 10px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:600;flex-shrink:0">
        <span>${esc(t("v2516ChatTitle", "Live Support Chat"))}</span>
        <button type="button" class="btn xs" id="v2516-rd-chat-close" style="padding:1px 6px">✕</button>
      </div>
      <div id="v2516-rd-chat-list" style="flex:1;min-height:0;overflow:auto;padding:8px;display:flex;flex-direction:column;gap:6px;font-size:12px">
        <div class="hint" style="margin:0;font-size:11.5px">${esc(t("v2516ChatEmpty", "Send a message to open a native support chat popup on the user's screen."))}</div>
      </div>
      <div style="padding:8px;border-top:1px solid var(--border);display:flex;gap:6px;flex-shrink:0">
        <input id="v2516-rd-chat-inp" type="text" maxlength="1000" placeholder="${esc(t("v2516ChatPh", "Message user…"))}" style="flex:1;font-size:12px" />
        <button type="button" class="btn xs primary" id="v2516-rd-chat-send">${esc(t("v2516ChatSend", "Send"))}</button>
      </div>`;
    const home = stage.parentElement;
    home.appendChild(drawer);
    const $ = (id) => drawer.querySelector(`#v2516-rd-chat-${id}`);
    const buttons = ["v2516-rd-chat-btn", "v2516-rd-ovl-chat"].map(rd.$);
    let open = false, seen = 0, last = 0;

    // Fullscreen shows only the stage, so the chat moves into it as a panel on the right, and back on exit.
    function place() {
      const full = document.fullscreenElement === stage, to = full ? stage : home;
      if (drawer.parentElement !== to) to.appendChild(drawer);
      Object.assign(drawer.style, full
        ? { position: "absolute", top: "46px", right: "12px", bottom: "12px", zIndex: "5", maxHeight: "none", boxShadow: "0 12px 32px rgba(0,0,0,.5)" }
        : { position: "", top: "", right: "", bottom: "", zIndex: "", maxHeight: "100%", boxShadow: "" });
    }
    function badge(n) {
      rd.body.querySelectorAll(".v2516-rd-chat-badge").forEach((b) => { b.textContent = String(n); b.style.display = n ? "" : "none"; });
    }
    function show(messages) {
      const newest = Number(messages[messages.length - 1]?.seq || 0);
      if (!messages.length || newest === last) return;
      last = newest;
      $("list").innerHTML = messages.map((m) => {
        const mine = m.sender === "tech";
        return `<div style="align-self:${mine ? "flex-end" : "flex-start"};max-width:88%;padding:6px 9px;border-radius:8px;background:${mine ? "rgba(56,189,248,0.18)" : "var(--panel)"};border:1px solid ${mine ? "rgba(56,189,248,0.45)" : "var(--border)"}">
          <div style="font-size:10px;opacity:.72;margin-bottom:2px"><strong>${esc(m.author || (mine ? "IT" : t("v73TmUser", "User")))}</strong> · ${esc(window.LanMapI18n.formatTime(m.ts, { second: undefined }))}</div>
          <div style="word-break:break-word;white-space:pre-wrap">${esc(m.text)}</div>
        </div>`;
      }).join("");
      $("list").scrollTop = $("list").scrollHeight;
      if (open) seen = last;
      const unread = messages.filter((m) => m.sender === "user" && Number(m.seq || 0) > seen).length;
      badge(unread);
      if (unread) rd.showBar(); // in fullscreen: the bar with the number of new messages
    }
    function toggle(on) {
      open = on;
      drawer.style.display = open ? "flex" : "none";
      buttons.forEach((b) => b.classList.toggle("primary", open));
      if (!open) return;
      seen = last;
      badge(0);
      $("inp").focus();
    }
    async function send() {
      const text = $("inp").value.trim(), sid = rd.sid;
      if (!text) return;
      $("inp").value = "";
      try {
        await postJson(`${rd.api}chat`, { session_id: sid, text });
      } catch (e) {
        if (!$("inp").value) $("inp").value = text; // not sent: still there to try again
        toast(e.message, "err");
        return;
      }
      try { show((await fetchJson(`${rd.api}chat?session_id=${encodeURIComponent(sid)}&since=0`, { headers: rmmHeaders() })).messages || []); } catch (_) {} // comes with the next picture
    }
    buttons.forEach((b) => b.addEventListener("click", () => toggle(!open)));
    $("close").addEventListener("click", () => toggle(false));
    $("send").addEventListener("click", send);
    $("inp").addEventListener("keydown", (ev) => {
      ev.stopPropagation();
      if (ev.key === "Enter") { ev.preventDefault(); send(); }
    });
    document.addEventListener("fullscreenchange", place);

    return {
      apply(p) { if (Array.isArray(p.chat_messages)) show(p.chat_messages); },
      reset() { last = seen = 0; }, // a new session counts its messages from the start
      close: () => document.removeEventListener("fullscreenchange", place),
    };
  }

  window.LanMapRemoteDesktopParts.chat = chat;
})();
