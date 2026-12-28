/* Z9 Control Center — The Zigbee & Matter tab: its devices by hub. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const {
    S, canvasWrap, applyTransform, getNode, isZigbeeChildNode, getNodeProtocolKind, getNodeOnlineState, iconHtml,
    render, renderInspector,
  } = P;

  function renderZigbeeTab() {
    const tbody = document.getElementById("zigbee-table-body");
    const summary = document.getElementById("zigbee-tab-summary");
    if (!tbody) return;
    const rows = (S.data.nodes || []).filter(isZigbeeChildNode).sort((a, b) => {
      const ra = a.room || "zzz", rb = b.room || "zzz";
      if (ra !== rb) return ra.localeCompare(rb);
      return (a.label || "").localeCompare(b.label || "");
    });
    // "" when the hub does not say: a thermostat behind Home Assistant can be anything
    const protoOf = (n) => ({ matter: "Matter", zigbee: "Zigbee", zwave: "Z-Wave", thread: "Thread" }[n.protocol] || (n.dirigeraId || n.hueId ? "Zigbee" : ""));
    let onlineCount = 0, offlineCount = 0;
    const byProto = {};
    rows.forEach(n => {
      if (protoOf(n)) byProto[protoOf(n)] = (byProto[protoOf(n)] || 0) + 1;
      const st = getNodeOnlineState(n);
      if (st === true) onlineCount++;
      else if (st === false) offlineCount++;
    });
    if (summary) {
      const tt = (k, fb) => window.LanMapI18n?.t?.(k, fb) || fb;
      const devWord = rows.length === 1 ? tt("ui.device", "device") : tt("ui.devices", "devices");
      const onWord = tt("ui.onlineLower", "online");
      const offWord = tt("ui.offlineLower", "offline");
      summary.textContent = `${rows.length} ${devWord} (${Object.entries(byProto).map(([p, c]) => `${c} ${p} · `).join("")}${onlineCount} ${onWord}${offlineCount ? ` · ${offlineCount} ${offWord}` : ""})`;
    }
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:24px">${esc(window.LanMapI18n?.t?.("ui.dirigeraNoPairedDevs", "No paired Zigbee/Matter devices reported yet.") || "No paired Zigbee/Matter devices reported yet.")}</td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map(n => {
      const protoLabel = protoOf(n);
      const up = (S.data.links || []).find(l => l.to === n.id);
      const upNode = up ? getNode(up.from) : null;
      const hubLabel = n.zigbee?.hub || n.matter?.hub || n.source || (upNode ? upNode.label : "") || "";
      const onlineState = getNodeOnlineState(n);
      const tt = (k, fb) => window.LanMapI18n?.t?.(k, fb) || fb;
      const statusHtml = typeof onlineState === "boolean"
        ? `<span class="status-pill" style="color:${onlineState ? 'var(--green)' : 'var(--red)'}"><span style="width:7px;height:7px;border-radius:50%;background:${onlineState ? '#22c55e' : '#ef4444'}"></span>${onlineState ? tt("ui.online", "Online") : tt("ui.offline", "Offline")}</span>`
        : `<span class="status-pill" style="color:var(--muted)">${tt("ui.unknown", "Unknown")}</span>`;
      // Dirigera, Hue and Home Assistant store batteryPct; only Homey used "battery"
      const batRaw = [n.batteryPct, n.battery, n.zigbee?.battery].find((v) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)));
      const bat = batRaw === undefined ? null : Math.round(Number(batRaw));
      const batHtml = bat !== null
        ? `<span style="color:${bat <= 20 ? 'var(--red)' : bat <= 40 ? 'var(--amber)' : 'var(--green)'};font-weight:600">${bat}%</span>`
        : `<span style="color:var(--muted)">—</span>`;
      const infoParts = [];
      const liveState = n.state || n.zigbee?.state || n.matter?.state || n.dirigeraMeta?.stateSummary || n.hueMeta?.stateSummary || n.haClimate?.summary;
      if (liveState) infoParts.push(window.LanMapHubState.text(liveState));
      if (n.zigbee?.lqi != null) infoParts.push(`LQI ${n.zigbee.lqi}`);
      if (n.model) infoParts.push(String(n.model));
      const infoText = infoParts.length ? infoParts.join(" · ") : (n.notes || "—");
      return `<tr class="${onlineState === false ? "row-offline" : ""}" data-nid="${esc(n.id)}">
        <td><div style="display:flex;align-items:center;gap:6px;font-weight:600">${iconHtml(n, 15)}<span>${esc(n.label)}</span></div><div style="font-size:11px;color:var(--muted);margin-left:21px">${esc(n.vendor || "")}</div></td>
        <td><span style="font-weight:600">${esc(protoLabel)}</span>${hubLabel ? ` <span style="color:var(--muted)">${protoLabel ? "· " : ""}${esc(hubLabel)}</span>` : ""}</td>
        <td>${esc(n.room || "—")}</td>
        <td>${statusHtml}</td>
        <td>${batHtml}</td>
        <td style="font-size:12px;color:var(--muted)">${esc(infoText)}</td>
        <td><button type="button" class="btn xs zigbee-inspect-btn" data-nid="${esc(n.id)}">${esc(tt("ui.inspect", "Inspect"))}</button></td>
      </tr>`;
    }).join("");

    const inspectNode = (nid) => {
      const target = getNode(nid);
      window.LanMapMultiSelect.clear(true);
      S.selected = { kind: "node", id: nid };
      P.switchTab("map", { focusNodeId: nid });
      if (target && isZigbeeChildNode(target) && !S.showZigbeeInline && S.protocolSubMap !== getNodeProtocolKind(target)) {
        S.protocolSubMap = getNodeProtocolKind(target);
      }
      if (target) {
        const rect = canvasWrap.getBoundingClientRect();
        S.view.x = rect.width / 2 - target.x * S.view.scale;
        S.view.y = rect.height / 2 - target.y * S.view.scale;
        applyTransform();
      }
      render();
      renderInspector();
    };
    tbody.querySelectorAll(".zigbee-inspect-btn").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        inspectNode(btn.dataset.nid);
      });
    });
    tbody.querySelectorAll("tr[data-nid]").forEach(tr => {
      tr.addEventListener("click", () => inspectNode(tr.dataset.nid));
    });
  }

  document.getElementById("btn-zigbee-tab-open-submap")?.addEventListener("click", () => {
    P.switchTab("map");
    window.LanMapApp?.setProtocolSubMap?.("zigbee");
  });
  document.getElementById("btn-matter-tab-open-submap")?.addEventListener("click", () => {
    P.switchTab("map");
    window.LanMapApp?.setProtocolSubMap?.("matter");
  });

  Object.assign(P, { renderZigbeeTab });
  renderZigbeeTab();
})();
