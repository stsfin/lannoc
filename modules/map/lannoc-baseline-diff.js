/* Z9 Control Center — Pins the network as it is now, and shows what has changed since. */
(() => {
  "use strict";

  const { t, trMsg, esc, postJson, serverText, errorText, askServer } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let baselinePinned = false;
  async function loadBaselineDiff() {
    const bodyEl = byId("baseline-diff-body");
    if (!bodyEl) return;
    bodyEl.innerHTML = `<div class="hint">${esc(t("ui.baselineComparing", "Comparing current topology against Golden Baseline…"))}</div>`;
    try {
      // Without a baseline the answer is an error that says so
      const res = await postJson("/api/baseline", { action: "diff" }).catch((err) => { if (err.data?.hasBaseline === false) return err.data; throw err; });
      baselinePinned = Boolean(res.hasBaseline);
      if (!res.hasBaseline) {
        bodyEl.innerHTML = `<div class="hint">${esc(errorText(res))}</div>`;
        return;
      }
      const addedN = res.addedNodes || [];
      const missN = res.missingNodes || [];
      const chgN = res.changedNodes || [];
      const addedL = res.addedLinks || [];
      const missL = res.missingLinks || [];
      const clean = !addedN.length && !missN.length && !chgN.length && !addedL.length && !missL.length;
      const tsStr = window.LanMapApp?.formatScanTime ? window.LanMapApp.formatScanTime(res.savedAt) : (res.savedAt || "");
      if (clean) {
        bodyEl.innerHTML = `<div style="color:var(--green);font-weight:600">${esc(t("ui.baselineZeroDrift", "✅ Zero drift since baseline"))} (${esc(tsStr)})</div>`;
        return;
      }
      const names = { ips: "IP", mac: "MAC", ports: t("ui.v24ColPorts", "Ports"), room: t("ui.roomWord", "Room"), vlan: "VLAN" };
      const change = (c) => `${names[c.what] || c.what}: ${c.from || "—"} → ${c.to || "—"}`;
      const sec = (title, items, col) => items.length
        ? `<div style="margin-top:6px"><b style="color:${col}">${esc(title)} (${items.length})</b><ul style="margin:3px 0 0 16px;padding:0">${items.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>`
        : "";
      bodyEl.innerHTML = `<div class="hint">${esc(t("ui.baselinePinnedAt", "Baseline pinned:"))} ${esc(tsStr)}</div>` +
        sec(t("ui.baselineMissingDev", "Missing Devices"), missN.map(n => n.label || n.id), "var(--red)") +
        sec(t("ui.baselineAddedDev", "Added Devices"), addedN.map(n => n.label || n.id), "var(--green)") +
        sec(t("ui.baselineChangedDev", "Changed Devices"), chgN.map(n => `${n.label}: ${n.details.map(change).join("; ")}`), "var(--amber)") +
        sec(t("ui.baselineMissingLink", "Missing Links"), missL, "var(--red)") +
        sec(t("ui.baselineAddedLink", "Added Links"), addedL, "var(--accent)");
    } catch (err) {
      bodyEl.innerHTML = `<div style="color:var(--danger-text)">${esc(t("ui.baselineCheckFailed", "Baseline check failed:"))} ${esc(trMsg(err.message))}</div>`;
    }
  }

  byId("btn-baseline-diff")?.addEventListener("click", () => {
    byId("baseline-modal")?.classList.add("open");
    loadBaselineDiff();
  });

  byId("btn-close-baseline")?.addEventListener("click", () => byId("baseline-modal")?.classList.remove("open"));
  byId("btn-refresh-baseline")?.addEventListener("click", loadBaselineDiff);
  window.LanMapCore.press(byId("btn-pin-baseline"), async () => {
    if (baselinePinned && !(await window.LanMapUI.confirm(serverText("baselineReplaceAsk", "Replace the saved baseline with the network as it is now? The old one can't be brought back."), { danger: true }))) return;
    try {
      const res = await askServer("/api/baseline", { action: "save" });
      window.LanMapApp?.flashBanner?.(`${serverText("baselinePinnedBanner", "📌 Pinned Golden Baseline")} (${res.nodeCount || 0} ${serverText("nodesUnit", "nodes")}, ${res.linkCount || 0} ${serverText("linksUnit", "links")})`, 3500);
      await loadBaselineDiff();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`${serverText("baselineSaveFailed", "⚠ Baseline save failed:")} ${err.message}`, 4500);
    }
  });

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") byId("baseline-modal")?.classList.remove("open"); });
})();
