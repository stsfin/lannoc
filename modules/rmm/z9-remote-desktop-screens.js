/* Z9 Control Center — Remote Desktop, what is shown: the monitor, the Windows session, and the privacy curtain on the remote screen. */
(() => {
  "use strict";

  const { t, esc, ico, toast } = window.Z9Core;

  function screens(rd) {
    const { $, img } = rd;
    const each = (cls, fn) => rd.body.querySelectorAll(cls).forEach(fn);

    // --- Monitors ---
    const strip = $("v86-rd-mon-strip"), thumbs = new Map();
    let monitors = [], shown = 0, drawn = "";
    function keepThumb() {
      if (!img.naturalWidth) return;
      const c = document.createElement("canvas");
      c.width = 96;
      c.height = 54;
      c.getContext("2d").drawImage(img, 0, 0, 96, 54);
      thumbs.set(shown, c.toDataURL("image/jpeg", 0.55));
    }
    function switchTo(index) {
      keepThumb();
      shown = index;
      rd.send({ type: "monitor", index });
      drawMonitors();
      rd.focus();
    }
    function drawMonitors() {
      const several = monitors.length > 1, name = t("rdWinMonitor", "Monitor");
      strip.style.display = several ? "flex" : "none";
      each(".v78-rd-mon-wrap", (el) => { el.hidden = !several; });
      if (!several) return;
      const options = monitors.map((m) => `<option value="${m.index}">${esc(name)} ${m.index + 1} (${m.width}×${m.height})</option>`).join("");
      if (options !== drawn) each(".v56-rd-mon", (s) => { s.innerHTML = options; });
      drawn = options;
      each(".v56-rd-mon", (s) => { s.value = String(shown); });
      strip.innerHTML = monitors.map(({ index, width, height }) => {
        const on = index === shown, thumb = thumbs.get(index);
        return `<button type="button" class="v86-mon-card" data-mon="${index}" style="display:inline-flex;align-items:center;gap:6px;padding:4px 8px;border-radius:7px;cursor:pointer;background:${on ? "rgba(56,189,248,0.22)" : "rgba(15,23,42,0.84)"};border:1px solid ${on ? "var(--accent,#38bdf8)" : "rgba(148,163,184,0.35)"};color:#f8fafc;font-size:11px">
          ${thumb ? `<img src="${thumb}" alt="" style="width:44px;height:25px;object-fit:cover;border-radius:3px;border:1px solid rgba(255,255,255,0.2)" />` : `<span style="width:44px;height:25px;display:inline-flex;align-items:center;justify-content:center;border-radius:3px;background:rgba(30,41,59,0.9);font-weight:700">#${index + 1}</span>`}
          <span style="text-align:start;line-height:1.2"><strong>${esc(name)} ${index + 1}</strong><br/><span style="font-size:9.5px;opacity:.75">${width}×${height}${index < 9 ? ` · Ctrl+Alt+${index + 1}` : ""}</span></span>
        </button>`;
      }).join("");
    }
    strip.addEventListener("click", (ev) => {
      const card = ev.target.closest("[data-mon]");
      if (card) switchTo(Number(card.dataset.mon));
    });
    each(".v56-rd-mon", (s) => s.addEventListener("change", () => switchTo(Number(s.value))));
    rd.hotkey = (ev) => {
      const n = Number(/^Digit([1-9])$/.exec(ev.code || "")?.[1]);
      if (!n || !ev.ctrlKey || !ev.altKey || ev.shiftKey || ev.metaKey || ev.getModifierState?.("AltGraph")) return false;
      if (!monitors.some((m) => m.index === n - 1)) return false;
      switchTo(n - 1);
      toast(t("rdScreenMonSwitched", "Switched to Monitor #{n}", { n }), "ok");
      return true;
    };

    // --- Windows sessions. When the user was asked, the agent asks each other user too; older agents cannot. ---
    let sessions = "", active = null, answered = 0;
    function showSessions(list, eachAsked) {
      const all = rd.sess.require_consent && !eachAsked ? [] : list.filter((s) => s && (s.user || s.username));
      each(".v258-rd-wts-wrap", (el) => { el.hidden = all.length < 2; });
      if (all.length < 2) return;
      const options = all.map((s) => {
        const id = Number(s.id ?? s.session_id ?? 0);
        return `<option value="${id}">#${id} ${esc(s.user || s.username)}${s.active ? "" : esc(` (${t("rdOtherAway", "not at the screen")})`)}</option>`;
      }).join("");
      if (options !== sessions) each(".v258-rd-wts", (s) => { s.innerHTML = options; });
      sessions = options;
      showActive();
    }
    const showActive = () => { if (active !== null) each(".v258-rd-wts", (s) => { if (s !== document.activeElement) s.value = String(active); }); };
    function showAnswer({ n, answer }) {
      if (n === answered) return;
      answered = n;
      if (answer === "asked") toast(t("rdOtherAsked", "The other user is being asked for permission…"));
      else if (answer === "no") toast(t("rdOtherNo", "The other user did not agree, so their desktop is not shown."), "err");
      else if (answer === "failed") toast(t("rdOtherFailed", "The desktop of that user could not be shown."), "err");
      if (answer === "no" || answer === "failed") showActive();
    }
    each(".v258-rd-wts", (s) => s.addEventListener("change", () => {
      const id = Number(s.value || 0);
      rd.send({ type: "session", wts_session_id: id });
      toast(t("rdScreenSessionSwitchToast", "Switching to Windows session #{id}…", { id }), "ok");
      rd.focus();
    }));

    // --- Privacy curtain ---
    const curtain = $("v258-rd-privacy");
    let hidden = false, asked = null;
    function showCurtain(on) {
      if (asked === on) toast(on ? t("rdScreenPrivacyEnabledToast", "Privacy curtain enabled — remote screen blanked and local input locked.") : t("rdScreenPrivacyDisabledToast", "Privacy curtain disabled — local input restored."), "ok");
      if (asked === on) asked = null;
      if (hidden === on) return;
      hidden = on;
      curtain.classList.toggle("primary", on);
      curtain.innerHTML = `${ico("lock", 12)} ${esc(on ? t("rdScreenPrivacyOn", "Privacy: ON") : t("rdWinPrivacyOff", "Privacy: OFF"))}`;
    }
    curtain.addEventListener("click", () => {
      asked = !hidden; // said when the endpoint reports that it is so
      rd.send({ type: "privacy", enabled: asked });
      rd.focus();
    });

    return {
      apply(p) {
        if (Array.isArray(p.monitors)) {
          monitors = p.monitors.map((m) => ({ index: Number(m.index || 0), width: Number(m.width), height: Number(m.height) }));
          shown = Number(p.active_monitor || 0);
          if (monitors.length > 1) keepThumb();
          drawMonitors();
        }
        if (p.active_wts_session !== undefined && p.active_wts_session !== null) active = Number(p.active_wts_session);
        if (Array.isArray(p.wts_sessions) && p.wts_sessions.length) showSessions(p.wts_sessions, p.asks_each_user);
        if (p.session_answer) showAnswer(p.session_answer);
        if (typeof p.privacy_curtain === "boolean") showCurtain(p.privacy_curtain);
      },
    };
  }

  window.Z9RemoteDesktopParts.screens = screens;
})();
