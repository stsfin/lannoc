/* Z9 Control Center — The cables of the map and of the cable book, one list, with what goes on their labels: name, both ends and QR code. */
(() => {
  "use strict";

  const { trMsg, fetchJson } = window.Z9Core;
  const joined = (parts) => parts.filter(Boolean).join(" · ");
  const port = (v) => (!v || v === "—" ? "" : /^\d+$/.test(v) ? `P${v}` : String(v));
  const vlan = (v) => (/^\d/.test(v || "") ? `VLAN ${v}` : v);
  const opens = (x) => location.origin + x.open;

  function ofMap(r) {
    const from = joined([r.srcName, port(r.srcPort)]), to = joined([r.dstName, port(r.dstPort)]);
    const own = r.ownId; // an ID that somebody chose is the name of the cable
    return {
      id: r.cableId, from, to, kind: r.label || r.type, confirmed: r.confirmed, qr: opens(r),
      title: own ? r.cableId : from,
      sub: joined([own ? `${from} ↔ ${to}` : `↔ ${to}`, vlan(r.vlan), !own && r.cableId]),
      words: [r.cableId, from, to, r.dstIp, r.vlan, r.type, r.label, r.wallJack, r.room, r.patchPanel, r.patchPort, r.note],
    };
  }

  // A cable that is only written down: its ends are a wall jack and a patch panel.
  function ofBook(r) {
    const at = joined([r.srcName, port(r.srcPort)]), panel = r.patchPort ? `${r.patchPanel}/${r.patchPort}` : "";
    const ends = [panel, joined([r.wallJack, r.room, r.dstName])].filter(Boolean);
    const title = r.ownId ? r.cableId : at || r.wallJack || panel;
    return {
      id: r.cableId, title, kind: r.cableType, qr: opens(r),
      sub: joined([title !== at && at, ends.join(" ↔ "), r.cableType, vlan(r.vlan), !r.ownId && r.cableId]),
      words: [r.cableId, at, panel, r.patchPanel, r.wallJack, r.room, r.dstName, r.dstIp, r.cableType, r.vlan, r.note],
    };
  }

  const rows = async () => (await fetchJson("/api/v39/port-matrix")).rows;
  const map = async () => (await rows()).filter((r) => r.linkId).map(ofMap);

  // For the search of Z9AssetPicker.
  async function load() {
    try {
      const assets = (await rows()).map((r) => (r.linkId ? ofMap(r) : ofBook(r)));
      return { assets: assets.map((x) => ({ ...x, words: x.words.join(" ").toLowerCase() })).sort((a, b) => a.title.localeCompare(b.title, undefined, { numeric: true })), fault: "" };
    } catch (e) { return { assets: [], fault: trMsg(e.message) }; }
  }

  window.Z9CableList = { load, map };
})();
