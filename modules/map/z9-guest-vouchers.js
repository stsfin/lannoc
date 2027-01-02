/* Z9 Control Center — Guest vouchers (Tools, Guest Wi-Fi): one press makes a code on the UniFi console and prints it as a small label. */
(() => {
  "use strict";

  const { t, esc, ico, press, toast, fetchOk, postJson, authHeaders, askDelete, serverText, printHtml, qrSvg, drawCard } = window.Z9Core;
  const Printers = window.Z9LabelPrinters;
  const KEPT = "z9_guest_vouchers"; // what this browser chose last: { console, network, minutes, devices }
  const MINUTES = [60, 240, 480, 1440, 4320, 10080, 43200];
  const DEVICES = [1, 2, 3, 5, 0];

  const read = () => { try { return JSON.parse(localStorage.getItem(KEPT)) || {}; } catch (_) { return {}; } };
  const load = (id) => fetchOk(`/api/guest-vouchers${id ? `?console=${encodeURIComponent(id)}` : ""}`, { headers: authHeaders() });

  // "8 hours", "3 days", in the language of the page
  function long(minutes) {
    const [n, unit] = minutes % 1440 === 0 ? [minutes / 1440, "day"] : minutes % 60 === 0 ? [minutes / 60, "hour"] : [minutes, "minute"];
    return new Intl.NumberFormat(window.Z9I18n?.getLang?.() || "en", { style: "unit", unit, unitDisplay: "long" }).format(n);
  }
  const many = (n) => (n ? String(n) : "∞");

  // The label: network, code and how long it is valid. The QR code joins the network; the guest then types the code.
  const labelOf = (v, network) => ({
    type: network?.qr ? "wifi" : "walljack", title: v.code, qr: network?.qr || "",
    sub: [network?.name, `${t("guestVchFor", "Valid for")}: ${long(v.minutes).replace(/\s/g, "\u00a0")}`].filter(Boolean).join(" · "),
  });

  function onPaper(v, network) {
    const l = labelOf(v, network);
    printHtml(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(l.title)}</title></head><body style="font-family:system-ui,sans-serif;padding:24px;display:flex;gap:16px;align-items:center">
      ${l.qr ? qrSvg(l.qr, 130) : ""}<div><div style="font-size:30px;font-weight:800">${esc(l.title)}</div><div style="font-size:15px">${esc(l.sub)}</div></div></body></html>`);
  }

  async function mount(box) {
    let d, saved, printers;
    try {
      d = await load();
      if (d.consoles.length) {
        const id = (d.consoles.find((c) => c.id === read().console) || d.consoles[0]).id;
        [d, printers] = await Promise.all([load(id), Printers.load()]);
        d.id = id;
      }
      saved = read();
    } catch (e) {
      box.innerHTML = e.key === "errNoPermission" ? "" : `<div class="settings-card" style="margin:0"><div class="settings-card-head"><h3>${ico("ticket", 16)} ${esc(t("guestVchTitle", "Guest vouchers"))}</h3></div><div class="hint">⚠️ ${esc(e.message)}</div></div>`;
      return;
    }
    const pick = (name, label, rows, now) => `<label class="hint" style="display:flex;flex-direction:column;gap:3px">${esc(label)}<select data-v="${name}">${rows.map(([id, text]) => `<option value="${esc(id)}" ${String(id) === String(now) ? "selected" : ""}>${esc(text)}</option>`).join("")}</select></label>`;
    const head = `<div class="settings-card-head"><h3>${ico("ticket", 16)} ${esc(t("guestVchTitle", "Guest vouchers"))}</h3></div>
      <p class="hint">${esc(t("guestVchHint", "A code of its own for each guest, for a UniFi guest portal that works with vouchers. The time counts from the first use."))}</p>`;
    if (!d.consoles.length) {
      box.innerHTML = `<div class="settings-card" style="margin:0">${head}<div class="hint">${esc(t("guestVchNone", "To make vouchers here, add your UniFi console in the settings under Hardware."))}</div></div>`;
      return;
    }
    const direct = printers.printers.length > 0;
    if (!box.querySelector(".settings-card")) box.innerHTML = `<div class="settings-card" style="margin:0"></div>`;
    const card = box.firstElementChild;
    drawCard(card, `${head}
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">
        ${d.consoles.length > 1 ? pick("console", "UniFi", d.consoles.map((c) => [c.id, c.name]), d.id) : ""}
        ${d.networks.length > 1 ? pick("network", t("guestVchNetwork", "Network on the label"), d.networks.map((n) => [n.name, n.name]), saved.network) : ""}
        ${pick("minutes", t("guestVchFor", "Valid for"), MINUTES.map((m) => [m, long(m)]), saved.minutes || 1440)}
        ${pick("devices", t("guestVchDevices", "Devices per voucher"), DEVICES.map((n) => [n, many(n)]), saved.devices ?? 1)}
        <label class="hint" style="display:flex;flex-direction:column;gap:3px;flex:1;min-width:150px">${esc(t("commonProbeNotes", "Notes"))}<input type="text" data-v="note" maxlength="60" /></label>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px">
        <button type="button" class="btn xs primary" data-make="print">🖨️ ${esc(t("guestVchPrint", "Make and print"))}</button>
        ${direct ? Printers.chooser(printers, "guest-vch-printer") : ""}
        <button type="button" class="btn xs" data-make="only">${ico("plus", 12)} ${esc(t("guestVchMake", "Make only"))}</button>
      </div>
      <div class="table-card" style="margin-top:12px;overflow:auto;max-height:360px">${d.vouchers.length ? `<table class="inv-table"><thead><tr>
        <th>${esc(t("guestVchCode", "Code"))}</th><th>${esc(t("guestVchFor", "Valid for"))}</th><th>${esc(t("guestVchUsed", "Used"))}</th><th>${esc(t("commonProbeNotes", "Notes"))}</th><th></th></tr></thead><tbody>
        ${d.vouchers.map((v, i) => `<tr><td><code style="font-size:13px">${esc(v.code)}</code></td><td>${esc(long(v.minutes))}</td><td>${v.used} / ${many(v.quota)}</td><td>${esc(v.note)}</td>
          <td style="text-align:end;white-space:nowrap"><button type="button" class="btn xs" data-again="${i}" title="${esc(t("labelPrnPrint", "Print label"))}" aria-label="${esc(t("labelPrnPrint", "Print label"))}">${ico("printer", 12, true)}</button>
          <button type="button" class="btn xs danger" data-del="${i}" title="${esc(t("commonDelBtn", "Delete"))}" aria-label="${esc(t("commonDelBtn", "Delete"))}">${ico("trash", 12, true)}</button></td></tr>`).join("")}</tbody></table>`
        : `<div class="hint" style="padding:10px">${esc(t("guestVchEmpty", "No vouchers that can still be used."))}</div>`}</div>`);

    const chosen = () => Object.fromEntries([...card.querySelectorAll("[data-v]")].map((el) => [el.dataset.v, el.value.trim()]));
    const network = () => d.networks.find((n) => n.name === chosen().network) || d.networks[0];
    const keep = () => { const c = chosen(); localStorage.setItem(KEPT, JSON.stringify({ console: c.console || d.id, network: c.network, minutes: Number(c.minutes), devices: Number(c.devices) })); };
    const print = (v) => (direct ? Printers.print(printers, Printers.chosen(printers, card.querySelector("#guest-vch-printer")), labelOf(v, network())) : onPaper(v, network()));
    card.querySelectorAll("select[data-v]").forEach((el) => el.addEventListener("change", () => { keep(); if (el.dataset.v === "console") mount(box); }));
    card.querySelectorAll("[data-make]").forEach((btn) => press(btn, async () => {
      const c = chosen();
      const { voucher } = await postJson("/api/guest-vouchers/make", { console: d.id, minutes: Number(c.minutes), devices: Number(c.devices), note: c.note }, authHeaders());
      toast(serverText("guestVchMade", "Voucher {code} is ready.", { code: voucher.code }), "ok");
      card.querySelector('[data-v="note"]').value = "";
      try { if (btn.dataset.make === "print") await print(voucher); } finally { mount(box); } // it is made, also when the printer has no roll
    }));
    card.querySelectorAll("[data-again]").forEach((btn) => press(btn, () => print(d.vouchers[btn.dataset.again])));
    card.querySelectorAll("[data-del]").forEach((btn) => press(btn, async () => {
      const v = d.vouchers[btn.dataset.del];
      if (!(await askDelete(v.code))) return;
      await postJson("/api/guest-vouchers/delete", { console: d.id, id: v.id }, authHeaders());
      mount(box);
    }));
  }

  window.Z9GuestVouchers = { mount };
})();
