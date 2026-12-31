/* Z9 Control Center — Prints a label on a DYMO printer (Tools, QR & Cable Print Studio), without the print dialog of the browser.
 *
 * The page asks the web service of DYMO Connect on the computer where the browser runs, as DYMO's own framework does
 * (https://github.com/dymosoftware/dymo-connect-framework, MIT). The server has no part in it: the printer is not there.
 * The label is drawn here and sent as one picture, so that every language and the QR code look the same on every printer. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, qrSvg } = window.Z9Core;
  const KEPT = "z9_dymo_v1"; // of this browser: { at, printers, printer, own: { name, xml } }
  const PORTS = Array.from({ length: 10 }, (_, i) => 41951 + i);
  const DPI = 300;

  const read = () => { try { return JSON.parse(localStorage.getItem(KEPT)) || {}; } catch (_) { return {}; } };
  const keep = (more) => localStorage.setItem(KEPT, JSON.stringify({ ...read(), ...more }));

  // The label roll that most people have: 89 × 28 mm, as DYMO Connect writes it. For others there is the file of an own label.
  const ADDRESS = `<?xml version="1.0" encoding="utf-8"?>
<DesktopLabel Version="1">
  <DYMOLabel Version="3">
    <Description>DYMO Label</Description>
    <Orientation>Landscape</Orientation>
    <LabelName>Address</LabelName>
    <InitialLength>0</InitialLength>
    <BorderStyle>SolidLine</BorderStyle>
    <DYMORect>
      <DYMOPoint>
        <X>0.23</X>
        <Y>0.06</Y>
      </DYMOPoint>
      <Size>
        <Width>3.21</Width>
        <Height>0.9966667</Height>
      </Size>
    </DYMORect>
    <BorderColor>
      <SolidColorBrush>
        <Color A="1" R="0" G="0" B="0"></Color>
      </SolidColorBrush>
    </BorderColor>
    <BorderThickness>1</BorderThickness>
    <Show_Border>False</Show_Border>
    <DynamicLayoutManager>
      <RotationBehavior>ClearObjects</RotationBehavior>
      <LabelObjects>
      </LabelObjects>
    </DynamicLayoutManager>
  </DYMOLabel>
  <LabelApplication>Blank</LabelApplication>
  <DataTable>
    <Columns></Columns>
    <Rows></Rows>
  </DataTable>
</DesktopLabel>`;
  const OBJECTS = /<LabelObjects\s*\/>|<LabelObjects>[\s\S]*<\/LabelObjects>/;

  // Name and printable area (inches) of a label, or null for a file that is none.
  function measure(xml) {
    const doc = new DOMParser().parseFromString(xml, "text/xml");
    if (doc.querySelector("parsererror") || !doc.querySelector("DesktopLabel > DYMOLabel") || !OBJECTS.test(xml)) return null;
    const num = (path) => Number(doc.querySelector(`DYMOLabel > DYMORect > ${path}`)?.textContent);
    const area = { x: num("DYMOPoint > X"), y: num("DYMOPoint > Y"), w: num("Size > Width"), h: num("Size > Height") };
    const fits = Object.values(area).every((v) => Number.isFinite(v) && v >= 0) && [area.w, area.h].every((v) => v >= 0.2 && v <= 12);
    return fits ? { name: doc.querySelector("DYMOLabel > LabelName")?.textContent || "DYMO", ...area } : null;
  }

  const brush = (name, a, c) => `
            <${name}>
              <SolidColorBrush>
                <Color A="${a}" R="${c}" G="${c}" B="${c}"></Color>
              </SolidColorBrush>
            </${name}>`;
  // Put in as text: DYMO Connect refuses some files that another XML writer has written anew.
  const withPicture = (xml, m, png) => xml.replace(OBJECTS, () => `<LabelObjects>
        <ImageObject>
          <Name>Z9Label</Name>
          <Brushes>${brush("BackgroundBrush", 0, 1)}${brush("BorderBrush", 1, 0)}${brush("StrokeBrush", 1, 0)}${brush("FillBrush", 0, 0)}
          </Brushes>
          <Rotation>Rotation0</Rotation>
          <OutlineThickness>1</OutlineThickness>
          <IsOutlined>False</IsOutlined>
          <BorderStyle>SolidLine</BorderStyle>
          <Margin>
            <DYMOThickness Left="0" Top="0" Right="0" Bottom="0" />
          </Margin>
          <Data>${png}</Data>
          <ScaleMode>Uniform</ScaleMode>
          <HorizontalAlignment>Center</HorizontalAlignment>
          <VerticalAlignment>Middle</VerticalAlignment>
          <ObjectLayout>
            <DYMOPoint>
              <X>${m.x}</X>
              <Y>${m.y}</Y>
            </DYMOPoint>
            <Size>
              <Width>${m.w}</Width>
              <Height>${m.h}</Height>
            </Size>
          </ObjectLayout>
        </ImageObject>
      </LabelObjects>`);

  // --- the picture ---

  function linesOf(g, text, width) {
    const lines = [];
    let line = "";
    for (const word of String(text).split(/\s+/).filter(Boolean)) {
      if (line && g.measureText(`${line} ${word}`).width <= width) { line += ` ${word}`; continue; }
      if (line) lines.push(line);
      line = "";
      for (const ch of word) { // a word that is too long for a line goes on in the next
        if (line && g.measureText(line + ch).width > width) { lines.push(line); line = ""; }
        line += ch;
      }
    }
    return line ? [...lines, line] : lines;
  }

  // The largest letters with which title and text fit; what does not fit with the smallest ones is cut off.
  function fitText(g, { title, sub }, w, h) {
    for (let px = Math.min(h * 0.34, w * 0.2); ; px *= 0.93) {
      const small = Math.max(px * 0.62, 20), last = px < 24;
      g.font = `800 ${px}px system-ui, sans-serif`;
      let head = linesOf(g, title, w);
      g.font = `500 ${small}px system-ui, sans-serif`;
      let rest = linesOf(g, sub, w);
      const high = () => head.length * px * 1.15 + rest.length * small * 1.25;
      if (last) while (high() > h && rest.length) rest = rest.slice(0, -1);
      if (last) while (high() > h && head.length > 1) head = head.slice(0, -1);
      if (last || (high() <= h && head.length <= 2)) return { px, small, head, rest, high: high() };
    }
  }

  function drawQr(g, text, x, y, size) {
    const svg = new DOMParser().parseFromString(qrSvg(text, 100) || "<none/>", "image/svg+xml").documentElement;
    const cells = Number((svg.getAttribute("viewBox") || "").split(" ")[2]);
    if (!cells) throw new Error(t("qrTooLong", "Too long for a QR code"));
    const dot = Math.floor(size / (cells - 4)); // whole dots of the printer; half of the white border is on the label already
    if (dot < 2) throw new Error(t("qrTooLong", "Too long for a QR code"));
    const at = (size - dot * cells) / 2;
    svg.querySelectorAll("g rect").forEach((r) => g.fillRect(Math.round(x + at) + r.getAttribute("x") * dot, Math.round(y + at) + r.getAttribute("y") * dot, dot, dot));
  }

  function picture(label, m) {
    const c = document.createElement("canvas");
    c.width = Math.round(m.w * DPI);
    c.height = Math.round(m.h * DPI);
    const g = c.getContext("2d"), gap = 18, wide = c.width >= c.height;
    g.fillStyle = "#fff";
    g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "#000";
    const box = { x: gap, y: gap / 2, w: c.width - 2 * gap, h: c.height - gap };
    if (["asset", "wifi"].includes(label.type)) {
      const size = wide ? Math.min(c.height, c.width * 0.45) : Math.min(c.width, c.height * 0.6);
      drawQr(g, label.qr || label.title, wide ? 0 : (c.width - size) / 2, wide ? (c.height - size) / 2 : 0, size);
      if (wide) { box.x = size + gap / 2; box.w = c.width - box.x - gap / 2; } else { box.y = size; box.h = c.height - size - gap / 2; }
    }
    const f = fitText(g, label, box.w, box.h);
    g.textBaseline = "top";
    g.textAlign = wide && label.type !== "walljack" ? "left" : "center";
    const x = g.textAlign === "left" ? box.x : box.x + box.w / 2;
    let y = box.y + Math.max(0, (box.h - f.high) / 2);
    g.font = `800 ${f.px}px system-ui, sans-serif`;
    for (const line of f.head) { g.fillText(line, x, y); y += f.px * 1.15; }
    g.font = `500 ${f.small}px system-ui, sans-serif`;
    for (const line of f.rest) { g.fillText(line, x, y); y += f.small * 1.25; }
    return c;
  }

  // --- DYMO Connect ---

  // Without a header of its own, or the browser would ask the service first, and that has no answer. The browser may ask
  // the user whether the page may reach this computer: that takes as long as it takes.
  async function ask(at, command, body) {
    const r = await fetch(`https://${at}/DYMO/DLS/Printing/${command}`, body
      ? { method: "POST", body: new URLSearchParams(body), signal: AbortSignal.timeout(60000) } : { signal: AbortSignal.timeout(60000) });
    const text = await r.text();
    if (!r.ok) throw new Error(`DYMO Connect: ${text.trim().slice(0, 300) || r.status}`);
    try { return JSON.parse(text); } catch (_) { return text; }
  }

  const notFound = () => new Error(t("dymoNotFound", "DYMO Connect was not found on this computer. Install and start it, and if the browser asks, allow this page to reach the devices of your network."));
  async function findService() {
    const alive = async (at) => { if (String(await ask(at, "StatusConnected")) !== "true") throw notFound(); return at; };
    for (const host of ["127.0.0.1", "localhost"]) { // older versions listen under the name only
      const at = await Promise.any(PORTS.map((p) => alive(`${host}:${p}`))).catch(() => "");
      if (at) return at;
    }
    throw notFound();
  }

  async function connect() {
    const at = await findService();
    const doc = new DOMParser().parseFromString(String(await ask(at, "GetPrinters")), "text/xml");
    // Whether a printer is connected is not looked at: newer versions say "no" for every one.
    const printers = [...doc.querySelectorAll("Printers > * > Name")].map((n) => n.textContent.trim()).filter(Boolean);
    if (!printers.length) throw new Error(t("dymoNoPrinter", "DYMO Connect knows no printer. Connect one and try again."));
    keep({ at, printers, printer: printers.includes(read().printer) ? read().printer : printers[0] });
  }

  async function print(label, xml, m) {
    const png = picture(label, m).toDataURL("image/png").split(",")[1];
    const job = () => ask(read().at, "PrintLabel", { printerName: read().printer, printParamsXml: "", labelXml: withPicture(xml, m, png), labelSetXml: "" });
    try { return await job(); } catch (e) {
      if (!(e instanceof TypeError)) throw e; // it has answered, or may have printed
      await connect(); // no connection: after a restart it may listen on another port
      return job();
    }
  }

  // --- the part of the page ---

  const chosen = () => {
    const own = read().own, m = own && measure(own.xml);
    return m ? { xml: own.xml, m, file: own.name } : { xml: ADDRESS, m: measure(ADDRESS), file: "" };
  };
  const mm = (inches) => Math.round(inches * 25.4);

  // label(): what is to be printed now: { type, title, sub, qr }. Gives back what draws the preview anew.
  function mount(box, label) {
    const show = () => {
      const seen = box.querySelector("[data-dymo-preview]");
      if (!seen) return;
      try {
        const c = picture(label(), chosen().m);
        c.style.cssText = "display:block;max-width:min(100%,340px);max-height:240px;border:1px solid var(--border);border-radius:6px";
        c.setAttribute("role", "img");
        c.setAttribute("aria-label", label().title);
        seen.replaceChildren(c);
      } catch (e) { seen.textContent = `⚠️ ${e.message}`; }
    };
    const busy = async (btn, work) => {
      btn.disabled = true;
      try { await work(); } catch (e) { toast(trMsg(e.message), "err"); }
      btn.disabled = false;
    };
    function draw() {
      const { printers = [], printer } = read(), { m, file: own } = chosen();
      box.innerHTML = !printers.length ? `<button type="button" class="btn xs" id="v47-ps-dymo-find">🔌 ${esc(t("dymoConnect", "Connect DYMO printer"))}</button>` : `
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v47-ps-dymo-print">🖨️ ${esc(t("dymoPrint", "Print on DYMO"))}</button>
          <select id="v47-ps-dymo-printer" class="btn xs" aria-label="DYMO" style="max-width:100%">${printers.map((p) => `<option ${p === printer ? "selected" : ""}>${esc(p)}</option>`).join("")}</select>
          <select id="v47-ps-dymo-label" class="btn xs" aria-label="${esc(t("printSizeLbl", "Label Size"))}" style="max-width:100%">
            ${own ? `<option value="own" selected>${esc(`${own} · ${mm(m.w)} × ${mm(m.h)} mm`)}</option>` : ""}
            <option value="address" ${own ? "" : "selected"}>Address · 89 × 28 mm</option>
            <option value="file">${esc(t("dymoOwn", "Own label (.dymo file)…"))}</option>
          </select>
          <button type="button" class="btn xs" id="v47-ps-dymo-find" title="${esc(t("dymoConnect", "Connect DYMO printer"))}" aria-label="${esc(t("dymoConnect", "Connect DYMO printer"))}">↻</button>
          <input type="file" accept=".dymo" hidden />
        </div>
        <div data-dymo-preview style="margin-top:8px"></div>`;
      box.querySelector("#v47-ps-dymo-find").addEventListener("click", (e) => busy(e.currentTarget, async () => { await connect(); draw(); }));
      if (!printers.length) return;
      const file = box.querySelector("input[type=file]"), size = box.querySelector("#v47-ps-dymo-label");
      box.querySelector("#v47-ps-dymo-printer").addEventListener("change", (e) => keep({ printer: e.target.value }));
      size.addEventListener("change", () => {
        if (size.value === "file") file.click();
        if (size.value !== "address") return;
        keep({ own: null });
        draw();
      });
      file.addEventListener("cancel", draw);
      file.addEventListener("change", async () => {
        const f = file.files[0];
        const xml = f && f.size < 300000 ? await f.text() : "";
        if (measure(xml)) keep({ own: { name: f.name, xml } });
        else toast(t("dymoBadFile", "This is no label of DYMO Connect. Save an empty label of the right size there, as a .dymo file."), "err");
        draw();
      });
      box.querySelector("#v47-ps-dymo-print").addEventListener("click", (e) => busy(e.currentTarget, async () => {
        const { xml, m: area } = chosen();
        await print(label(), xml, area);
        toast(t("dymoSent", "Sent to {printer}.").replace("{printer}", read().printer), "ok");
      }));
      show();
    }
    draw();
    return show;
  }

  window.Z9Dymo = { mount };
})();
