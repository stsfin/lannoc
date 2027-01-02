/* Z9 Control Center — Prints a label on a DYMO printer that the server reaches by itself (Settings, Label printers), from any browser.
 *
 * The label is drawn in the browser (z9-label-picture.js), turned the way the roll runs, and sent to the server as black and white dots. */
(() => {
  "use strict";

  const { t, esc, press, toast, fetchOk, postJson } = window.Z9Core;
  const { picture, show } = window.Z9LabelPicture;
  const KEPT = "z9_label_printer"; // the printer that this browser used last
  const NOT_ALONG = 7.4, NOT_ACROSS = 2.5; // millimetres at the edges of a label where the printer can't print

  const load = () => fetchOk("/api/label-printers");

  // The part of the label that can be printed, in inches, with the longer side across the picture. turned: the roll runs along it.
  function area(d, printer) {
    const size = d.labels.find((l) => l.id === printer.label);
    const along = (size.along - NOT_ALONG) / 25.4, across = Math.min((size.across - NOT_ACROSS) / 25.4, printer.head / 300);
    return { w: Math.max(along, across), h: Math.min(along, across), turned: along >= across };
  }

  // The dots in the order of the printer: line by line along the roll, the first bit of a line at its left edge.
  function dotsOf(c, turned) {
    const { data } = c.getContext("2d").getImageData(0, 0, c.width, c.height);
    const width = turned ? c.height : c.width, lines = turned ? c.width : c.height, row = Math.ceil(width / 8);
    const out = new Uint8Array(row * lines);
    for (let y = 0; y < lines; y++) for (let x = 0; x < width; x++) {
      const at = turned ? (c.height - 1 - x) * c.width + y : y * c.width + x;
      if (data[at * 4] < 128) out[y * row + (x >> 3)] |= 0x80 >> (x & 7);
    }
    let text = "";
    for (let i = 0; i < out.length; i += 8192) text += String.fromCharCode(...out.subarray(i, i + 8192));
    return { width, lines, data: btoa(text) };
  }

  // d: what load() gave. Prints and says so.
  async function print(d, printer, label, copies = 1) {
    const size = area(d, printer);
    await postJson("/api/label-printers/print", { id: printer.id, copies, ...dotsOf(picture(label, size), size.turned) });
    toast(t("dymoSent", "Sent to {printer}.").replace("{printer}", printer.name), "ok");
  }

  const remembered = (d) => d.printers.find((p) => p.id === localStorage.getItem(KEPT)) || d.printers[0];
  const chooser = (d, id) => `<select id="${id}" class="btn xs" aria-label="${esc(t("labelPrnTitle", "Label printers"))}" style="max-width:100%">${d.printers.map((p) => `<option value="${esc(p.id)}" ${p === remembered(d) ? "selected" : ""}>${esc(`${p.name} · ${p.label}`)}</option>`).join("")}</select>`;
  function chosen(d, select) {
    localStorage.setItem(KEPT, select.value);
    return d.printers.find((p) => p.id === select.value);
  }

  // In the print studio. label(): what is to be printed now. Gives back what draws the preview anew. Without a printer: nothing.
  function mount(box, label) {
    let redraw = () => {};
    load().then((d) => {
      if (!d.printers.length) return;
      box.innerHTML = `
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="label-prn-print">🖨️ ${esc(t("labelPrnPrint", "Print label"))}</button>
          ${chooser(d, "label-prn-pick")}
          <label class="hint" style="display:inline-flex;gap:4px;align-items:center">${esc(t("labelPrnCopies", "Copies"))} <input type="number" id="label-prn-copies" min="1" max="50" value="1" style="width:58px" /></label>
        </div>
        <div data-label-preview style="margin-top:8px"></div>`;
      const select = box.querySelector("#label-prn-pick"), copies = box.querySelector("#label-prn-copies");
      redraw = () => show(box.querySelector("[data-label-preview]"), label(), area(d, chosen(d, select)));
      select.addEventListener("change", redraw);
      press(box.querySelector("#label-prn-print"), () => print(d, chosen(d, select), label(), Number(copies.value) || 1));
      redraw();
    }).catch((e) => { if (e.key !== "moduleDisabled") box.textContent = `⚠️ ${e.message}`; });
    return () => redraw();
  }

  window.Z9LabelPrinters = { load, print, chooser, chosen, mount };
})();
