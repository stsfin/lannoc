/* Z9 Control Center — a device got a new address: asks whether the settings that still have the old one should follow.
 * Asks by itself after a scan, and adds the same choice to the dialog that combines two devices.
 */
(() => {
  "use strict";

  const URL_ = "/api/settings/device-address";
  const core = () => window.LanMapCore;
  const later = new Set();   // moves the user answered "Not now" to; asked again when the page is loaded again
  let busy = false;

  const canAsk = (inSettings) => {
    const app = window.LanMapApp;
    if (document.hidden || !app || window.LanMapViewLock?.isReadOnly?.() || (!inSettings && app.getActiveTab?.() === "settings")) return false;
    if (document.body.classList.contains("wallboard-mode") || /^#(?:wallboard|kiosk)/i.test(location.hash || "")) return false;
    return !document.querySelector(".modal-backdrop.open, .lmui-backdrop");
  };

  async function apply(from, to) {
    const r = await core().postJson(URL_, { from, to });
    core().toast(`✓ ${core().t("movedDone", "Settings changed to {to}: {list}", { to: r.to, list: r.settings.join(", ") })}`, "ok");
    window.dispatchEvent(new Event("lanmap:network-devices-changed"));  // the open settings page reads them again
    window.LanMapPrusa?.refresh?.();
  }

  async function check(address) {  // with an address: only about that one, also on the settings page
    if (busy || !canAsk(address)) return;
    busy = true;
    try {
      const { moves = [] } = await core().fetchJson(URL_);
      const m = moves.find((x) => (address ? x.from === address : !later.has(`${x.from}>${x.to}`)));
      if (!m || !canAsk(address)) return;
      later.add(`${m.from}>${m.to}`);
      const yes = await window.LanMapUI.confirm(
        core().t("movedAsk", "{name} now has the address {to}, but these settings still have the old one, {from}: {list}. Change them too?", { name: m.label, from: m.from, to: m.to, list: m.settings.join(", ") }),
        { title: core().t("movedTitle", "A device has a new address"), confirmText: core().t("movedYes", "Change the settings"), cancelText: core().t("movedLater", "Not now") });
      if (yes) await apply(m.from, m.to).catch((e) => core().toast(e.message, "err"));
    } catch (_) { /* signed out or offline: the next round asks again */ } finally { busy = false; }
  }

  // The row in the dialog that combines two devices: the one that is offline had the old address, the other one has the new.
  async function fillMergeRow(row, a, b) {
    const key = `${a.id}|${b.id}`;
    row.dataset.pair = key;
    row.innerHTML = "";
    const online = (n) => window.LanMapApp?.getNodeOnlineState?.(n);
    const [gone, here] = online(a) === false && online(b) === true ? [a, b] : online(b) === false && online(a) === true ? [b, a] : [];
    const v4 = (n) => (n.ips || []).filter((ip) => /^\d+(\.\d+){3}$/.test(ip));
    const to = here && v4(here).find((ip) => !v4(gone).includes(ip));
    if (!to || !v4(gone).length) return;
    let move;
    try { move = (await core().fetchJson(`${URL_}?from=${encodeURIComponent(v4(gone).join(","))}`)).moves[0]; } catch (_) { return; }
    if (!move || row.dataset.pair !== key) return;
    const text = core().t("movedMerge", "Also change the address from {from} to {to} in these settings: {list}", { from: move.from, to, list: move.settings.join(", ") });
    row.innerHTML = `<label class="check-row" style="margin:8px 0"><input type="checkbox" checked data-from="${core().esc(move.from)}" data-to="${core().esc(to)}" /> <span>${core().esc(text)}</span></label>`;
  }

  // Read before the dialog closes; run after the devices are combined.
  function mergeChoice(row) {
    const box = row?.querySelector("input:checked");
    if (!box) return () => {};
    const { from, to } = box.dataset;
    return () => apply(from, to).catch((e) => core().toast(e.message, "err"));
  }

  // The rows at the end of the list of merged devices, for what "Not now" left as it was.
  async function fillList(box) {
    let moves;
    try { moves = (await core().fetchJson(URL_)).moves || []; } catch (_) { return; }
    box.querySelectorAll(".moved-row").forEach((r) => r.remove());
    const esc = core().esc;
    for (const m of moves) {
      const row = document.createElement("div");
      row.className = "merge-item-row moved-row";
      row.innerHTML = `
        <div class="merge-item-meta">
          <div><b>${esc(m.label)}</b> <code>${esc(m.from)}</code> → <code>${esc(m.to)}</code></div>
          <div class="hint">${esc(core().t("movedMerge", "Also change the address from {from} to {to} in these settings: {list}", { from: m.from, to: m.to, list: m.settings.join(", ") }))}</div>
        </div>
        <button type="button" class="btn xs primary">${esc(core().t("movedYes", "Change the settings"))}</button>`;
      row.querySelector("button").addEventListener("click", async (ev) => {
        ev.target.disabled = true;
        try { await apply(m.from, m.to); row.remove(); } catch (e) { ev.target.disabled = false; core().toast(e.message, "err"); }
      });
      box.appendChild(row);
    }
  }

  // Two devices were combined without the dialog (Manual Merge): the same question, asked afterwards.
  async function askAfterMerge(primary, secondary) {
    const row = document.createElement("div");
    await fillMergeRow(row, primary, secondary);
    const box = row.querySelector("input");
    if (!box) return () => {};
    const text = row.textContent.trim();
    return async () => {
      if (await window.LanMapUI.confirm(text, { title: core().t("movedTitle", "A device has a new address"), confirmText: core().t("movedYes", "Change the settings"), cancelText: core().t("movedLater", "Not now") })) {
        await apply(box.dataset.from, box.dataset.to).catch((e) => core().toast(e.message, "err"));
      }
    };
  }

  setTimeout(() => check(), 4000);
  setInterval(() => check(), 60000);

  window.LanMapMovedDevice = { check, fillMergeRow, mergeChoice, fillList, askAfterMerge };
})();
