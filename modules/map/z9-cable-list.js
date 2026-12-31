/* Z9 Control Center — The cables of the map and of the cable book, with what goes on their labels: name, both ends and QR code. */
(() => {
  "use strict";

  const { trMsg, fetchJson } = window.Z9Core;
  const joined = (parts) => parts.filter(Boolean).join(" · ");
  const port = (v) => (!v || v === "—" ? "" : /^\d+$/.test(v) ? `P${v}` : String(v));
  const vlan = (v) => (/^\d/.test(v || "") ? `VLAN ${v}` : v);
  const opens = (x) => location.origin + x.open;

  function ofMap(r) {
    const from = joined([r.srcName, port(r.srcPort)]), to = joined([r.dstName, port(r.dstPort)]);
    const own = !r.cableId.startsWith("CBL-"); // an ID that somebody chose is the name of the cable
    return {
      id: r.cableId, from, to, kind: r.label || r.type, confirmed: r.confirmed, qr: opens(r),
      title: own ? r.cableId : from,
      sub: joined([own ? `${from} ↔ ${to}` : `↔ ${to}`, vlan(r.vlan), !own && r.cableId]),
      words: [r.cableId, from, to, r.dstIp, r.vlan, r.type, r.label],
    };
  }

  function ofBook(e) {
    const own = e.cableId !== String(e.id).toUpperCase();
    const at = joined([e.switchName, port(e.switchPort)]), panel = e.patchPort ? `${e.patchPanel}/${e.patchPort}` : "";
    const ends = [panel, joined([e.wallJack, e.room, e.deviceLabel])].filter(Boolean);
    const title = own ? e.cableId : at || e.wallJack || panel;
    return {
      id: e.cableId, title, kind: e.cableType, qr: opens(e),
      sub: joined([title !== at && at, ends.join(" ↔ "), e.cableType, vlan(e.vlan), !own && e.cableId]),
      words: [e.cableId, at, panel, e.patchPanel, e.wallJack, e.room, e.deviceLabel, e.deviceIp, e.cableType, e.vlan, e.note],
    };
  }

  const map = async () => (await fetchJson("/api/v39/port-matrix")).rows.map(ofMap);
  const book = async () => (await fetchJson("/api/v45/cable-book")).entries.map(ofBook);

  // For the search of Z9AssetPicker. When one of the two can't be read, there is still the other.
  async function load() {
    const got = await Promise.allSettled([map(), book()]);
    return {
      assets: got.flatMap((x) => x.value || []).map((x) => ({ ...x, words: x.words.join(" ").toLowerCase() }))
        .sort((a, b) => a.title.localeCompare(b.title, undefined, { numeric: true })),
      fault: got.filter((x) => x.reason).map((x) => trMsg(x.reason.message)).join(" · "),
    };
  }

  window.Z9CableList = { load, map };
})();
