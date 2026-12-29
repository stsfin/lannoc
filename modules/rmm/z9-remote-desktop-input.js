/* Z9 Control Center — Remote Desktop, input: keyboard, mouse and the clipboard in both directions. */
(() => {
  "use strict";

  const { t, toast, postJson } = window.Z9Core;
  const MODIFIERS = ["Shift", "Control", "Alt", "Meta", "AltGraph", "CapsLock", "NumLock", "Dead", "Unidentified"];
  const MAX_PASTE = 100000; // characters the server passes on

  function input(rd) {
    const { $, stage, img, video } = rd;

    // --- What is sent: at once over the WebSocket, else one request after the other ---
    const queue = [];
    let sending = false, text = "", textTimer = 0;
    async function pump() {
      if (sending) return;
      sending = true;
      while (queue.length && rd.active) {
        const ev = queue.shift();
        if (rd.sendWs(ev)) continue;
        try { await postJson(`${rd.api}input`, { ...rd.who(), ...ev }); }
        catch (e) { if (e.key === "liveErrNotActive" || [401, 403, 404].includes(e.status)) queue.length = 0; }
      }
      sending = false;
    }
    function flushText() {
      clearTimeout(textTimer);
      textTimer = 0;
      if (text) queue.push({ type: "text", text });
      text = "";
    }
    rd.send = (ev) => {
      if (rd.watching) return;
      flushText();
      if (ev.type === "move" && queue[queue.length - 1]?.type === "move") queue[queue.length - 1] = ev;
      else queue.push(ev);
      pump();
    };
    function type(chars) {
      if (rd.watching) return;
      text += chars;
      if (!textTimer) textTimer = setTimeout(() => { flushText(); pump(); }, 30);
    }

    // --- Keyboard ---
    // The bar, the chat and a question opened from here keep their keys.
    const isLocal = (el) => Boolean(el?.closest?.("#v56-rd-ovl, #v2516-rd-chat-drawer"));
    const isMine = (ev) => rd.active && (document.fullscreenElement === stage || document.activeElement === stage) && !isLocal(ev.target);
    function onKey(ev) {
      if (!isMine(ev)) return;
      if (ev.key === "Escape" && document.fullscreenElement) return; // let the browser leave fullscreen
      ev.stopPropagation(); // keys belong to the remote computer: no page shortcuts, Escape does not close the dialog
      if (MODIFIERS.includes(ev.key)) return;
      if (rd.hotkey?.(ev)) { ev.preventDefault(); return; }
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key.toLowerCase() === "v") return; // the paste event carries the text
      ev.preventDefault();
      const one = [...ev.key].length === 1;
      // AltGr (@, €, {, ] on many European layouts) reaches the browser as Ctrl+Alt: a symbol means typed text,
      // a letter or digit means a shortcut such as Ctrl+Alt+T.
      const altGr = Boolean(ev.getModifierState?.("AltGraph")) || (ev.ctrlKey && ev.altKey && one && !/^[a-z0-9]$/i.test(ev.key));
      if (one && (altGr || (!ev.ctrlKey && !ev.altKey && !ev.metaKey))) type(ev.key);
      else rd.send({ type: "key", key: ev.key, ctrl: ev.ctrlKey, alt: ev.altKey, shift: ev.shiftKey, meta: ev.metaKey });
    }
    function onPaste(ev) {
      if (!isMine(ev)) return;
      ev.preventDefault();
      const pasted = ev.clipboardData?.getData("text/plain") || "";
      if (pasted) rd.send({ type: "paste", text: pasted.slice(0, MAX_PASTE) });
      if (pasted.length > MAX_PASTE) toast(t("rdPasteCut", "The text was too long: only the first {n} characters were pasted.", { n: MAX_PASTE }), "err");
    }
    let asSystem = null; // whether the helper on the endpoint runs as SYSTEM
    rd.body.querySelectorAll(".v56-rd-cad").forEach((b) => b.addEventListener("click", async () => {
      if (asSystem === false) {
        toast(t("rdInputCadNeedsSystem", "Ctrl+Alt+Del needs the remote helper to run as SYSTEM. On this computer it runs as the signed-in user, so Windows ignores it."), "err");
        return;
      }
      try {
        await postJson(`${rd.api}input`, { ...rd.who(), type: "cad" });
        toast(t("rdInputCadSent", "Ctrl+Alt+Del sent to the remote computer."), "ok");
      } catch (e) { toast(e.message, "err"); }
      rd.focus();
    }));

    // --- Mouse ---
    // The place on the remote screen. object-fit:contain leaves borders beside the picture: only the picture counts.
    function toScreen(ev) {
      const el = video.style.display !== "none" && video.clientWidth ? video : img;
      if (!el.clientWidth || !el.clientHeight) return null;
      const box = el.getBoundingClientRect();
      const nw = el.videoWidth || el.naturalWidth || box.width, nh = el.videoHeight || el.naturalHeight || box.height;
      const scale = Math.min(box.width / nw, box.height / nh), w = nw * scale, h = nh * scale;
      const place = (at, from, size, max) => Math.max(0, Math.min(max - 1, Math.round(((at - from) / size) * max)));
      return {
        x: place(ev.clientX, box.left + (box.width - w) / 2, w, rd.screen.w),
        y: place(ev.clientY, box.top + (box.height - h) / 2, h, rd.screen.h),
      };
    }
    function mouse(ev, what, extra) {
      const at = toScreen(ev);
      if (at) rd.send({ type: what, ...at, ...extra });
    }
    let held = null, moved = 0; // the button that is down
    function onMouseUp(ev) {
      if (held === null) return;
      mouse(ev, "mouseup", { btn: held });
      held = null;
    }
    for (const el of [img, video]) {
      el.addEventListener("dragstart", (ev) => ev.preventDefault());
      el.addEventListener("contextmenu", (ev) => ev.preventDefault());
      el.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        rd.focus();
        held = ev.button || 0;
        mouse(ev, "mousedown", { btn: held });
      });
      el.addEventListener("mousemove", (ev) => {
        if (Date.now() - moved < 40) return;
        moved = Date.now();
        mouse(ev, "move");
      });
      el.addEventListener("wheel", (ev) => { ev.preventDefault(); mouse(ev, "wheel", { delta: ev.deltaY < 0 ? 120 : -120 }); }, { passive: false });
    }

    // --- Text copied on the remote computer ---
    let sync = true, copied = "";
    const clipBtn = $("v56-rd-clip"), syncBtn = $("v78-rd-clipsync");
    async function copyHere(quiet) {
      try {
        await navigator.clipboard.writeText(copied);
        clipBtn.style.display = "none";
        toast(t("rdInputClipCopied", "Text copied on the remote computer is now on your clipboard."), "ok");
      } catch (_) {
        clipBtn.style.display = "";
        if (!quiet) toast(t("rdInputClipBlocked", "The browser blocked clipboard access."), "err");
      }
    }
    clipBtn.addEventListener("click", () => copyHere(false));
    syncBtn.addEventListener("click", () => {
      sync = !sync;
      syncBtn.classList.toggle("primary", sync);
      syncBtn.textContent = sync ? t("rdWinClipSyncOn", "Clipboard: ON") : t("rdInputClipSyncOff", "Clipboard: OFF");
    });

    window.addEventListener("keydown", onKey, true);
    document.addEventListener("paste", onPaste);
    window.addEventListener("mouseup", onMouseUp);
    return {
      apply(p) {
        if (typeof p.as_system === "boolean") asSystem = p.as_system;
        if (typeof p.clip_seq !== "number" || p.clip_seq <= rd.clipSeq) return;
        rd.clipSeq = p.clip_seq;
        if (sync && typeof p.clipboard === "string" && p.clipboard) { copied = p.clipboard; copyHere(true); }
      },
      close() {
        window.removeEventListener("keydown", onKey, true);
        document.removeEventListener("paste", onPaste);
        window.removeEventListener("mouseup", onMouseUp);
      },
    };
  }

  window.Z9RemoteDesktopParts.input = input;
})();
