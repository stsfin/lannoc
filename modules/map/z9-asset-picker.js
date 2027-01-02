/* Z9 Control Center — Finds an asset of the map or RMM, or a cable, for its label (Tools, QR & Cable Print Studio and 3D Tags): name, address, place and QR code.
 * And a device of the map for a self-healing rule. */
(() => {
  "use strict";

  const { t, esc, trMsg, fetchJson, rmmHeaders, nodeIp } = window.Z9Core;
  const SHOWN = 50;

  const low = (v) => String(v ?? "").trim().toLowerCase();
  const joined = (parts) => parts.filter(Boolean).join(" · ");
  const opens = (id) => `${location.origin}${location.pathname}?node=${encodeURIComponent(id)}`;
  const serialOf = (a) => a?.serial || a?.serial_number || "";

  // An endpoint and its map device are one asset. The address does not count: two sites may use the same ones.
  function sameDevice(nodes, agents) {
    const ids = new Set(nodes.map((n) => String(n.id)));
    const byMac = new Map(), byName = new Map();
    for (const n of nodes) {
      if (low(n.mac)) byMac.set(low(n.mac), String(n.id));
      for (const name of [n.dhcpName, n.label]) if (low(name)) byName.set(low(name), String(n.id));
    }
    const found = new Map();
    const linked = (a) => ids.has(String(a.linked_topology_node_id || ""));
    for (const a of [...agents].sort((x, y) => linked(y) - linked(x))) {
      const id = linked(a) ? String(a.linked_topology_node_id) : byMac.get(low(a.mac)) || byName.get(low(a.hostname));
      if (id && !found.has(id)) found.set(id, a);
    }
    return found;
  }

  function assetsOf(nodes, agents) {
    const pairs = sameDevice(nodes, agents), onMap = new Set(pairs.values());
    const ofNode = (n) => {
      const a = pairs.get(String(n.id)), title = n.label || n.name || n.id, serial = n.asset?.serial || serialOf(a);
      return {
        title, id: String(n.id), ip: nodeIp(n), qr: opens(n.id), rmm: Boolean(a), kind: window.Z9App?.categoryLabel?.(n.category) || "",
        sub: joined([nodeIp(n), n.room || n.site, serial && `S/N ${serial}`]),
        words: [title, n.id, n.ip, ...(n.ips || []), n.mac, n.dhcpName, n.vendor, n.model, n.room, n.rack, n.site, serial, a?.hostname, a?.customer_name],
      };
    };
    // "rmm:" in the code: an endpoint that is not on the map (z9-device-runbook.js, z9_companion_device.py)
    const ofAgent = (a) => ({
      title: a.hostname || a.agent_id, qr: opens(`rmm:${a.agent_id}`), rmm: true, kind: a.os || "",
      sub: joined([a.ip, a.location?.room || a.site, serialOf(a) && `S/N ${serialOf(a)}`]),
      words: [a.hostname, a.agent_id, a.ip, a.mac, a.manufacturer, a.model, a.location?.room, a.site, a.customer_name, serialOf(a)],
    });
    return [...nodes.map(ofNode), ...agents.filter((a) => !onMap.has(a)).map(ofAgent)]
      .map((x) => ({ ...x, words: x.words.map(low).join(" ") }))
      .sort((a, b) => String(a.title).localeCompare(String(b.title), undefined, { numeric: true }));
  }

  async function loadAssets() {
    const nodes = (window.Z9App?.getData?.()?.nodes || []).filter((n) => n?.id);
    try {
      const agents = (await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() })).agents || [];
      return { assets: assetsOf(nodes, agents.filter((a) => !a.revoked)), fault: "" };
    } catch (e) { // without RMM, or without the right to see it, there is the map
      return { assets: assetsOf(nodes, []), fault: [401, 403, 404].includes(e.status) ? "" : `RMM: ${trMsg(e.message)}` };
    }
  }

  // What is watched for being offline: only the map, and no devices that are often away. typed: what the server finds the device by,
  // which is the name as long as no other device has it.
  function loadWatched() {
    const all = (window.Z9App?.getData?.()?.nodes || []).filter((n) => n?.id);
    const alone = (what) => what && all.filter((n) => [n.id, n.label, n.ip, ...(n.ips || [])].map(low).includes(low(what))).length === 1;
    const assets = assetsOf(all.filter((n) => !n.mobileDevice), []).map((x) => ({ ...x, typed: [x.title, x.ip].find(alone) || x.id }));
    return { assets, fault: "" };
  }

  // Three kinds: the assets, the cables of z9-cable-list.js, and the devices for a rule, which bring a field of their own.
  const KINDS = {
    asset: { load: loadAssets, label: () => t("assetFindLbl", "Find an asset on the map or in RMM"), hint: () => t("assetFindPh", "Name, IP or MAC address, serial number…") },
    cable: { load: () => window.Z9CableList.load(), label: () => t("cableFindLbl", "Find a cable on the map or in the cable book"), hint: () => t("cableFindPh", "Cable ID, device, port, wall jack, room…") },
  };

  KINDS.watched = { load: loadWatched };

  const html = (id = "v47-ps", kind = "asset") => `
    <label class="hint">🔎 ${esc(KINDS[kind].label())}
      <input id="${id}-find" data-kind="${kind}" type="search" autocomplete="off" style="width:100%;box-sizing:border-box;margin-top:3px" placeholder="${esc(KINDS[kind].hint())}" />
    </label>
    <div id="${id}-found" data-found style="display:none;max-height:230px;overflow:auto;border:1px solid var(--border);border-radius:8px;margin-top:4px"></div>`;

  const rowHtml = (x, i) => `<button type="button" data-asset="${i}" style="display:flex;justify-content:space-between;align-items:center;gap:8px;width:100%;text-align:start;padding:6px 10px;border:0;border-bottom:1px solid var(--border);background:transparent;color:inherit;cursor:pointer;font-size:12px">
      <span style="min-width:0;overflow-wrap:anywhere"><strong>${esc(x.title)}</strong> <span class="hint" style="margin:0">${esc(x.sub)}</span></span>
      <span style="flex-shrink:0;display:flex;gap:4px">${x.kind ? `<span class="badge" style="font-size:10px">${esc(x.kind)}</span>` : ""}${x.rmm ? `<span class="badge" style="font-size:10px">RMM</span>` : ""}</span>
    </button>`;
  const noteHtml = (text) => `<div class="hint" style="padding:8px 10px;margin:0">${esc(text)}</div>`;

  // pick(asset) gets the title, sub and qr of the asset that was chosen. With pickAll(assets) there is a button for all that match.
  function wire(box, pick, pickAll) {
    const input = box.querySelector("input[type=search]"), list = box.querySelector("[data-found]");
    let loading = null;
    const close = () => { list.style.display = "none"; };
    async function show() {
      list.style.display = "block";
      if (!loading) list.innerHTML = noteHtml(t("commonLoading", "Loading…"));
      const { assets, fault } = await (loading ||= KINDS[input.dataset.kind].load());
      const words = low(input.value).split(/\s+/).filter(Boolean);
      const hits = assets.filter((x) => words.every((w) => x.words.includes(w)));
      list.innerHTML = (fault ? noteHtml(`⚠️ ${fault}`) : "")
        + (pickAll && hits.length > 1 ? `<button type="button" class="btn xs" data-all style="margin:6px 10px">➕ ${esc(t("tag3dAddAll", "Add all {n}").replace("{n}", String(hits.length)))}</button>` : "") + (hits.slice(0, SHOWN).map(rowHtml).join("") || noteHtml(t("epMergeNone", "Nothing matches.")))
        + (hits.length > SHOWN ? noteHtml(t("epMergeMore", "{n} more: refine the search").replace("{n}", String(hits.length - SHOWN))) : "");
      list.querySelector("[data-all]")?.addEventListener("click", () => { close(); pickAll(hits); });
      list.querySelectorAll("[data-asset]").forEach((b) => b.addEventListener("click", () => {
        const x = hits[Number(b.dataset.asset)];
        input.value = x.typed || x.title;
        close();
        pick?.(x);
      }));
    }
    input.addEventListener("focus", () => { loading = null; input.select(); show(); }); // each time, for what was added meanwhile
    input.addEventListener("input", show);
    list.addEventListener("mousedown", (e) => e.preventDefault()); // a click in the list leaves the cursor in the field
    box.addEventListener("focusout", (e) => { if (!box.contains(e.relatedTarget)) close(); });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Escape") close();
      if (e.key === "Enter" && e.target === input) { e.preventDefault(); list.querySelector("[data-asset]")?.click(); }
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const rows = [...list.querySelectorAll("[data-asset]")], at = rows.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1);
      (at < 0 ? input : rows[Math.min(at, rows.length - 1)])?.focus();
    });
  }

  window.Z9AssetPicker = { html, wire };
})();
