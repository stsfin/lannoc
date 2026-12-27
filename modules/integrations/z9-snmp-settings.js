/* Z9 Control Center — SNMP: the settings card, own queries with a test, and the sync. */
(() => {
  "use strict";

  const { t, esc, serverText, showBoxMsg, askServer, cardButton, fillFields, onSettings, refreshSettings, saveSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let snmpQueriesState = [];
  let snmpQueriesChanged = false; // added or removed, but not saved yet

  const showSnmpMsg = (kind, text) => showBoxMsg("set-snmp-msg", kind, text);
  const populateSnmpNodeSelect = () => {
    const sel = byId("set-snmp-q-node");
    if (!sel) return;
    const curVal = sel.value;
    const nodes = (window.LanMapApp?.getData?.()?.nodes || []).slice().sort((a, b) => (a.label || "").localeCompare(b.label || ""));
    sel.innerHTML = `<option value="">${esc(t("ui.selectDeviceOpt", "Select device…"))}</option>` + nodes.map(n =>
      `<option value="${esc(n.id)}">${esc(n.label)}${n.ips?.[0] ? ` (${esc(n.ips[0])})` : ""}</option>`
    ).join("");
    if (curVal) sel.value = curVal;
  };
  const renderSnmpQueriesList = () => {
    populateSnmpNodeSelect();
    const box = byId("set-snmp-queries-list");
    if (!box) return;
    if (!snmpQueriesState.length) {
      box.innerHTML = `<div class="hint">${esc(t("ui.noSnmpQueries", "No custom SNMP queries configured yet. Add one above (e.g., MikroTik CPU temp or switch OID)."))}</div>`;
      return;
    }
    const nodesById = new Map((window.LanMapApp?.getData?.()?.nodes || []).map(n => [n.id, n]));
    box.innerHTML = snmpQueriesState.map((q, idx) => {
      const nd = nodesById.get(q.nodeId);
      const hostLbl = q.host || nd?.ips?.[0] || "—";
      return `<div class="backup-row">
        <div style="min-width:0;flex:1">
          <div style="font-size:12.5px;font-weight:600">${esc(q.label || q.oid)}${q.unit ? ` <span class="badge">${esc(q.unit)}</span>` : ""}</div>
          <div class="hint" style="font-size:11px">${esc(nd?.label || q.nodeId || t("ui.unboundWord", "Unbound"))} (${esc(hostLbl)}) · <code>${esc(q.oid)}</code></div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0">
          <button type="button" class="btn xs btn-snmp-q-test" data-idx="${idx}">${esc(serverText("rowSnmpTestBtn", "▶ Test"))}</button>
          <button type="button" class="btn xs danger btn-snmp-q-del" data-idx="${idx}">🗑</button>
        </div>
      </div>`;
    }).join("");
  };
  const snmpListChanged = () => { snmpQueriesChanged = true; renderSnmpQueriesList(); };
  const readSnmpPayload = () => ({
    enabled: Boolean(byId("set-snmp-enabled")?.checked),
    community: (byId("set-snmp-community")?.value || "").trim(),
    version: byId("set-snmp-version")?.value || "v2c",
    port: Number(byId("set-snmp-port")?.value || 161) || 161,
    timeoutSec: Number(byId("set-snmp-timeout")?.value || 2.5) || 2.5,
    autoSyncOnScan: Boolean(byId("set-snmp-autoscan")?.checked),
    queries: snmpQueriesState,
  });
  byId("btn-snmp-q-add")?.addEventListener("click", () => {
    const nodeId = byId("set-snmp-q-node")?.value || "";
    const oid = (byId("set-snmp-q-oid")?.value || "").trim();
    const label = (byId("set-snmp-q-label")?.value || "").trim() || oid;
    const host = (byId("set-snmp-q-host")?.value || "").trim();
    const community = (byId("set-snmp-q-comm")?.value || "").trim();
    const unit = (byId("set-snmp-q-unit")?.value || "").trim();
    if (!nodeId && !host) { showSnmpMsg("err", t("ui.snmpSelectOrHost", "Select a device or enter a host/IP.")); return; }
    if (!oid) { showSnmpMsg("err", t("ui.snmpOidRequired", "OID is required.")); return; }
    snmpQueriesState.push({ id: `q-${Date.now()}`, nodeId, host, label, oid, community, unit });
    if (byId("set-snmp-q-oid")) byId("set-snmp-q-oid").value = "";
    if (byId("set-snmp-q-label")) byId("set-snmp-q-label").value = "";
    if (byId("set-snmp-q-comm")) byId("set-snmp-q-comm").value = "";
    snmpListChanged();
    showSnmpMsg("info", serverText("snmpQueryAdded", "Added {name}. Press Save to keep it.", { name: label }));
  });
  byId("set-snmp-queries-list")?.addEventListener("click", async (e) => {
    const del = e.target.closest(".btn-snmp-q-del");
    if (del) {
      const [gone] = snmpQueriesState.splice(Number(del.dataset.idx), 1);
      snmpListChanged();
      showSnmpMsg("info", serverText("snmpQueryRemoved", "Removed {name}. Press Save to make it final.", { name: gone?.label || "" }));
      return;
    }
    const tst = e.target.closest(".btn-snmp-q-test");
    if (tst) {
      const q = snmpQueriesState[Number(tst.dataset.idx)];
      if (!q) return;
      const nd = (window.LanMapApp?.getData?.()?.nodes || []).find(n => n.id === q.nodeId);
      const host = q.host || nd?.ips?.[0] || "";
      showSnmpMsg("info", serverText("testingBtn", "⏳ Testing…"));
      tst.disabled = true;
      try {
        const res = await askServer("/api/snmp/test", {
          host,
          queryId: q.id,
          community: q.community || (byId("set-snmp-community")?.value || "").trim(),
          version: byId("set-snmp-version")?.value || "v2c",
          port: Number(byId("set-snmp-port")?.value || 161) || 161,
          oid: q.oid,
          label: q.label,
          unit: q.unit,
        });
        const c = (res.custom || [])[0] || {};
        const value = c.error ? serverText(c.error_key, c.error, c.error_params) : `${esc(c.value ?? "—")}${q.unit ? ` ${q.unit}` : ""}`;
        showSnmpMsg(c.error ? "err" : "ok", `${res.sysName || host} · ${q.label}: ${value} · ${serverText("interfacesLabel", "Interfaces")} ${res.ifUp}/${res.ifTotal} ${serverText("upLower", "up")}`);
      } catch (err) {
        showSnmpMsg("err", err.message || String(err));
      }
      tst.disabled = false;
    }
  });
  cardButton("btn-snmp-save", "set-snmp-msg", async () => {
    const body = { snmp: readSnmpPayload() };
    snmpQueriesChanged = false;
    try { await saveSettings("settings-snmp-card", body); } catch (err) { snmpQueriesChanged = true; throw err; }
    showSnmpMsg("ok", serverText("snmpSaved", "SNMP settings & custom queries saved."));
  });
  cardButton("btn-snmp-sync", "set-snmp-msg", async () => {
    const res = await askServer("/api/snmp/sync", {}).finally(() => refreshSettings().catch(() => {}));
    window.LanMapIntegrationCard.showOnMap(res);
    showSnmpMsg("ok", `${serverText("snmpPolled", "Polled {n} device(s) in {ms}ms", { n: res.polled || 0, ms: res.durationMs || 0 })}${window.LanMapIntegrationCard.errorsText(res)}`);
  }, ["snmpPolling", "Polling SNMP devices…"]);

  onSettings((res) => {
    const sn = res?.snmp;
    if (sn) {
      fillFields({
        "set-snmp-enabled": sn.enabled, "set-snmp-version": sn.version || "v2c", "set-snmp-port": sn.port || 161,
        "set-snmp-timeout": sn.timeoutSec || 2.5, "set-snmp-autoscan": sn.autoSyncOnScan,
      });
      if (Array.isArray(sn.queries) && !snmpQueriesChanged) {
        snmpQueriesState = sn.queries.map(q => ({ ...q }));
        renderSnmpQueriesList();
      }
    }
    window.LanMapIntegrationCard.badge("set-snmp-badge", sn, "", `${(sn?.queries || []).length} ${t("snmpQueriesWord", "queries")} · ${sn?.polledDevices || 0} ${t("snmpPolledWord", "polled")}`);
  });
})();
