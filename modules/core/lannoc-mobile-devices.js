/* Z9 Control Center — Mobile page (/mobile): Devices tab (search, filters, detail drawer, Wake-on-LAN, QR jump). */
(() => {
  "use strict";

  const M = window.LanMapMobile;
  const { t, ico, esc, $, setHtml, setTxt, ago, toast, go, S, nodeState, isInfra, firstIp } = M;

  const DEV_FILTERS = [
    ["problems", "v69MobFltProblems", "Offline first"],
    ["infra", "v69MobFltInfra", "Infrastructure"],
    ["all", "v69MobFltAll", "All A–Z"],
  ];

  function renderDevices() {
    setHtml("m-dev-filters", DEV_FILTERS.map(([k, tk, fb]) => `<button type="button" class="btn sm${S.devFilter === k ? " accent" : ""}" data-flt="${k}">${esc(t(tk, fb))}</button>`).join(""));
    document.querySelectorAll("[data-flt]").forEach((b) => b.addEventListener("click", () => { S.devFilter = b.dataset.flt; renderDevices(); }));
    const q = ($("m-dev-search")?.value || "").trim().toLowerCase();
    const order = { down: 0, unknown: 1, up: 2 };
    let list = S.nodes.filter((n) => !q || [n.id, n.label, firstIp(n), (n.ips || []).join(" "), n.mac, n.vendor, n.room, n.hostname].join(" ").toLowerCase().includes(q));
    if (S.devFilter === "infra") list = list.filter(isInfra);
    list.sort((a, b) => (S.devFilter === "all" ? 0 : order[nodeState(a)] - order[nodeState(b)]) || String(a.label || a.id).localeCompare(String(b.label || b.id)));
    setTxt("m-dev-cnt", list.length);
    setHtml("m-dev-list", list.length ? list.slice(0, 80).map((n) => {
      const st = nodeState(n);
      const open = S.openDev === n.id;
      return `
        <div class="row tap" data-dev="${esc(n.id)}">
          <div class="main"><b><span class="dot ${st}"></span>${esc(n.label || n.id)}</b><div class="muted">${esc([firstIp(n), n.room].filter(Boolean).join(" · "))}</div></div>
          <span class="badge ${st === "up" ? "ok" : (st === "down" ? "err" : "")}">${esc(st === "up" ? t("v47MobOnline", "Online") : (st === "down" ? t("v47MobOffline", "Offline") : t("v69StUnknown", "Unknown")))}</span>
        </div>
        ${open ? `<div class="detail"><dl>
          ${[["IP", (n.ips || [n.ip]).filter(Boolean).join(", ")], ["MAC", n.mac], [t("v69MobVendor", "Vendor"), n.vendor], [t("v69MobRoom", "Room"), n.room], [t("v69MobType", "Type"), n.category || n.type], [t("v69MobLastSeen", "Last seen"), n.lastSeen && st !== "up" ? ago(n.lastSeen) : ""]]
            .filter((x) => x[1]).map((x) => `<dt>${esc(x[0])}</dt><dd>${esc(x[1])}</dd>`).join("")}
          </dl><div class="grid2">
            ${n.mac && st !== "up" ? `<button type="button" class="btn" data-wol="${esc(n.mac)}" data-lbl="${esc(n.label || n.id)}">${ico("power", 14)} ${esc(t("v69MobWake", "Wake (WoL)"))}</button>` : ""}
            <button type="button" class="btn" data-tkt-dev="${esc(n.label || n.id)}">${ico("tag", 14)} ${esc(t("v69MobTktFor", "Ticket"))}</button>
          </div></div>` : ""}`;
    }).join("") + (list.length > 80 ? `<div class="muted" style="padding-top:6px">${esc(t("v69MobMore", "Showing 80 — refine the search to see the rest."))}</div>` : "")
      : `<div class="muted">${esc(t("v69MobNoDev", "No matching devices."))}</div>`);
    document.querySelectorAll("#m-dev-list [data-dev]").forEach((r) => r.addEventListener("click", () => { S.openDev = S.openDev === r.dataset.dev ? "" : r.dataset.dev; renderDevices(); }));
    document.querySelectorAll("[data-wol]").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true;
      try { await M.post("/api/v41/wol/send", { mac: b.dataset.wol }); toast("✓ " + t("v69MobWolSent", "Wake-up packet sent to") + " " + b.dataset.lbl); }
      catch (e) { toast("⚠ " + e.message); }
      finally { b.disabled = false; }
    }));
    document.querySelectorAll("[data-tkt-dev]").forEach((b) => b.addEventListener("click", () => {
      go("pane-tickets");
      $("m-tkt-subj").value = b.dataset.tktDev + ": ";
      $("m-tkt-subj").focus();
    }));
  }

  const showDevice = (id) => {
    go("pane-devices");
    const n = S.nodes.find((x) => x.id === id || (x.ips || []).includes(id) || String(x.mac || "").toLowerCase() === String(id).toLowerCase());
    S.openDev = n ? n.id : "";
    S.devFilter = "all";
    $("m-dev-search").value = n ? (n.label || n.id) : id;
    renderDevices();
  };

  $("m-dev-search")?.addEventListener("input", renderDevices);
  Object.assign(M, { renderDevices, showDevice });
})();
