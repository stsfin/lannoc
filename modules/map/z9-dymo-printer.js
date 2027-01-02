/* Z9 Control Center — Prints a label on a DYMO printer (Tools, QR & Cable Print Studio), without the print dialog of the browser.
 *
 * The page asks the web service of DYMO Connect on the computer where the browser runs, as DYMO's own framework does
 * (https://github.com/dymosoftware/dymo-connect-framework, MIT). The server has no part in it: the printer is not there.
 * Printers that the server reaches by itself: z9-label-printers.js. The label is sent as one picture (z9-label-picture.js). */
(() => {
  "use strict";

  const { t, esc, trMsg, toast } = window.Z9Core;
  const { picture, show: showPicture } = window.Z9LabelPicture;
  const KEPT = "z9_dymo_v1"; // of this browser: { at, printers, printer, own: { name, xml } }
  const PORTS = Array.from({ length: 10 }, (_, i) => 41951 + i);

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
      showPicture(seen, label(), chosen().m);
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
