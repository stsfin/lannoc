/* Z9 Control Center — The settings card that shows what changed between two saved configurations of a device. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility } = window.Z9Core;

  let _diffData = null;

  function mountConfigDiffCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v39-diff-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v39-diff-card";
      card.dataset.v26Cat = "network";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const d = _diffData || {};
    const devs = d.devices || [];
    const snaps = d.snapshots || [];
    const idxA = Number.isInteger(d.idxA) ? d.idxA : (snaps.length > 1 ? 1 : 0);
    const idxB = Number.isInteger(d.idxB) ? d.idxB : 0;
    const maxSnaps = Number.isFinite(Number(d.maxSnapshots)) ? Number(d.maxSnapshots) : 0;
    const snapOpts = (sel) => snaps.map((s) => `<option value="${s.idx}" ${s.idx === sel ? "selected" : ""}>${esc(s.ts.replace("T", " ").replace("Z", ""))} (${Math.max(1, Math.round((s.size || 0) / 1024))} KB)</option>`).join("");
    const lines = (d.diff || []).map((ln) => {
      const col = ln.startsWith("+") && !ln.startsWith("+++")
        ? "background:rgba(34,197,94,0.14);color:var(--green)"
        : ln.startsWith("-") && !ln.startsWith("---")
        ? "background:rgba(239,68,68,0.14);color:var(--red)"
        : ln.startsWith("@@") ? "color:var(--accent)" : "";
      return `<div style="padding:0 6px;${col}">${esc(ln)}</div>`;
    }).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📝 ${esc(t("cfgChangeDiffTitle", "Oxidized-Lite Config Diff Viewer"))}</h2>
        <button type="button" class="btn xs" id="v39-diff-ref">🔄 ${esc(t("commonRefreshBtn", "Refresh"))}</button>
      </div>
      <p class="hint">${esc(t("cfgChangeDiffHint", "Compare saved router & switch config snapshots line-by-line (+ green / - red) or store a new snapshot for drift tracking."))}</p>
      <div class="v24-row">
        <select id="v39-diff-dev" style="min-width:170px">
          ${devs.length ? devs.map((x) => `<option value="${esc(x.id)}" ${x.id === d.deviceId ? "selected" : ""}>${esc(x.id)} (${x.count})</option>`).join("") : `<option value="">—</option>`}
        </select>
        <input id="v39-snap-dev" type="text" placeholder="${esc(t("cfgChangeDevPh", "Device name (e.g. core-sw1)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs primary" id="v39-snap-add">＋ ${esc(t("cfgChangeSaveBtn", "Save Snapshot"))}</button>
      </div>
      ${snaps.length ? `
      <div class="v24-row" style="margin-top:6px;flex-wrap:wrap;align-items:center">
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px">
          <span>${esc(t("cfgChangeFromLbl", "Base"))}</span>
          <select id="v39-diff-a" style="min-width:165px">${snapOpts(idxA)}</select>
        </label>
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:4px">
          <span>${esc(t("cfgChangeToLbl", "Compare"))}</span>
          <select id="v39-diff-b" style="min-width:165px">${snapOpts(idxB)}</select>
        </label>
        <button type="button" class="btn xs danger" id="v39-snap-del" title="${esc(t("cfgChangeDelBtn", "Delete selected snapshot"))}">✕ ${esc(t("commonDelBtn", "Delete"))}</button>
      </div>` : ""}
      <div class="v24-row" style="margin-top:6px;align-items:center">
        <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:6px">
          <span>${esc(t("cfgChangeRetLbl", "Keep per device (0 = unlimited)"))}</span>
          <input id="v39-ret-max" type="number" min="0" max="500" value="${maxSnaps}" style="width:76px" />
        </label>
        <button type="button" class="btn xs" id="v39-ret-save">${esc(t("commonSave", "Save"))}</button>
      </div>
      <textarea id="v39-snap-txt" rows="2" placeholder="${esc(t("cfgChangeTxtPh", "Paste running-config / export text to save a new versioned snapshot…"))}" style="width:100%;margin-top:6px;font-family:ui-monospace,Consolas,monospace;font-size:11px"></textarea>
      <div class="hint" id="v39-diff-msg" style="margin-top:4px">${esc(d.refused || (d.truncated ? t("cfgChangeDiffTruncated", "Showing first {shown} of {total} lines.").replace("{shown}", String((d.diff || []).length)).replace("{total}", String(d.totalLines || "")) : ""))}</div>
      ${lines ? `<pre style="margin:8px 0 0;max-height:220px;overflow:auto;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 0;font-size:11px;line-height:1.4">${lines}</pre>` : ""}
    `;
    const curA = () => Number(card.querySelector("#v39-diff-a")?.value ?? 1);
    const curB = () => Number(card.querySelector("#v39-diff-b")?.value ?? 0);
    card.querySelector("#v39-diff-dev")?.addEventListener("change", (ev) => loadConfigDiff(ev.target.value));
    card.querySelector("#v39-diff-a")?.addEventListener("change", () => loadConfigDiff(d.deviceId || "", curA(), curB()));
    card.querySelector("#v39-diff-b")?.addEventListener("change", () => loadConfigDiff(d.deviceId || "", curA(), curB()));
    card.querySelector("#v39-diff-ref")?.addEventListener("click", () => loadConfigDiff(card.querySelector("#v39-diff-dev")?.value || "", curA(), curB()));
    card.querySelector("#v39-snap-del")?.addEventListener("click", async () => {
      const selSnap = snaps.find((s) => s.idx === curB()) || snaps[0];
      if (!selSnap?.id || !d.deviceId) return;
      const ok = await window.Z9UI.confirm(
        t("cfgChangeDelAsk", "Delete snapshot {ts} for {dev}?", { ts: selSnap.ts, dev: d.deviceId }),
        { danger: true }
      );
      if (!ok) return;
      const msg = card.querySelector("#v39-diff-msg");
      try {
        await fetchJson("/api/v39/config-snapshot/delete", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ deviceId: d.deviceId, snapshotId: selSnap.id }),
        });
        await loadConfigDiff(d.deviceId);
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v39-ret-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-diff-msg");
      const val = Number(card.querySelector("#v39-ret-max")?.value || 0);
      try {
        const hdrs = { "Content-Type": "application/json", ...authHeaders() };
        let r = await fetch("/api/v39/config-retention", {
          method: "POST",
          headers: hdrs,
          body: JSON.stringify({ maxSnapshots: val, confirmPrune: false }),
        });
        let res = await r.json().catch(() => ({}));
        if (r.status === 409 && res.needsConfirm) {
          const ok = await window.Z9UI.confirm(
            t("cfgChangeRetConfirm", "Delete {snaps} older snapshot(s) across {devs} device(s) to apply this limit?", {
              snaps: Number(res.wouldDelete || 0),
              devs: Number(res.affectedDevices || 0),
            }),
            { danger: true }
          );
          if (!ok) return;
          r = await fetch("/api/v39/config-retention", {
            method: "POST",
            headers: hdrs,
            body: JSON.stringify({ maxSnapshots: val, confirmPrune: true }),
          });
          res = await r.json().catch(() => ({}));
        }
        if (!r.ok) throw new Error(res.error || `HTTP ${r.status}`);
        await loadConfigDiff(d.deviceId || "", curA(), curB());
        const m2 = document.getElementById("v39-diff-msg");
        if (m2 && !_diffData?.refused) m2.textContent = t("commonSavedTick", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v39-snap-add")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v39-diff-msg");
      const did = card.querySelector("#v39-snap-dev")?.value?.trim() || card.querySelector("#v39-diff-dev")?.value || "";
      const txt = card.querySelector("#v39-snap-txt")?.value || "";
      try {
        await fetchJson("/api/v39/config-snapshot", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ deviceId: did, config: txt }),
        });
        await loadConfigDiff(did);
        const m2 = document.getElementById("v39-diff-msg");
        if (m2 && !_diffData?.refused) m2.textContent = t("commonSavedTick", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  async function loadConfigDiff(devId, a = 1, b = 0) {
    try {
      _diffData = await fetchJson(`/api/v39/config-diff?device=${encodeURIComponent(devId || "")}&a=${encodeURIComponent(String(a))}&b=${encodeURIComponent(String(b))}`);
    } catch (e) {
      _diffData = { refused: e.message };
    }
    mountConfigDiffCard();
  }

  function boot() {
    loadConfigDiff("");
    document.getElementById("tab-settings")?.addEventListener("click", () => loadConfigDiff(""));
    window.addEventListener("z9:signed-in", () => loadConfigDiff(""));
    window.addEventListener("z9:langchange", mountConfigDiffCard);
  }

  boot();
})();
