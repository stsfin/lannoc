/* Z9 Control Center — Compares the versions that devices report with a short list of versions that are no longer updated. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, get, fillOut } = window.LanMapNocSuite;

  const verdict = (it) => ({ fwOldRouterOs: t("fwOldRouterOs", "RouterOS 6: the old main version"), fwOldSystem: t("fwOldSystem", "No longer updated by its maker") }[it.note]
    || (it.status === "unlisted" ? t("fwUnlisted", "Not on the list of old versions") : t("unknown", "Unknown")));

  const tableHtml = (items) => `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th>${esc(t("colModel", "Model"))}</th><th>${esc(t("colFirmware", "Firmware"))}</th><th>${esc(t("colStatus", "Status"))}</th></tr></thead><tbody>${
    items.map((it) => `<tr><td>${esc(it.label)}</td><td>${esc(it.model || it.vendor || "—")}</td><td>${esc(it.firmware || "—")}</td><td><span class="badge ${it.status === "outdated" ? "warn" : ""}">${esc(verdict(it))}</span></td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("shield", t("firmwareEolTitle", "Hardware / Firmware Lifecycle & EOL Tracker"), t("firmwareEolDesc", "Compares the versions your devices report with a short list of old ones. It does not tell whether a version is the newest."))}
      <button type="button" class="btn xs" id="nocp-fw-run">${esc(t("scanFirmwareBtn", "Check Firmware & EOL"))}</button>
      <div id="nocp-fw-out" style="margin-top:8px"></div>
    `;
    box.querySelector("#nocp-fw-run").onclick = (ev) => fillOut(box.querySelector("#nocp-fw-out"), async () => tableHtml((await get("/api/noc/firmware-eol")).items || []), ev.currentTarget);
  }

  addBox("diagplus", 30, draw);
})();
