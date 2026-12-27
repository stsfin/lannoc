/* Z9 Control Center — Who made a device, by its MAC address: the box in the side panel and the settings card. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom, serverText, showBoxMsg, cardButton, fillFields, onSettings, postSettings, saveSettings, settings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function isRandomizedMac(mac) {
    const clean = String(mac || "").replace(/[^0-9a-f]/gi, "").toUpperCase();
    return clean.length >= 2 && "26AE".includes(clean[1]);
  }

  function pickLookupMac(node) {
    const candidates = [];
    if (node?.mac) candidates.push(String(node.mac).trim());
    if (Array.isArray(node?.macs)) {
      for (const m of node.macs) {
        const s = String(m || "").trim();
        if (s && !candidates.includes(s)) candidates.push(s);
      }
    }
    if (!candidates.length) return "";
    return candidates.find(m => !isRandomizedMac(m)) || candidates[0];
  }

  function renderMacMetaHtml(info, opts = {}) {
    if (!info || typeof info !== "object") return "";
    const pills = [];
    if (info.country) pills.push(`<span class="mac-pill">${esc(info.country)}</span>`);
    if (info.isRand) pills.push(`<span class="mac-pill warn">${esc(t("ui.randomizedWord", "Randomized"))}</span>`);
    if (info.isPrivate) pills.push(`<span class="mac-pill warn">${esc(t("ui.privateWord", "Private"))}</span>`);
    if (info.source) {
      pills.push(`<span class="mac-pill ${info.source === "maclookup.app" ? "ok" : ""}">${esc(info.source)}</span>`);
    }
    if (opts.showCached) {
      pills.push(`<span class="mac-pill ${opts.cached ? "" : "ok"}">${esc(opts.cached ? t("ui.cachedWord", "Cached") : t("ui.freshWord", "Fresh"))}</span>`);
    }

    const titleText = info.company
      ? info.company
      : (info.isRand ? t("ui.randomizedMacDesc", "Randomized / Locally Administered MAC") : t("ui.noOuiVendor", "No OUI vendor found"));
    const rows = [];
    if (opts.showMac && (info.mac || opts.mac)) {
      rows.push(`<span>MAC</span><span>${esc(info.mac || opts.mac)}</span>`);
    }
    const blockParts = [info.blockType, info.macPrefix].filter(Boolean);
    if (blockParts.length) {
      rows.push(`<span>${esc(t("textMap.Block / Prefix", "Block / Prefix"))}</span><span>${esc(blockParts.join(" · "))}</span>`);
    }
    if (info.blockStart || info.blockEnd) {
      const sizeStr = info.blockSize !== null && info.blockSize !== undefined && Number.isFinite(Number(info.blockSize))
        ? ` (${Number(info.blockSize).toLocaleString()})`
        : "";
      rows.push(`<span>${esc(t("textMap.Block Range", "Block Range"))}</span><span>${esc(`${info.blockStart || "?"}..${info.blockEnd || "?"}${sizeStr}`)}</span>`);
    }
    if (info.updated) {
      rows.push(`<span>${esc(t("textMap.Updated", "Updated"))}</span><span>${esc(window.LanMapI18n?.formatDate?.(info.updated) || info.updated)}</span>`);
    }
    if (info.address) {
      rows.push(`<span>${esc(t("textMap.Address", "Address"))}</span><span>${esc(info.address)}</span>`);
    }

    return `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
        <strong style="font-size:12px;color:var(--text);word-break:break-word">${esc(titleText)}</strong>
        <div style="display:flex;gap:4px;flex-wrap:wrap">${pills.join("")}</div>
      </div>
      ${rows.length ? `<div class="mac-meta-grid">${rows.join("")}</div>` : ""}
    `;
  }

  window.LanMapDevicePanel.add("top", 20, {
    html(node) {
      const hasMac = Boolean(node.mac || (Array.isArray(node.macs) && node.macs.length));
      const macInfo = node.macInfo && typeof node.macInfo === "object" ? node.macInfo : null;
      const infoCompany = macInfo?.company ? String(macInfo.company).trim() : "";
      const curVendor = node.vendor ? String(node.vendor).trim() : "";
      const canApplyVendor = Boolean(infoCompany && infoCompany !== curVendor);
      return hasMac ? `
        <div class="mac-info-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.macVendorLookupTitle", "MAC Vendor Lookup"))}</span>
            <div style="display:flex;gap:5px;flex-wrap:wrap">
              ${canApplyVendor ? `<button type="button" class="btn xs" id="btn-insp-apply-vendor" title="${esc(t("ui.setVendorTitle", "Set Vendor / Model to {c}").replace("{c}", infoCompany))}">${esc(t("ui.setVendorBtn", "↩ Set Vendor"))}</button>` : ""}
              <button type="button" class="btn xs" id="btn-insp-mac-lookup">${esc(t("ui.lookupMacBtn", "🔍 Lookup MAC"))}</button>
            </div>
          </div>
          ${macInfo ? renderMacMetaHtml(macInfo) : `<div class="hint" style="font-size:11px">${esc(t("ui.noMacLookupYet", "No MAC lookup data yet."))}</div>`}
        </div>
      ` : "";
    },
    bind(q, { id }) {
      const macLookupBtn = q("btn-insp-mac-lookup");
      if (macLookupBtn) {
        macLookupBtn.addEventListener("click", () => lookupNodeMac(window.LanMapApp.getNode(id), macLookupBtn));
      }
      const applyVendorBtn = q("btn-insp-apply-vendor");
      if (applyVendorBtn) {
        applyVendorBtn.addEventListener("click", () => {
          const node = window.LanMapApp.getNode(id);
          if (!node || window.LanMapApp.isReadOnly?.()) return;
          const company = node.macInfo?.company ? String(node.macInfo.company).trim() : "";
          if (!company) return;
          window.LanMapApp.pushUndoState?.(t("setVendorBtn", "↩ Set Vendor"));
          node.vendor = company;
          window.LanMapApp?.saveData?.();
          window.LanMapApp?.render?.();
          window.LanMapApp?.renderInspector?.();
          window.LanMapApp?.flashBanner?.((t("ui.setVendorBanner", '↩ Set vendor for "{name}" to {company}')).replace("{name}", node.label).replace("{company}", company), 4000);
        });
      }
    },
  });

  async function lookupNodeMac(node, btn) {
    if (!node) return;
    const primaryMac = pickLookupMac(node);
    if (!primaryMac) {
      window.LanMapApp?.flashBanner?.(t("ui.noMacToLookup", "⚠ Device has no MAC address to look up."), 4000);
      return;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.lookingUpBtn", "⏳ Looking up…");
    }
    let reRendered = false;
    try {
      const resp = await fetch("/api/mac-enrich", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nodeId: node.id, force: true })
      });
      if (resp.status === 404) {
        const lkResp = await fetch(`/api/mac-lookup?mac=${encodeURIComponent(primaryMac)}&refresh=true`);
        const lkRes = await lkResp.json().catch(() => ({}));
        if (!lkResp.ok || !lkRes.ok || !lkRes.info) {
          throw errorFrom(lkRes, lkResp.status);
        }
        node.macInfo = lkRes.info;
        if (lkRes.cacheCount !== undefined) updateMacCacheBadge(lkRes.cacheCount);
        window.LanMapApp?.saveData?.(true);
        reRendered = true;
        window.LanMapApp?.render?.();
        window.LanMapApp?.renderInspector?.();
        const summary = lkRes.info.company
          ? `${lkRes.info.company}${lkRes.info.country ? " [" + lkRes.info.country + "]" : ""}`
          : (lkRes.info.isRand ? t("ui.randomizedMacWord", "Randomized MAC") : lkRes.info.source || t("ui.checkedWord", "Checked"));
        window.LanMapApp?.flashBanner?.(t("ui.macLookupSaveBanner", "🏷 MAC lookup ({name}): {sum} — click 💾 Save * to persist").replace("{name}", node.label).replace("{sum}", summary), 5000);
        return;
      }
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) {
        throw errorFrom(res, resp.status);
      }
      if (res.topology) {
        window.LanMapApp?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
        const fresh = (res.topology.nodes || []).find(n => n.id === node.id);
        if (fresh?.macInfo) node.macInfo = fresh.macInfo;
      }
      if (res.cacheCount !== undefined) updateMacCacheBadge(res.cacheCount);
      window.LanMapApp?.saveData?.(false);
      reRendered = true;
      window.LanMapApp?.render?.();
      window.LanMapApp?.renderInspector?.();
      const info = node.macInfo || {};
      const summary = info.company
        ? `${info.company}${info.country ? " [" + info.country + "]" : ""}`
        : (info.isRand ? t("ui.randomizedMacWord", "Randomized MAC") : info.source || t("ui.updatedWord", "Updated"));
      window.LanMapApp?.flashBanner?.(t("ui.macEnrichedBanner", "🏷 MAC enriched ({name}): {sum}").replace("{name}", node.label).replace("{sum}", summary), 5000);
    } catch (err) {
      const trErr = trMsg(err.message);
      window.LanMapApp?.flashBanner?.(`${t("ui.macLookupFailed", "⚠ MAC lookup failed:")} ${trErr}`, 5500);
    } finally {
      if (btn && !reRendered && btn.isConnected) {
        btn.disabled = false;
        btn.textContent = t("ui.lookupMacBtn", "🔍 Lookup MAC");
      }
    }
  }

  function updateMacCacheBadge(count) {
    const n = Math.max(0, Number(count) || 0);
    const known = settings();
    if (known) known.maclookup = { ...known.maclookup, cacheCount: n };
    const badge = byId("mac-cache-badge");
    if (badge) badge.textContent = `${n} ${t("ui.cachedWord", "cached")}`;
  }

  function applyMacLookupSettingsUi(res) {
    const macCfg = res?.maclookup || {};
    const keyEl = byId("set-mac-apikey");
    const keyHintEl = byId("set-mac-apikey-hint");
    const clearKeyBtn = byId("btn-clear-mac-key");
    fillFields({
      "set-mac-enabled": macCfg.enabled ?? true,
      "set-mac-auto": macCfg.autoEnrich ?? true,
      "set-mac-ttl": macCfg.cacheTtlDays ?? 30,
      "set-mac-apikey": "",
    });

    const hasKey = Boolean(macCfg.hasApiKey);
    if (keyEl) {
      const ph = hasKey
        ? t("ui.macKeySavedPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.macKeyOptPh", "Optional — free v2 works without key");
      keyEl.placeholder = ph;
      keyEl.dataset.i18nPhOrig = hasKey ? "•••••••• (saved — leave blank to keep)" : "Optional — free v2 works without key";
    }
    if (keyHintEl) {
      keyHintEl.textContent = hasKey
        ? t("ui.macKeySavedHint", "API key saved on server (leave blank to keep existing key, or enter a new one to replace it).")
        : t("ui.macKeyNoneHint", "No API key saved (using keyless maclookup.app v2).");
    }
    if (clearKeyBtn) clearKeyBtn.disabled = !hasKey;
    updateMacCacheBadge(macCfg.cacheCount ?? 0);
  }

  async function saveMacSettings() {
    const cacheTtlDays = Number(byId("set-mac-ttl")?.value || 30);
    if (!Number.isInteger(cacheTtlDays) || cacheTtlDays < 1 || cacheTtlDays > 365) {
      throw new Error(serverText("macTtlRange", "The cache time must be a whole number between 1 and 365 days."));
    }
    const apiKey = (byId("set-mac-apikey")?.value || "").trim();
    await saveSettings("settings-maclookup-card", {
      maclookup: {
        enabled: Boolean(byId("set-mac-enabled")?.checked),
        autoEnrich: Boolean(byId("set-mac-auto")?.checked),
        cacheTtlDays,
        ...(apiKey ? { apiKey } : {})
      }
    });
    showBoxMsg("set-mac-msg", "ok", serverText("macSaved", "✓ MAC Lookup settings saved."));
  }

  async function clearMacApiKey() {
    const ask = serverText("confirmClearMacKey", "Clear saved MACLookup.app API key from server settings?");
    if (!(await window.LanMapUI.confirm(ask, { danger: true }))) return;
    showBoxMsg("set-mac-msg", "", "");
    try {
      await postSettings({ maclookup: { clearApiKey: true } });
      showBoxMsg("set-mac-msg", "ok", `✓ ${serverText("macKeyCleared", "The saved MACLookup.app API key was removed.")}`);
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `⚠ ${err.message}`);
    }
  }

  async function enrichAllMacs() {
    showBoxMsg("set-mac-msg", "info", t("ui.macEnrichingMsg", "Enriching all devices with MAC addresses…"));
    const btn = byId("btn-mac-enrich-all");
    const prevText = btn ? btn.textContent : "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.enrichingBtn", "⏳ Enriching…");
    }
    try {
      const resp = await fetch("/api/mac-enrich", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.topology) {
        throw errorFrom(res, resp.status);
      }
      window.LanMapApp?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
      window.LanMapApp?.saveData?.(false);
      window.LanMapApp?.render?.();
      window.LanMapApp?.renderInspector?.();
      updateMacCacheBadge(res.cacheCount ?? 0);

      const enriched = Number(res.enriched) || 0;
      const fromCache = Number(res.fromCache) || 0;
      const apiCalls = Number(res.apiCalls) || 0;
      const errors = Number(res.errors) || 0;
      const totalNodes = Number(res.totalNodes) || 0;
      const summary = `${t("ui.macEnrichedSummary", "✓ Enriched")} ${enriched}/${totalNodes} ${t("ui.deviceWord", "device(s)")} (${serverText("macEnrichCounts", "{cache} from the cache, {api} asked online, {err} failed", { cache: fromCache, api: apiCalls, err: errors })})`;
      showBoxMsg("set-mac-msg", errors > 0 && enriched === 0 ? "err" : "ok", summary);
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `${t("ui.macLookupFailed", "⚠ MAC lookup failed:")} ${trMsg(err.message)}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText || t("ui.enrichAllBtn", "🔍 Enrich All Devices Now");
      }
    }
  }

  async function clearMacCache() {
    if (!(await window.LanMapUI.confirm(t("ui.confirmClearMacCache", "Clear cached MAC vendor lookups from mac-cache.json?"), { danger: true }))) return;
    showBoxMsg("set-mac-msg", "", "");
    const btn = byId("btn-mac-clear-cache");
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/mac-cache/clear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({})
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      updateMacCacheBadge(res.cacheCount ?? 0);
      showBoxMsg("set-mac-msg", "ok", `✓ ${serverText("macCacheCleared", "The cache of MAC lookups was cleared.")}`);
    } catch (err) {
      showBoxMsg("set-mac-msg", "err", `⚠ ${trMsg(err.message)}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function runMacLookupTest() {
    const inp = byId("mac-test-input");
    const resultEl = byId("mac-test-result");
    const mac = (inp?.value || "").trim();
    if (!mac) {
      if (resultEl) {
        resultEl.innerHTML = "";
        resultEl.classList.add("hidden");
      }
      showBoxMsg("set-mac-msg", "err", t("ui.macEnterPrompt", "Enter a MAC address or OUI prefix (e.g. 08:BF:B8:AA:BB:CC)."));
      inp?.focus();
      return;
    }
    showBoxMsg("set-mac-msg", "", "");
    const btn = byId("btn-mac-test");
    const prevText = btn ? btn.textContent : "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = t("ui.lookingUpBtn", "⏳ Looking up…");
    }
    try {
      const resp = await fetch(`/api/mac-lookup?mac=${encodeURIComponent(mac)}`);
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok || !res.info) {
        throw errorFrom(res, resp.status);
      }
      if (res.cacheCount !== undefined) updateMacCacheBadge(res.cacheCount);
      if (resultEl) {
        resultEl.innerHTML = renderMacMetaHtml(res.info, {
          showMac: true,
          mac: res.mac || mac,
          showCached: true,
          cached: Boolean(res.cached)
        });
        resultEl.classList.remove("hidden");
      }
    } catch (err) {
      if (resultEl) {
        resultEl.innerHTML = "";
        resultEl.classList.add("hidden");
      }
      showBoxMsg("set-mac-msg", "err", `${t("ui.macLookupFailed", "⚠ MAC lookup failed:")} ${trMsg(err.message)}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText || t("ui.lookupTestBtn", "🔎 Lookup Test");
      }
    }
  }

  onSettings(applyMacLookupSettingsUi);
  cardButton("btn-save-mac", "set-mac-msg", saveMacSettings);
  byId("btn-clear-mac-key")?.addEventListener("click", clearMacApiKey);

  byId("btn-mac-enrich-all")?.addEventListener("click", enrichAllMacs);

  byId("btn-mac-clear-cache")?.addEventListener("click", clearMacCache);

  byId("btn-mac-test")?.addEventListener("click", runMacLookupTest);

  const testMacInp = byId("mac-test-input");
  if (testMacInp) {
    testMacInp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runMacLookupTest();
      }
    });
  }
})();
