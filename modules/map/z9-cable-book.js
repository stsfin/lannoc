/* Z9 Control Center — The cable book: wall jacks, patch panels and switch ports (Tools, QR & Cable Print Studio). */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, loadCard, askDelete } = window.Z9Core;

  let wanted = new URLSearchParams(location.search).get("cable"); // the page was opened with the code of a label

  async function mountCableBookCard() {
    const grid = document.getElementById("v47-studio-cable-book-host");
    if (!grid) return;
    let card = document.getElementById("v45-cable-book-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.style.margin = "0";
      card.id = "v45-cable-book-card";
      grid.appendChild(card);
    }
    let data = { entries: [] };
    data = await loadCard(card, "/api/v45/cable-book", data);
    if (!data) return;
    const rows = (data.entries || []).map((e) => `
      <tr data-cable="${esc(e.id)}">
        <td style="padding:5px;border-bottom:1px solid var(--border)"><code>${esc(e.cableId)}</code></td>
        <td style="padding:5px;border-bottom:1px solid var(--border)"><b>${esc(e.wallJack)}</b> <span class="hint">${esc(e.room)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.patchPanel)} / ${esc(e.patchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.switchName)} ${esc(e.switchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border)">${esc(e.deviceLabel || "—")} <span class="badge">${esc(e.cableType)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);text-align:end"><button type="button" class="btn xs danger v45-cb-del" data-id="${esc(e.id)}" data-name="${esc(e.wallJack || `${e.patchPanel} / ${e.patchPort}`)}">✕</button></td>
      </tr>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔌 ${esc(t("cableTitle", "Patch-Panel & Wall-Jack Cable Book"))}</h3>
        <a href="/api/v45/cable-book/labels?lang=${encodeURIComponent(window.Z9I18n?.getLang?.() || "en")}" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("printLabelsBtn", "Print Labels"))}</a>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-cb-no" type="text" placeholder="${esc(t("cableIdLbl", "Cable ID"))}" maxlength="40" style="width:90px" />
        <input id="v45-cb-jack" type="text" placeholder="${esc(t("cableWallJackLbl", "Wall Jack"))}" style="width:110px" />
        <input id="v45-cb-room" type="text" placeholder="${esc(t("cableRoomLbl", "Room"))}" style="width:90px" />
        <input id="v45-cb-pp" type="text" placeholder="PP-01 / P04" style="width:100px" />
        <input id="v45-cb-sw" type="text" placeholder="${esc(t("cableSwitchPortLbl", "Switch Port"))} (SW1/4)" style="flex:1;min-width:120px" />
        <input id="v45-cb-dev" type="text" placeholder="${esc(t("cableDeviceLbl", "Device"))}" style="width:110px" />
        <select id="v45-cb-type" class="btn xs"><option>Cat6A</option><option>Cat6</option><option>SFP+ DAC</option><option>OM4 Fiber</option></select>
        <button type="button" class="btn xs primary" id="v45-cb-add">＋</button>
      </div>
      <div style="overflow:auto;max-height:220px">
        <table style="width:100%;border-collapse:collapse;font-size:11.5px">
          <thead><tr style="color:var(--muted);text-align:start"><th style="padding:4px">${esc(t("cableIdLbl", "Cable ID"))}</th><th style="padding:4px">${esc(t("cableWallJackLbl", "Wall Jack"))}</th><th style="padding:4px">${esc(t("cablePatchPanelLbl", "Patch Panel"))}</th><th style="padding:4px">${esc(t("cableSwitchPortLbl", "Switch Port"))}</th><th style="padding:4px">${esc(t("cableDeviceLbl", "Device"))}</th><th></th></tr></thead>
          <tbody>${rows || `<tr><td colspan="6" class="hint" style="padding:8px">${esc(t("cableEmpty", "No physical cable traces recorded yet."))}</td></tr>`}</tbody>
        </table>
      </div>
      <div id="v45-cb-msg" class="hint" style="margin-top:4px"></div>
    `;

    const scanned = [...card.querySelectorAll("[data-cable]")].find((r) => r.dataset.cable === wanted);
    if (scanned) {
      wanted = "";
      scanned.style.outline = "2px solid var(--accent)";
      scanned.scrollIntoView({ block: "center" });
    }

    const msg = card.querySelector("#v45-cb-msg");
    card.querySelector("#v45-cb-add")?.addEventListener("click", async () => {
      try {
        const ppRaw = (card.querySelector("#v45-cb-pp")?.value || "").trim();
        const [pp, pport] = ppRaw.includes("/") ? ppRaw.split("/").map((s) => s.trim()) : ["PP-01", ppRaw];
        const swRaw = (card.querySelector("#v45-cb-sw")?.value || "").trim();
        const [sw, swp] = swRaw.includes("/") ? swRaw.split("/").map((s) => s.trim()) : [swRaw, ""];
        const res = await fetchOk("/api/v45/cable-book", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            cableId: card.querySelector("#v45-cb-no")?.value?.trim(),
            wallJack: card.querySelector("#v45-cb-jack")?.value?.trim(),
            room: card.querySelector("#v45-cb-room")?.value?.trim(),
            patchPanel: pp, patchPort: pport, switchName: sw, switchPort: swp,
            deviceLabel: card.querySelector("#v45-cb-dev")?.value?.trim(),
            cableType: card.querySelector("#v45-cb-type")?.value || "Cat6A",
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountCableBookCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelectorAll(".v45-cb-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v45/cable-book/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCableBookCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    }));
  }

  window.Z9CableBook = { mount: mountCableBookCard };

  function boot() {
    mountCableBookCard();
    document.getElementById("tab-tools")?.addEventListener("click", () => setTimeout(mountCableBookCard, 120));
    window.addEventListener("z9:signed-in", mountCableBookCard);
    window.addEventListener("z9:langchange", mountCableBookCard);
  }

  boot();
})();
