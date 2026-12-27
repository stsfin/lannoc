/* Z9 Control Center — Plugins: the settings card, their cards on Stats, and the guide for writing one. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, loadOrSay, say, onClick, copyText, saveFile } = window.LanMapCore;

  async function mountPluginSdkCard() {
    const view = document.getElementById("settings-view");
    if (!view) return;
    let card = document.getElementById("v53-plugins-card");
    if (!card) {
      const anchor = view.querySelector(".settings-grid") || view;
      card = document.createElement("div");
      card.id = "v53-plugins-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "automation";
      card.dataset.settingsCat = "automation";
      anchor.appendChild(card);
    }
    await refreshPluginSdkCard(card);
    window._refreshSettingsHub?.();
  }

  function trCap(c) {
    if (c === "poller") return t("v53CapPoller", "Poller");
    if (c === "stats_card") return t("v53CapStatsCard", "Stats Card");
    if (c === "flow_block") return t("v53CapFlowBlock", "Flow Block");
    return c;
  }

  function trPlugName(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugName", p.name) : (p?.name || "");
  }

  function trPlugDesc(p) {
    return p && p.id === "sample_ping_health" ? t("v53SamplePlugDesc", p.description) : (p?.description || "");
  }

  const HIDE_SAMPLE_STATS_KEY = "lanmap_hide_sample_sdk_stats_v1";
  function isHideSampleStats() {
    try { return localStorage.getItem(HIDE_SAMPLE_STATS_KEY) === "1"; } catch (_) { return false; }
  }
  function setHideSampleStats(v) {
    try { localStorage.setItem(HIDE_SAMPLE_STATS_KEY, v ? "1" : "0"); } catch (_) {}
  }

  function pluginRow(p) {
    const caps = (p.capabilities || []).map((c) => `<span class="badge" style="font-size:10px">${esc(trCap(c))}</span>`).join(" ");
    const desc = trPlugDesc(p);
    return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;flex-wrap:wrap">
      <div>
        <b>${esc(trPlugName(p))}</b> <small class="hint">v${esc(p.version)} · ${esc(p.file)}</small> ${caps}
        ${desc ? `<div class="hint" style="font-size:11px">${esc(desc)}</div>` : ""}
        ${p.error ? `<div style="color:var(--red);font-size:11px">⚠ ${esc(p.error)}</div>` : ""}
      </div>
      <div style="display:flex;gap:5px;align-items:center">
        ${p.loaded && (p.capabilities || []).includes("poller") ? `<button type="button" class="btn xs" data-plug-run="${esc(p.id)}">▶ ${esc(t("v53PlugRunBtn", "Run"))}</button>` : ""}
        <button type="button" class="btn xs ${p.enabled ? "" : "primary"}" data-plug-tog="${esc(p.id)}" data-plug-en="${p.enabled ? "0" : "1"}">${p.enabled ? esc(t("v53PlugDisable", "Disable")) : esc(t("v53PlugEnable", "Enable"))}</button>
      </div>
    </div>`;
  }

  // The buttons that the settings card and the guide window both have. again: draws the place anew.
  function pluginButtons(box, msgId, again) {
    const MSG = `#${msgId}`;
    onClick(box, "[data-plug-reload]", MSG, async () => { await postJson("/api/v53/plugins/reload", {}, authHeaders()); await again(); });
    onClick(box, "[data-plug-scaffold]", MSG, async () => {
      const r = await postJson("/api/v53/plugins/scaffold", {}, authHeaders());
      await again();
      say(msgId, `✅ ${r.kept ? t("plKept", "{file} is already there and was not changed.", { file: r.created }) : t("plCreated", "{file} was created and loaded.", { file: r.created })}`);
    });
    box.querySelectorAll("[data-plug-tog]").forEach((b) => onClick(box, b, MSG, async () => {
      await postJson("/api/v53/plugins/toggle", { id: b.dataset.plugTog, enabled: b.dataset.plugEn === "1" }, authHeaders());
      await again();
    }));
    box.querySelectorAll("[data-plug-run]").forEach((b) => onClick(box, b, MSG, async () => {
      const r = await postJson("/api/v53/plugins/run", { id: b.dataset.plugRun, action: "poll" }, authHeaders());
      say(msgId, `✅ ${b.dataset.plugRun}: ${JSON.stringify(r.result)}`);
    }));
  }

  async function refreshPluginSdkCard(card) {
    if (!card) return;
    const title = `🧩 ${esc(t("v53PlugTitle", "Z9 Control Center Plugin SDK (/data/plugins/)"))}`;
    const d = await loadOrSay(card, title, "/api/v53/plugins", () => refreshPluginSdkCard(card));
    if (!d) return;
    const rows = (d.plugins || []).map(pluginRow).join("");
    const fbTxt = (d.flowBlocks || []).map((b) => `<code>${esc(b.pluginId)}:${esc(b.id)}</code>`).join(", ");
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${title} <span class="badge">${(d.plugins || []).length}</span></h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs" id="v53-plug-guide">📖 ${esc(t("v53PlugGuideBtn", "SDK Guide & Example"))}</button>
          <button type="button" class="btn xs primary" data-plug-scaffold>✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
          <button type="button" class="btn xs" data-plug-reload>🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
        </div>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v53PlugHint", "Drop Python plugins into /data/plugins/*.py to add custom vendor pollers, Stats cards, and Visual Flow Builder blocks (use the 🧩 Plugin SDK Block node in Flows) without modifying core files."))}</p>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px">
        <div class="hint" style="font-size:11px;display:inline-flex;align-items:center;gap:5px;flex-wrap:wrap"><span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 13, true) : ""}</span><code>${esc(d.pluginsDir || "plugins/")}</code>${fbTxt ? ` · <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("zap", 13, true) : ""}</span>${esc(t("v53CapFlowBlock", "Flow Block"))}: ${fbTxt}` : ""}</div>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v53-hide-sample-stats" ${isHideSampleStats() ? "checked" : ""}/> ${esc(t("v53HideSampleStats", "Hide sample SDK card from Stats"))}</label>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
      <div id="v53-plug-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
    `;
    card.querySelector("#v53-hide-sample-stats")?.addEventListener("change", (ev) => {
      setHideSampleStats(Boolean(ev.target.checked));
      mountPluginStatsCards();
    });
    card.querySelector("#v53-plug-guide")?.addEventListener("click", () => openPluginSdkModal());
    pluginButtons(card, "v53-plug-msg", async () => { await refreshPluginSdkCard(card); mountPluginStatsCards(); });
  }

  async function mountPluginStatsCards() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let d = { statsCards: [] };
    try { d = await fetchJson("/api/v53/plugins"); } catch (_) { return; }
    let host = document.getElementById("v53-plugin-stats-card");
    const cards = (d.statsCards || []).filter((c) => !(isHideSampleStats() && c.pluginId === "sample_ping_health"));
    if (!cards.length) {
      if (host) host.remove();
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-plugin-stats-card";
      host.className = "stats-chart-card full-span";
      grid.appendChild(host);
    }
    host.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px"><h3>🧩 ${esc(t("v53PlugStatsTitle", "Plugin SDK Telemetry Cards"))}</h3></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px">
        ${cards.map((c) => `
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface,rgba(15,23,42,.55))">
            <div style="font-size:12px;font-weight:700;color:var(--accent)">${esc(c.pluginId === "sample_ping_health" ? t("v53SamplePlugCardTitle", c.title) : c.title)}</div>
            <div style="font-size:20px;font-weight:800;margin:4px 0">${esc(c.value)}</div>
            <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(c.subtitle)}</div>
            ${(c.rows || []).map((r) => `<div style="display:flex;justify-content:space-between;font-size:11px;border-top:1px solid rgba(148,163,184,.14);padding-top:3px"><span>${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join("")}
          </div>`).join("")}
      </div>
    `;
  }

  const SAMPLE_SDK_CODE = `"""Custom Z9 Control Center Drop-In Plugin — Save to /data/plugins/my_plugin.py"""

PLUGIN_META = {
    "id": "my_custom_plugin",
    "name": "My Custom Poller & Flow Block",
    "version": "1.0.0",
    "author": "Your Name",
    "description": "Adds a custom poller, Stats telemetry card, and Flow Builder action block.",
}

def poll(ctx):
    """Called via API or Flow poller. ctx = {'data_dir', 'topology', 'ts'}."""
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {"online": online, "total": len(nodes), "ts": ctx.get("ts")}

def get_stats_card(ctx):
    """Optional: renders a live card inside the Stats tab."""
    res = poll(ctx)
    return {
        "title": "My Custom Plugin",
        "value": f"{res['online']}/{res['total']} Online",
        "subtitle": "Live from /data/plugins/my_custom_plugin.py",
        "status": "ok" if res["online"] == res["total"] else "warn",
        "rows": [{"label": "Total Devices", "value": str(res["total"])}],
    }

def get_flow_blocks():
    """Optional: registers callable blocks for the Visual Flow Builder (act_plugin_block)."""
    return [{"id": "check_health", "label": "Check Custom Health", "category": "action"}]

def run_flow_block(block_id, params, ctx):
    """Executed when a Flow reaches a Plugin SDK Block. Return value becomes {{prev.output}}."""
    return {"block": block_id, "input": params.get("input", ""), **poll(ctx)}
`;

  async function openPluginSdkModal() {
    let modal = document.getElementById("v53-sdk-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v53-sdk-modal";
      modal.className = "modal-backdrop";
      modal.style.cssText = "position:fixed;inset:0;z-index:9990;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.style.display = "none"; });
      document.body.appendChild(modal);
    }
    let d = {}, problem = "";
    try { d = await fetchJson("/api/v53/plugins"); } catch (e) { problem = e.message; }  // the guide itself can still be read
    const plugRows = problem ? `<div class="hint" style="font-size:12px">✕ ${esc(problem)}</div>` : (d.plugins || []).map(pluginRow).join("");

    modal.style.display = "flex";
    modal.innerHTML = `
      <div style="background:var(--panel,#0f172a);border:1px solid var(--border,#334155);border-radius:14px;max-width:860px;width:100%;max-height:88vh;overflow:auto;padding:18px 20px;box-shadow:0 24px 60px rgba(0,0,0,.55)">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid var(--border);padding-bottom:10px;margin-bottom:12px;flex-wrap:wrap">
          <h3 style="margin:0;font-size:16px">🧩 ${esc(t("v53SdkModalTitle", "Z9 Control Center Plugin SDK — Guide, Examples & Live Manager"))}</h3>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" data-plug-scaffold>✨ ${esc(t("v53PlugScaffoldBtn", "Create Sample Plugin"))}</button>
            <button type="button" class="btn xs" data-plug-reload>🔄 ${esc(t("v53PlugReloadBtn", "Hot-Reload"))}</button>
            <button type="button" class="btn xs" id="v53-msdk-close">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-bottom:12px;font-size:12px">
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>1. ${esc(t("v53SdkStep1Title", "Drop Plugin File"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep1Desc", "Save any .py file into your plugins directory and click Hot-Reload — zero restart needed:"))}</div>
            <code style="display:block;margin-top:5px;font-size:11px;word-break:break-all">${esc(d.pluginsDir || "plugins/")}</code>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>2. ${esc(t("v53SdkStep2Title", "Export SDK Hooks"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep2Desc", "Define PLUGIN_META plus any optional hook: poll(ctx), get_stats_card(ctx), or get_flow_blocks() + run_flow_block()."))}</div>
          </div>
          <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2)">
            <b>3. ${esc(t("v53SdkStep3Title", "Connect to Visual Flows"))}</b>
            <div class="hint" style="margin-top:4px">${esc(t("v53SdkStep3Desc", "In ⚡ Flows, drag the 🧩 Plugin SDK Block node onto the canvas, set pluginId & blockId, and pass output to downstream nodes via {{prev.output}}."))}</div>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">🪝 ${esc(t("v53SdkHooksTitle", "Available Plugin SDK Hooks"))}</div>
          <div style="overflow-x:auto">
            <table class="v24-table" style="font-size:11.5px;width:100%">
              <thead><tr><th>${esc(t("v53SdkColHook", "Hook / Export"))}</th><th>${esc(t("v53SdkColWhen", "When Called"))}</th><th>${esc(t("v53SdkColRet", "Returns / Effect"))}</th></tr></thead>
              <tbody>
                <tr><td><code>PLUGIN_META</code></td><td>${esc(t("v53SdkHookMetaWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookMetaRet", "Dict: id, name, version, author, description"))}</td></tr>
                <tr><td><code>poll(ctx)</code></td><td>${esc(t("v53SdkHookPollWhen", "Manual Run, API, or Flow poller"))}</td><td>${esc(t("v53SdkHookPollRet", "JSON dict of custom vendor/device telemetry (ctx: data_dir, topology, ts)"))}</td></tr>
                <tr><td><code>get_stats_card(ctx)</code></td><td>${esc(t("v53SdkHookStatsWhen", "When Stats tab loads"))}</td><td>${esc(t("v53SdkHookStatsRet", "Dict {title, value, subtitle, status, rows[]} rendered in Stats"))}</td></tr>
                <tr><td><code>get_flow_blocks()</code></td><td>${esc(t("v53SdkHookFbWhen", "On plugin load / Hot-Reload"))}</td><td>${esc(t("v53SdkHookFbRet", "List of [{id, label, category, description}] for Visual Flows"))}</td></tr>
                <tr><td><code>run_flow_block(block_id, params, ctx)</code></td><td>${esc(t("v53SdkHookRunFbWhen", "When a Flow runs a Plugin SDK Block"))}</td><td>${esc(t("v53SdkHookRunFbRet", "JSON output passed to downstream nodes via {{prev.output}} & {{plugin.output}}"))}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:12px;font-weight:700;margin-bottom:6px">📦 ${esc(t("v53SdkInstalledLbl", "Installed Plugins"))} (${(d.plugins || []).length})</div>
          <div style="display:flex;flex-direction:column;gap:5px">${plugRows || `<div class="hint" style="font-size:12px">${esc(t("v53PlugEmpty", "No drop-in plugins found yet. Click Create Sample Plugin to scaffold a working starter plugin."))}</div>`}</div>
          <div id="v53-msdk-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
        </div>

        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap">
            <span style="font-size:12px;font-weight:700">📄 ${esc(t("v53SdkExampleLbl", "Example Starter Plugin (my_plugin.py)"))}</span>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs" id="v53-msdk-copy">📋 ${esc(t("v53SdkCopyBtn", "Copy Code"))}</button>
              <button type="button" class="btn xs" id="v53-msdk-dl">⬇ ${esc(t("v53SdkDlBtn", "Download .py"))}</button>
            </div>
          </div>
          <pre style="margin:0;padding:12px;border-radius:10px;background:#020617;border:1px solid var(--border);font-size:11.5px;line-height:1.45;overflow-x:auto;color:#e2e8f0"><code>${esc(SAMPLE_SDK_CODE)}</code></pre>
        </div>
      </div>
    `;

    modal.querySelector("#v53-msdk-close")?.addEventListener("click", () => { modal.style.display = "none"; });
    modal.querySelector("#v53-msdk-copy")?.addEventListener("click", () => copyText(SAMPLE_SDK_CODE, t("v53SdkCopied", "Copied example plugin code to clipboard.")));
    modal.querySelector("#v53-msdk-dl")?.addEventListener("click", () => saveFile("my_custom_plugin.py", new Blob([SAMPLE_SDK_CODE], { type: "text/x-python" })));
    pluginButtons(modal, "v53-msdk-msg", async () => { mountPluginSdkCard(); mountPluginStatsCards(); await openPluginSdkModal(); });
  }

  window.LanMapPlugins = { openGuide: openPluginSdkModal };

  function boot() {
    const again = () => { mountPluginSdkCard(); mountPluginStatsCards(); };
    again();
    document.getElementById("tab-settings")?.addEventListener("click", mountPluginSdkCard);
    document.getElementById("tab-stats")?.addEventListener("click", mountPluginStatsCards);
    window.addEventListener("lanmap:signed-in", again);
    window.addEventListener("lanmap:langchange", again);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 900));
  else setTimeout(boot, 900);
})();
