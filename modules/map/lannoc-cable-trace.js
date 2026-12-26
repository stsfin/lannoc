/* Z9 Control Center — Follows the links of the map from a device to the router, with the ports, VLANs and the UPS that feeds it. */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut, nodeOptions } = window.LanMapNocSuite;

  function pathHtml(d) {
    const chain = (d.hops || []).map((h) => `<span class="badge ok">${esc(h.label)}${h.port ? ` [${esc(h.port)}]` : ""}${h.vlan ? ` VLAN ${esc(h.vlan)}` : ""}</span>`).join(" → ");
    const ups = (d.poweredBy || []).map((u) => `<span class="badge">${ico("battery", 12)} ${esc(u.label)}</span>`).join(" ");
    return `<div style="margin:6px 0">${chain} ${ups ? ` ← ${ups}` : ""}</div>${d.reachesRouter === false ? `<div class="hint">${esc(t("traceNoRouter", "The map has no unbroken line of links from this device to a router."))}</div>` : ""}`;
  }

  function draw(box) {
    box.innerHTML = `
      ${boxHead("activity", t("pathTracerTitle", "Interactive Cable Tracer & Rack Power Tree"), t("pathTracerDesc", "Trace every switch port, VLAN hop, and upstream UPS power source from any selected device back to your WAN gateway."))}
      <div class="nocp-row">
        <select id="nocp-tr-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option>${nodeOptions()}</select>
        <button type="button" class="btn primary xs" id="nocp-tr-run">${esc(t("tracePathBtn", "Trace Path"))}</button>
      </div>
      <div id="nocp-tr-out"></div>
    `;
    const sel = box.querySelector("#nocp-tr-node");
    box.querySelector("#nocp-tr-run").onclick = (ev) => {
      const id = sel.selectedOptions[0].dataset.nid;
      if (!id) { sel.focus(); return; }
      fillOut(box.querySelector("#nocp-tr-out"), async () => pathHtml(await get(`/api/noc/trace-path?nodeId=${encodeURIComponent(id)}`)), ev.currentTarget);
    };
  }

  addBox("diagplus", 10, draw);
})();
