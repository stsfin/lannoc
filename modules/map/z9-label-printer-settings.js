/* Z9 Control Center — The settings card Label printers: the DYMO printers that the server prints on by itself. */
(() => {
  "use strict";

  const { t, esc, ico, press, toast, fetchOk, postJson, newSettingsCard, keepCard, loadOrSay, askDelete } = window.Z9Core;
  const Printers = window.Z9LabelPrinters;
  const MODELS = { 550: "LabelWriter Wireless / 550 / 550 Turbo", "5xl": "LabelWriter 5XL", 450: "LabelWriter 450" };
  const head = () => `${ico("printer", 16)} ${esc(t("labelPrnTitle", "Label printers"))}`;
  const sizeOf = (l) => `${l.id} · ${l.along} × ${l.across} mm`;

  // p: a saved printer, or {} for a new one.
  function form(d, p, done) {
    const field = (label, html) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(label)}</span>${html}</label>`;
    window.Z9UI.openModal({
      title: p.id ? t("commonRoleEdit", "Edit") : t("labelPrnAdd", "Add printer"), icon: "printer", maxWidth: "480px", closeOnBackdrop: false,
      bodyHtml: `<div style="display:flex;flex-direction:column;gap:12px">
        ${field(t("commonAppsColName", "Name"), `<input type="text" data-f="name" maxlength="60" value="${esc(p.name || "")}" />`)}
        ${field(t("epOverModel", "Model"), `<select data-f="model">${Object.entries(MODELS).map(([id, name]) => `<option value="${id}" ${id === p.model ? "selected" : ""}>${name}</option>`).join("")}</select>`)}
        ${field(t("commonIp", "IP address"), `<input type="text" data-f="address" maxlength="260" placeholder="192.168.1.60 · /dev/usb/lp0" value="${esc(p.address || "")}" />`)}
        ${field(t("labelPrnRoll", "Labels in the printer"), `<select data-f="label">${d.labels.map((l) => `<option value="${l.id}" ${l.id === p.label ? "selected" : ""}>${esc(sizeOf(l))}</option>`).join("")}</select>`)}</div>`,
      footerHtml: `<button type="button" class="btn xs" data-no>${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" data-yes>${esc(t("commonSave", "Save"))}</button>`,
      onMount: (bd, close) => {
        bd.querySelector("[data-no]").addEventListener("click", close);
        press(bd.querySelector("[data-yes]"), async () => {
          const typed = Object.fromEntries([...bd.querySelectorAll("[data-f]")].map((el) => [el.dataset.f, el.value.trim()]));
          await postJson("/api/label-printers/save", { printer: { id: p.id || "", ...typed } });
          toast(t("commonSaved", "Saved"), "ok");
          close();
          done();
        });
        setTimeout(() => bd.querySelector("input")?.focus(), 20);
      },
    });
  }

  async function check(p) {
    const r = await postJson("/api/label-printers/check", { id: p.id });
    const roll = r.roll ? ` · ${t("labelPrnRoll", "Labels in the printer")}: ${r.roll} (${r.left})` : "";
    toast(`${p.name}: ${t("dnsCtlBinReady", "Ready")}${roll}`, "ok");
  }

  async function mount() {
    const card = newSettingsCard("settings-label-printers-card", "network");
    if (!card) return;
    const d = await loadOrSay(card, head(), "/api/label-printers", mount);
    if (!d) return;
    const row = (p) => `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;padding:6px 0;border-top:1px solid var(--border)">
      <span style="min-width:0"><b>${esc(p.name)}</b><br><span class="hint">${esc([MODELS[p.model], sizeOf(d.labels.find((l) => l.id === p.label)), p.address].filter(Boolean).join(" · "))}</span></span>
      ${d.admin ? `<span style="display:inline-flex;gap:5px;flex-wrap:wrap">
        <button type="button" class="btn xs" data-check="${esc(p.id)}">${esc(t("cfgDriftCheckBtn", "Check"))}</button>
        <button type="button" class="btn xs" data-test="${esc(p.id)}">${esc(t("labelPrnTest", "Print test label"))}</button>
        <button type="button" class="btn xs" data-edit="${esc(p.id)}">${esc(t("commonRoleEdit", "Edit"))}</button>
        <button type="button" class="btn xs danger" data-del="${esc(p.id)}">${esc(t("commonDelBtn", "Delete"))}</button></span>` : ""}</div>`;
    card.innerHTML = `<div class="settings-card-head"><h3>${head()}</h3>${d.admin ? `<button type="button" class="btn xs primary" data-add>${ico("plus", 12)} ${esc(t("labelPrnAdd", "Add printer"))}</button>` : ""}</div>
      <p class="hint">${esc(t("labelPrnHint", "DYMO LabelWriter printers that the Z9 server prints on by itself, so that labels can be printed from any browser. Over the network: Wireless, 550 Turbo and 5XL. By USB at a Linux server: 550 and 450."))}</p>
      ${d.printers.map(row).join("") || `<div class="hint">${esc(t("labelPrnNone", "No label printer yet."))}</div>`}`;
    const each = (what, run) => card.querySelectorAll(`[data-${what}]`).forEach((el) => press(el, () => run(d.printers.find((p) => p.id === el.dataset[what]))));
    press(card.querySelector("[data-add]"), () => form(d, {}, mount));
    each("check", check);
    each("test", (p) => Printers.print(d, p, { type: "asset", title: p.name, sub: `Z9 Control Center · ${p.label}`, qr: `${location.origin}/` }));
    each("edit", (p) => form(d, p, mount));
    each("del", async (p) => {
      if (!(await askDelete(p.name))) return;
      await postJson("/api/label-printers/delete", { id: p.id });
      mount();
    });
  }

  keepCard(mount);
})();
