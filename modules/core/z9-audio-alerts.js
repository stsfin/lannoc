/* Z9 Control Center — Sounds and spoken alerts for outages, and their settings card. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, redrawCard, onClick } = window.LanMapCore;

  let _audioCfg = null;

  function isQuietNow(cfg) {
    if (!cfg || !cfg.quietStart || !cfg.quietEnd) return false;
    const now = new Date();
    const cur = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = String(cfg.quietStart).split(":").map(Number);
    const [eh, em] = String(cfg.quietEnd).split(":").map(Number);
    const s = (sh || 0) * 60 + (sm || 0);
    const e = (eh || 0) * 60 + (em || 0);
    return s <= e ? (cur >= s && cur < e) : (cur >= s || cur < e);
  }

  const onWallboard = () => document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
  const isMuted = (cfg) => !cfg.enabled || isQuietNow(cfg) || (cfg.wallboardOnly && !onWallboard());
  const volumeOf = (cfg) => Math.max(0, Math.min(1, Number(cfg.volume ?? 0.6)));

  function playChime(kind = "alert", force = false) {
    const cfg = _audioCfg || {};
    if (!force && (isMuted(cfg) || !cfg.chimesEnabled)) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const gain = ctx.createGain();
      gain.gain.value = volumeOf(cfg) * 0.25;
      gain.connect(ctx.destination);
      const seq = kind === "critical" ? [880, 660, 880] : (kind === "recovery" ? [523, 659, 784] : [660, 880]);
      seq.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        osc.type = kind === "critical" ? "sawtooth" : "sine";
        osc.frequency.value = freq;
        osc.connect(gain);
        const t0 = ctx.currentTime + i * 0.16;
        osc.start(t0);
        osc.stop(t0 + 0.14);
      });
      setTimeout(() => ctx.close(), 1000);  // a browser allows only a few at a time
    } catch (_) {}
  }

  function speakAlert(text, force = false) {
    const cfg = _audioCfg || {};
    if (!force && (isMuted(cfg) || !cfg.ttsEnabled)) return;
    try {
      if (!("speechSynthesis" in window)) return;
      const u = new SpeechSynthesisUtterance(String(text || "Z9 Control Center alert"));
      u.volume = volumeOf(cfg);
      u.lang = document.documentElement.lang || "en";
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }

  // Outages and recoveries: the server lists the newest ones, and whatever was not there last time makes a sound.
  let _heard = null;

  async function listenForAlerts() {
    const cfg = _audioCfg;
    if (!cfg?.enabled || (!cfg.chimesEnabled && !cfg.ttsEnabled)) { _heard = null; return; }
    let events;
    try { events = (await fetchJson("/api/v49/audio/events")).events || []; } catch (_) { return; }
    const id = (e) => [e.ts, e.kind, e.nodeId, e.detail].join("|");
    const fresh = _heard ? events.filter((e) => !_heard.has(id(e))) : [];
    _heard = new Set(events.map(id));
    if (!fresh.length) return;
    const flows = fresh.filter((e) => e.kind === "flow");  // an Audio block: detail is its chime, label what it says
    const bad = fresh.filter((e) => e.kind !== "online" && e.kind !== "flow");
    playChime(bad.length ? "critical" : (flows.length ? flows[0].detail || "alert" : "recovery"));
    speakAlert((bad.length || flows.length ? [...bad, ...flows] : fresh).slice(0, 3).map((e) => (
      e.kind === "flow" ? e.label : (e.kind === "service_down" || e.kind === "service_up") ? `${e.label}: ${e.detail}`
        : (e.kind === "online" ? t("v49AudioSayUp", "{device} is back online") : t("v49AudioSayDown", "{device} is offline")).replace("{device}", () => e.label)
    )).join(". "));
  }

  let fillAudio = () => {};

  function mountAudioCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-audio-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-audio-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "backups";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔊 ${esc(t("v49AudioTitle", "NOC Audio / Voice Alerts & Wallboard Chimes"))}</h3>
        <div style="display:flex;gap:4px">
          <button type="button" class="btn xs" id="v49-au-chime">🔔 ${esc(t("v49AudioTestChime", "Test Chime"))}</button>
          <button type="button" class="btn xs" id="v49-au-tts">🗣️ ${esc(t("v49AudioTestTts", "Test Voice"))}</button>
        </div>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49AudioDesc", "Subtle Web Audio chimes and optional Text-to-Speech announcements for outages, recoveries, and Wallboard TV mode with quiet-hours support."))}</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-ch" checked /> ${esc(t("v49AudioChimes", "Chimes"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-tt" /> ${esc(t("v49AudioTts", "Voice TTS"))}</label>
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-au-wb" /> ${esc(t("v49AudioWbOnly", "Wallboard TV only"))}</label>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioVol", "Volume"))}</span><input id="v49-au-vol" type="range" min="0" max="1" step="0.05" value="0.6" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietFrom", "Quiet From"))}</span><input id="v49-au-qs" type="time" value="22:00" /></label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t("v49AudioQuietTo", "Quiet Until"))}</span><input id="v49-au-qe" type="time" value="07:00" /></label>
      </div>
      <div style="display:flex;gap:6px;align-items:center">
        <button type="button" class="btn xs primary" id="v49-au-save" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v49-au-status" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fillAudio = () => fetchJson("/api/v49/audio/config").then((c) => {
      _audioCfg = c;
      card.querySelector("#v49-au-en").checked = !!c.enabled;
      card.querySelector("#v49-au-ch").checked = c.chimesEnabled !== false;
      card.querySelector("#v49-au-tt").checked = !!c.ttsEnabled;
      card.querySelector("#v49-au-wb").checked = !!c.wallboardOnly;
      card.querySelector("#v49-au-vol").value = String(c.volume ?? 0.6);
      card.querySelector("#v49-au-qs").value = c.quietStart || "22:00";
      card.querySelector("#v49-au-qe").value = c.quietEnd || "07:00";
      card.querySelector("#v49-au-save").disabled = false;
      card.querySelector("#v49-au-status").textContent = "";
    }).catch((e) => { card.querySelector("#v49-au-status").textContent = `✕ ${e.message}`; });
    fillAudio();

    card.querySelector("#v49-au-chime")?.addEventListener("click", () => playChime("alert", true));
    card.querySelector("#v49-au-tts")?.addEventListener("click", () => speakAlert(t("v49AudioReady", "Voice alerts work."), true));
    onClick(card, "#v49-au-save", "#v49-au-status", async () => {
      _audioCfg = await postJson("/api/v49/audio/config", {
        enabled: card.querySelector("#v49-au-en").checked,
        chimesEnabled: card.querySelector("#v49-au-ch").checked,
        ttsEnabled: card.querySelector("#v49-au-tt").checked,
        wallboardOnly: card.querySelector("#v49-au-wb").checked,
        volume: Number(card.querySelector("#v49-au-vol").value),
        quietStart: card.querySelector("#v49-au-qs").value || "22:00",
        quietEnd: card.querySelector("#v49-au-qe").value || "07:00",
      }, authHeaders());
      _heard = null;
      card.querySelector("#v49-au-status").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  window.LanMapAudio = { playChime, speakAlert };

  function boot() {
    mountAudioCard();
    setInterval(listenForAlerts, 20000);
    window.addEventListener("lanmap:signed-in", () => fillAudio());
    window.addEventListener("lanmap:langchange", () => redrawCard("settings-v49-audio-card", mountAudioCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
