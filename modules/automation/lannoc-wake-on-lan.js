/* Z9 Control Center — The page that wakes devices up, one or several in order. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, askDelete, press } = window.LanMapCore;

  const tab = window.LanMapAutomationTab;

  function renderWolOrchestrator(host) {
    const seqRows = tab.data.bootSeqs.map((s) => {
      const steps = s.steps || [];
      const stepChips = steps.map((x, idx) => `<span style="display:inline-flex;align-items:center;gap:2px;padding:2px 6px;border:1px solid var(--border);border-radius:6px;font-size:11px;background:var(--surface)">${esc(x.label || x.mac)}${idx > 0 ? `<button type="button" class="btn xs v41-bs-up" data-id="${esc(s.id)}" data-idx="${idx}" title="▲" style="padding:0 3px">▲</button>` : ""}${idx < steps.length - 1 ? `<button type="button" class="btn xs v41-bs-dn" data-id="${esc(s.id)}" data-idx="${idx}" title="▼" style="padding:0 3px">▼</button>` : ""}<button type="button" class="btn xs danger v41-bs-rm" data-id="${esc(s.id)}" data-idx="${idx}" title="✕" style="padding:0 3px">✕</button></span>`).join(" → ");
      return `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 9px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <span style="display:flex;align-items:center;gap:5px;flex-wrap:wrap"><b>⚡ ${esc(s.name)}</b> <span class="hint">(${steps.length} ${esc(t("v41WolSteps", "steps"))}):</span> ${stepChips}</span>
        <span style="display:flex;gap:5px">
          <button type="button" class="btn xs primary v41-bs-run" data-id="${esc(s.id)}">▶ ${esc(t("v41WolBootBtn", "Boot"))}</button>
          <button type="button" class="btn xs danger v41-bs-del" data-id="${esc(s.id)}">✕</button>
        </span>
      </div>`;
    }).join("");
    drawCard(host, `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;max-width:1180px;margin:0 auto">
        <div class="settings-card">
          <div class="settings-card-head"><h2>⚡ ${esc(t("v41WolTitle", "Instant Wake-on-LAN"))}</h2></div>
          <div class="v24-row">
            <input id="v41-wol-mac" type="text" placeholder="AA:BB:CC:DD:EE:FF" style="flex:1" />
            <button type="button" class="btn xs primary" id="v41-wol-send">⚡ ${esc(t("v41WolBtn", "Wake"))}</button>
          </div>
          <div id="v41-wol-msg" class="hint" style="margin-top:6px"></div>
        </div>
        <div class="settings-card">
          <div class="settings-card-head">
            <h2>🪜 ${esc(t("v41BootSeqTitle", "Dependency Boot Sequences"))}</h2>
            <button type="button" class="btn xs primary" id="v41-bs-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
          </div>
          <div class="v24-row" style="margin-bottom:6px">
            <input id="v41-bs-name" type="text" placeholder="${esc(t("v41BsNamePh", "Sequence (e.g. Homelab Cold Boot)"))}" style="flex:1" />
            <input id="v41-bs-mac" type="text" placeholder="MAC (AA:BB:CC:DD:EE:FF)" style="flex:1" />
            <input id="v41-bs-ip" type="text" placeholder="${esc(t("v41BsIpPh", "Wait IP (optional)"))}" style="width:130px" />
          </div>
          <div class="hint" style="margin-bottom:6px">${esc(t("v41BsHint", "To add the next device, save it under the same name. The devices start in this order."))}</div>
          <div style="display:flex;flex-direction:column;gap:6px">${seqRows || `<div class="hint">${esc(t("v41BootSeqEmpty", "No boot sequences saved yet."))}</div>`}</div>
          <div id="v41-bs-msg" class="hint" style="margin-top:6px"></div>
        </div>
        <div id="v41-wol-sched-mount" style="grid-column:1 / -1"></div>
        <div id="v41-shutdown-mount" style="grid-column:1 / -1"></div>
        <div id="v41-power-plug-mount" style="grid-column:1 / -1"></div>
      </div>
    `);
    const schedMount = host.querySelector("#v41-wol-sched-mount");
    const wolCard = document.getElementById("v24-wol-card");
    if (schedMount && wolCard) {
      wolCard.classList.remove("hidden", "v41-cat-hidden");
      wolCard.style.display = "";
      schedMount.appendChild(wolCard);
    }
    const sdMount = host.querySelector("#v41-shutdown-mount");
    const sdCard = document.getElementById("settings-v45-shutdown-card");
    if (sdMount && sdCard) {
      sdCard.classList.remove("hidden", "v41-cat-hidden");
      sdCard.style.display = "";
      sdMount.appendChild(sdCard);
    }
    const ppMount = host.querySelector("#v41-power-plug-mount");
    const ppCard = document.getElementById("settings-v33-power-card");
    if (ppMount && ppCard) {
      ppCard.classList.remove("hidden", "v41-cat-hidden");
      ppCard.style.display = "";
      ppMount.appendChild(ppCard);
    }
    host.querySelector("#v41-wol-send")?.addEventListener("click", async () => {
      const m = host.querySelector("#v41-wol-msg");
      const macEl = host.querySelector("#v41-wol-mac");
      const mac = (macEl?.value || "").trim();
      if (!mac) {
        if (m) { m.style.color = "var(--amber)"; m.textContent = "⚠️ " + t("v41WolMacReq", "Please enter a MAC address (e.g. AA:BB:CC:DD:EE:FF)."); }
        macEl?.focus?.();
        return;
      }
      try {
        const res = await fetchJson("/api/v41/wol/send", { method: "POST", headers: authHeaders(), body: JSON.stringify({ mac }) });
        if (m) { m.style.color = "var(--green)"; m.textContent = `✅ ${t("v41WolSent", "Magic Packet sent to")} ${res.mac}`; }
      } catch (e) { if (m) { m.style.color = "var(--red)"; m.textContent = "❌ " + trMsg(e.message); } }
    });
    press(host.querySelector("#v41-bs-add"), async () => {
      const [nameEl, macEl, ipEl] = ["name", "mac", "ip"].map((x) => host.querySelector(`#v41-bs-${x}`));
      const [name, mac, waitIp] = [nameEl, macEl, ipEl].map((el) => el.value.trim());
      if (!name || !mac) { (name ? macEl : nameEl).focus(); return; }
      const bare = (m) => String(m || "").toLowerCase().replace(/[^0-9a-f]/g, "");
      const dev = (window.LanMapApp?.getData?.()?.nodes || []).find((n) => [...(n.macs || []), ...String(n.mac || "").split(/[\s/,;]+/)].some((m) => m && bare(m) === bare(mac)));
      const old = tab.data.bootSeqs.find((s) => s.name.toLowerCase() === name.toLowerCase());  // the next device of a sequence that is there
      const steps = [...(old?.steps || []), { label: dev?.label || mac, mac, waitIp, waitPort: 22 }];
      const res = await fetchJson("/api/v41/boot-seq", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: old?.id, name: old?.name || name, steps }) });
      tab.data.bootSeqs = res.sequences || [];
      macEl.value = ipEl.value = "";  // the name stays, for the next device
      tab.draw(false);
    });
    host.querySelectorAll(".v41-bs-run").forEach((b) => press(b, async () => {
      const m = host.querySelector("#v41-bs-msg");
      if (m) m.textContent = `⏳ ${t("v41ConRunning", "Running…")}`;
      try {
        const res = await fetchJson("/api/v41/boot-seq/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
        if (m) m.textContent = (res.ok === false ? "❌ " : "✅ ") + (res.log || []).map((x) => `${x.label}: ${x.detail}`).join(" · ");
      } catch (e) { if (m) m.textContent = "❌ " + trMsg(e.message); }
    }));
    host.querySelectorAll(".v41-bs-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(tab.data.bootSeqs.find((x) => x.id === b.dataset.id)?.name || ""))) return;
      const res = await fetchJson("/api/v41/boot-seq/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      tab.data.bootSeqs = res.sequences || [];
      tab.draw(false);
    }));
    const saveSteps = async (seq, steps) => {
      const res = steps.length
        ? await fetchJson("/api/v41/boot-seq", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: seq.id, name: seq.name, steps }) })
        : await fetchJson("/api/v41/boot-seq/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: seq.id }) });
      tab.data.bootSeqs = res.sequences || [];
      tab.draw(false);
    };
    host.querySelectorAll(".v41-bs-up, .v41-bs-dn, .v41-bs-rm").forEach((b) => press(b, async () => {
      const seq = tab.data.bootSeqs.find((x) => x.id === b.dataset.id);
      if (!seq) return;
      const idx = Number(b.dataset.idx), steps = [...(seq.steps || [])];
      if (b.classList.contains("v41-bs-rm")) {
        if (steps.length === 1 && !(await askDelete(seq.name))) return;  // without its last step the sequence goes too
        steps.splice(idx, 1);
      }
      else if (b.classList.contains("v41-bs-up") && idx > 0) [steps[idx - 1], steps[idx]] = [steps[idx], steps[idx - 1]];
      else if (b.classList.contains("v41-bs-dn") && idx < steps.length - 1) [steps[idx], steps[idx + 1]] = [steps[idx + 1], steps[idx]];
      await saveSteps(seq, steps);
    }));
  }

  tab.pages.wol = renderWolOrchestrator;
})();
