/* Z9 Control Center — The settings card of the Microsoft Store app: start with Windows, let other computers connect, and guided move to a server. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, say, stepUpHeaders, press, toast } = window.Z9Core;
  const ID = "settings-store-app-card";
  const MSG = "store-app-msg";

  function openMoveModal() {
    window.Z9UI.openModal({
      title: t("storeMoveTitle", "Move to a server"),
      icon: "server",
      maxWidth: "560px",
      bodyHtml: `
        <p class="hint" style="margin:0 0 12px">${esc(t("storeMoveIntro", "The Microsoft Store version runs only while you are signed in to Windows. Move your map, accounts, settings and endpoints to a dedicated server:"))}</p>
        <div class="settings-card" style="margin:0 0 12px;gap:6px">
          <h4 style="margin:0">${esc(t("storeMoveSameTitle", "On this computer"))}</h4>
          <p class="hint" style="margin:0;font-size:12px">${esc(t("storeMoveSameDesc", "Download the Windows installer from GitHub Releases and choose \"Server for the whole network\". The installer finds your Microsoft Store data automatically and offers to copy it to the server."))}</p>
          <div><a class="btn xs" href="https://github.com/stsfin/lannoc/releases/latest" target="_blank" rel="noopener">${esc(t("storeMoveDownloadBtn", "Download server installer (GitHub)"))}</a></div>
        </div>
        <div class="settings-card" style="margin:0 0 12px;gap:8px">
          <h4 style="margin:0">${esc(t("storeMoveOtherTitle", "On another computer (or Docker / Linux)"))}</h4>
          <p class="hint" style="margin:0;font-size:12px">${esc(t("storeMoveOtherDesc", "Export one encrypted move file containing your map, accounts, settings, endpoints and keys. Load it on the new server's first-start page."))}</p>
          <input id="store-move-pass" type="password" autocomplete="new-password" placeholder="${esc(t("storeMovePassPh", "Passphrase (at least 8 characters)"))}" />
          <input id="store-move-pass2" type="password" autocomplete="new-password" placeholder="${esc(t("storeMovePass2Ph", "Repeat passphrase"))}" />
          <div><button type="button" class="btn primary xs" id="store-move-export-btn">${esc(t("storeMoveExportBtn", "Export move file (.z9bak)"))}</button> <span id="store-move-msg" class="hint" role="status" style="font-size:12px"></span></div>
        </div>
        <div style="font-size:12px;border-top:1px solid var(--border);padding-top:10px">
          <b>${esc(t("storeMoveAfterTitle", "What is left to do afterwards"))}</b>
          <ol style="margin:6px 0 0;padding-inline-start:18px;color:var(--text-dim)">
            <li>${esc(t("storeMoveAfter1", "Point your RMM agents and paired phones to the new server's address."))}</li>
            <li>${esc(t("storeMoveAfter2", "Remove the Microsoft Store version under Windows Settings → Apps so nobody opens it by mistake."))}</li>
          </ol>
        </div>`,
      footerHtml: `<button type="button" class="btn xs" data-close>${esc(t("closeBtn", "Close"))}</button>`,
      onMount: (bd, close) => {
        bd.querySelector("[data-close]").addEventListener("click", close);
        const passEl = bd.querySelector("#store-move-pass");
        const pass2El = bd.querySelector("#store-move-pass2");
        const msgEl = bd.querySelector("#store-move-msg");
        press(bd.querySelector("#store-move-export-btn"), async () => {
          const pw = passEl.value.trim();
          if (pw.length < 8) {
            msgEl.textContent = "❌ " + t("storeMoveErrPass", "Choose a passphrase of at least 8 characters to protect the move file.");
            passEl.focus();
            return;
          }
          if (pw !== pass2El.value.trim()) {
            msgEl.textContent = "❌ " + t("setupErrMismatch", "The two passwords do not match.");
            pass2El.focus();
            return;
          }
          msgEl.textContent = t("commonLoading", "Loading…");
          const headers = await stepUpHeaders(t("storeMoveExportBtn", "Export move file (.z9bak)"), "/api/store-app/move-export");
          if (!headers) { msgEl.textContent = ""; return; }
          try {
            const resp = await fetch("/api/store-app/move-export", {
              method: "POST",
              headers: { ...headers, "Content-Type": "application/json" },
              body: JSON.stringify({ passphrase: pw }),
            });
            if (!resp.ok) {
              const err = await resp.json().catch(() => ({}));
              msgEl.textContent = "❌ " + trMsg(err.error || `HTTP ${resp.status}`);
              return;
            }
            const cd = resp.headers.get("Content-Disposition") || "";
            const m = /filename="([^"]+)"/.exec(cd);
            const filename = m ? m[1] : "z9-move-to-server.z9bak";
            const blob = await resp.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 5000);
            passEl.value = "";
            pass2El.value = "";
            msgEl.textContent = "✓ " + t("storeMoveExportDone", "Move file downloaded. Load it on your new server's first-start page.");
            toast(t("storeMoveExportDone", "Move file downloaded. Load it on your new server's first-start page."), "ok");
          } catch (e) {
            msgEl.textContent = "❌ " + trMsg(e.message);
          }
        });
      },
    });
  }

  function draw(now) {
    const card = newSettingsCard(ID, "security");
    if (!card) return;
    const blocked = now.startup === "blocked";
    const row = (key, on, off, name, hint) => `
      <label class="chk" style="align-items:flex-start;gap:8px;margin-top:8px">
        <input type="checkbox" data-store="${key}" ${on ? "checked" : ""} ${off ? "disabled" : ""} />
        <span><b>${esc(name)}</b><div class="hint" style="font-size:11.5px;margin-top:1px">${esc(hint)}</div></span>
      </label>`;
    card.innerHTML = `
      <div class="settings-card-head"><h2>${window.Z9Icons.svgIcon("appWindow", 16)} ${esc(t("storeAppTitle", "Microsoft Store App"))}</h2></div>
      ${row("startup", now.startup === "on", blocked || !now.startup, t("storeAtSignIn", "Start Z9 when I sign in to Windows"), blocked
        ? t("storeStartBlocked", "Windows keeps this off. Turn Z9 on in Task Manager under Startup apps, or ask whoever manages this computer.")
        : t("storeAtSignInHint", "Z9 then runs in the background, without opening the browser."))}
      ${row("network", now.network, false, t("storeNetwork", "Let other computers connect"), t("storeNetworkHint", "Computers, phones and agents in private and company networks can then open Z9. It runs only while you are signed in to Windows."))}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 0 24px">${(now.addresses || []).map((a) => `<code>${esc(a)}</code>`).join("")}</div>
      <div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <span class="hint" style="margin:0;font-size:12px">${esc(t("storeMoveHint", "Ready for a dedicated server that runs as a service or in Docker?"))}</span>
        <button type="button" class="btn xs" id="store-move-btn">${esc(t("storeMoveBtn", "Move to a server…"))}</button>
      </div>
      <div class="hint" id="${MSG}" style="margin-top:6px"></div>`;
    card.querySelectorAll("[data-store]").forEach((box) => box.addEventListener("change", () => save(box)));
    card.querySelector("#store-move-btn")?.addEventListener("click", openMoveModal);
  }

  async function save(box) {
    const card = document.getElementById(ID);
    const boxes = [...card.querySelectorAll("[data-store]:not(:disabled)")];
    boxes.forEach((b) => { b.disabled = true; });
    say(MSG, t("commonLoading", "Loading…"));
    try {
      draw(await fetchOk("/api/store-app", { method: "POST", headers: authHeaders(), body: JSON.stringify({ [box.dataset.store]: box.checked }), timeoutMs: 30000 }));
      say(MSG, t("commonSavedTick", "✓ Saved."));
      setTimeout(() => window.Z9Business?.loadConfig(), 1500); // the notices about who can reach Z9
    } catch (e) {
      box.checked = !box.checked;
      boxes.forEach((b) => { b.disabled = false; });
      say(MSG, "❌ " + trMsg(e.message));
    }
  }

  async function mount() {
    try {
      const now = await fetchJson("/api/store-app", { headers: authHeaders() });
      if (now.storeApp) draw(now);
    } catch (_) { /* not signed in yet: z9:signed-in comes later */ }
  }

  mount();
  document.getElementById("tab-settings")?.addEventListener("click", mount);
  window.addEventListener("z9:signed-in", mount);
  window.addEventListener("z9:langchange", mount);
})();
