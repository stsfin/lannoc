/* Z9 Control Center — The settings card for the comparison with NetBox or Snipe-IT. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, redrawCard, setPlaceholder, stepUpHeaders } = window.LanMapCore;

  let fillCmdb = () => {};

  function mountCmdbCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v49-cmdb-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v49-cmdb-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "rmm";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🗄️ ${esc(t("v49CmdbTitle", "NetBox / Snipe-IT comparison"))}</h3>
        <button type="button" class="btn xs" id="v49-cm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v49CmdbDesc", "Shows which devices on the map are missing from NetBox or Snipe-IT, and the other way round. Devices are matched by name, address or serial number. Nothing is changed in either place."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>CMDB</span>
          <select id="v49-cm-prov"><option value="netbox">NetBox</option><option value="snipeit">Snipe-IT</option></select>
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkUrl", "Base URL"))}</span>
          <input id="v49-cm-url" type="text" placeholder="https://netbox.local" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("v48TkToken", "API Token"))}</span>
          <input id="v49-cm-tok" type="password" placeholder="••••••••" />
        </label>
        <label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
          <span>${esc(t("siteLabel", "Site"))} (slug)</span>
          <input id="v49-cm-site" type="text" placeholder="default" />
        </label>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v49-cm-en" /> ${esc(t("v48Enabled", "Enabled"))}</label>
      </div>
      <div id="v49-cm-catmap-wrap" style="margin-bottom:8px;display:none;border:1px solid var(--border);border-radius:8px;padding:8px">
        <div style="font-size:11.5px;font-weight:600;margin-bottom:6px">${esc(t("cmdbCatMapTitle", "Device type mapping by category"))}</div>
        <div id="v49-cm-catmap-rows" style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto"></div>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v49-cm-save" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v49-cm-load-opts">${esc(t("cmdbCatMapBtn", "Load Types"))}</button>
        <button type="button" class="btn xs" id="v49-cm-sync">🔄 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
        <button type="button" class="btn xs" id="v49-cm-push-open">${esc(t("cmdbSendDevsBtn", "Send Devices…"))}</button>
        <span class="hint" id="v49-cm-status" style="font-size:11px"></span>
      </div>
      <div class="hint" id="v49-cm-result" style="font-size:11.5px;margin-top:6px;max-height:240px;overflow:auto"></div>
    `;
    grid.appendChild(card);

    let _catMappings = {};
    let _cmdbOpts = null;
    let _catLoaded = false;
    const _renderCatMap = () => {
      const wrap = card.querySelector("#v49-cm-catmap-wrap");
      const rows = card.querySelector("#v49-cm-catmap-rows");
      if (!_cmdbOpts || !wrap || !rows) return;
      wrap.style.display = "block";
      const isNb = _cmdbOpts.provider === "netbox";
      const listA = isNb ? (_cmdbOpts.device_types || []) : (_cmdbOpts.models || []);
      const listB = isNb ? (_cmdbOpts.roles || []) : (_cmdbOpts.statuses || []);
      const keyA = isNb ? "device_type" : "model_id";
      const keyB = isNb ? "role" : "status_id";
      const defOpt = `<option value="">${esc(t("cmdbCatMapDefault", "Default"))}</option>`;
      const mapCats = Array.from(new Set([...(window.LanMapApp?.getData?.()?.nodes || []).map((n) => n.category || "unknown"), ...Object.keys(_catMappings)]));
      rows.innerHTML = mapCats.map((cat) => {
        const cur = _catMappings[cat] || {};
        const optsA = defOpt + listA.map((x) => `<option value="${esc(x.id)}"${String(cur[keyA] || "") === String(x.id) ? " selected" : ""}>${esc(x.name)}</option>`).join("");
        const optsB = defOpt + listB.map((x) => `<option value="${esc(x.id)}"${String(cur[keyB] || "") === String(x.id) ? " selected" : ""}>${esc(x.name)}</option>`).join("");
        return `<div style="display:grid;grid-template-columns:minmax(95px,auto) 1fr 1fr;gap:6px;align-items:center;font-size:11px">
          <span style="font-weight:600">${esc(window.LanMapApp?.categoryLabel?.(cat) || cat)}</span>
          <select class="v49-cm-map-a" data-cat="${esc(cat)}">${optsA}</select>
          <select class="v49-cm-map-b" data-cat="${esc(cat)}">${optsB}</select>
        </div>`;
      }).join("");
    };
    const _collectCatMap = () => {
      if (!_cmdbOpts) return _catMappings;
      const isNb = _cmdbOpts.provider === "netbox";
      const keyA = isNb ? "device_type" : "model_id";
      const keyB = isNb ? "role" : "status_id";
      const out = {};
      card.querySelectorAll(".v49-cm-map-a").forEach((selA) => {
        const cat = selA.dataset.cat;
        const selB = card.querySelector(`.v49-cm-map-b[data-cat="${cat}"]`);
        const entry = { ..._catMappings[cat] };  // the choices for the other service stay
        delete entry[keyA];
        delete entry[keyB];
        if (selA.value) entry[keyA] = Number(selA.value);
        if (selB?.value) entry[keyB] = Number(selB.value);
        if (Object.keys(entry).length) out[cat] = entry;
      });
      _catMappings = out;
      return out;
    };

    fillCmdb = () => fetchJson("/api/v49/cmdb/config").then((c) => {
      card.querySelector("#v49-cm-en").checked = !!c.enabled;
      card.querySelector("#v49-cm-prov").value = c.provider || "netbox";
      card.querySelector("#v49-cm-url").value = c.baseUrl || "";
      setPlaceholder(card.querySelector("#v49-cm-tok"), c.apiTokenMasked || t("v48TkToken", "API Token"));
      card.querySelector("#v49-cm-site").value = c.siteSlug || "default";
      _catMappings = (c.categoryMappings && typeof c.categoryMappings === "object") ? c.categoryMappings : {};
      _catLoaded = true;
      card.querySelector("#v49-cm-status").textContent = c.lastSyncSummary || "";
      card.querySelector("#v49-cm-save").disabled = false;
    }).catch((e) => {  // empty fields must not replace what is saved
      card.querySelector("#v49-cm-status").textContent = `✕ ${e.message}`;
    });
    fillCmdb();

    card.querySelector("#v49-cm-load-opts")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      st.textContent = t("v24Loading", "Loading…");
      try {
        _cmdbOpts = await fetchJson("/api/v49/cmdb/options");
        _renderCatMap();
        st.textContent = "✓";
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });

    card.querySelector("#v49-cm-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      const tok = card.querySelector("#v49-cm-tok");
      try {
        await postJson("/api/v49/cmdb/config", {
          enabled: card.querySelector("#v49-cm-en").checked,
          provider: card.querySelector("#v49-cm-prov").value,
          baseUrl: card.querySelector("#v49-cm-url").value,
          apiToken: tok.value,
          siteSlug: card.querySelector("#v49-cm-site").value,
          ...(_catLoaded ? { categoryMappings: _collectCatMap() } : {}),
        }, authHeaders());
        if (tok.value) setPlaceholder(tok, "••••••••");
        tok.value = "";
        st.textContent = t("v48SavedOk", "Saved ✓");
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v49-cm-test")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      try { const r = await fetchJson("/api/v49/cmdb/test", { method: "POST", headers: authHeaders(), body: "{}" }); st.textContent = `✓ ${r.provider} (${r.version})`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v49-cm-sync")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      const out = card.querySelector("#v49-cm-result");
      st.textContent = t("v24Loading", "Loading…");
      out.textContent = "";
      try {
        const r = await fetchJson("/api/v49/cmdb/sync", { method: "POST", headers: authHeaders(), body: "{}" });
        const system = r.provider === "snipeit" ? "Snipe-IT" : "NetBox";
        const list = (title, names, count) => (count ? `<div style="margin-top:4px"><b>${esc(title)} (${count}):</b> ${names.map(esc).join(", ")}${count > names.length ? " …" : ""}</div>` : "");
        st.textContent = `✓ ${t("v49CmdbBoth", "In both")}: ${r.matchCount}`;
        out.innerHTML = list(t("v49CmdbOnlyMap", "Only on the map"), r.onlyOnMap || [], r.onlyOnMapCount)
          + list(t("v49CmdbOnlyThere", "Only in {system}").replace("{system}", system), r.onlyThere || [], r.onlyThereCount);
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v49-cm-push-open")?.addEventListener("click", async () => {
      const st = card.querySelector("#v49-cm-status");
      const out = card.querySelector("#v49-cm-result");
      const nodes = (window.LanMapApp?.getData?.()?.nodes || []).filter((n) => n?.id);
      if (!nodes.length) { st.textContent = t("v74DcMdmNone", "None"); return; }
      out.innerHTML = `
        <div style="border:1px solid var(--border);border-radius:8px;padding:8px;margin-top:4px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <b>${esc(t("cmdbPickDevsTitle", "Choose devices to send"))}</b>
            <button type="button" class="btn xs primary" id="v49-cm-preview-go">${esc(t("cmdbPreviewBtn", "Preview"))}</button>
          </div>
          <div style="max-height:110px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:4px">
            ${nodes.map((n) => `<label style="display:flex;align-items:center;gap:4px;font-size:11px"><input type="checkbox" class="v49-cm-dev-cb" value="${esc(n.id)}" /> ${esc(n.label || n.id)}</label>`).join("")}
          </div>
          <div id="v49-cm-preview-box" style="margin-top:6px"></div>
        </div>`;
      out.querySelector("#v49-cm-preview-go")?.addEventListener("click", async () => {
        const ids = Array.from(out.querySelectorAll(".v49-cm-dev-cb:checked")).map((cb) => cb.value);
        const pbox = out.querySelector("#v49-cm-preview-box");
        if (!ids.length) { pbox.textContent = t("cmdbPickDevsTitle", "Choose devices to send"); return; }
        pbox.textContent = t("v24Loading", "Loading…");
        try {
          const pv = await fetchJson("/api/v49/cmdb/push-preview", { method: "POST", headers: authHeaders(), body: JSON.stringify({ deviceIds: ids }) });
          const cr = pv.creates || [], up = pv.updates || [], sk = pv.skippedRemoteEdits || [];
          pbox.innerHTML = `
            <div style="margin-bottom:6px">${esc(t("cmdbPrevSummary", "Create: {c} · Update: {u} · Protected remote edits: {p}").replace("{c}", cr.length).replace("{u}", up.length).replace("{p}", sk.length))}</div>
            ${cr.length ? `<div><b>+</b> ${cr.map((x) => esc(x.fields.ip ? `${x.label} (${x.fields.ip})` : x.label)).join(", ")}</div><div>${cr.every((x) => Object.keys(x.mapping || {}).length > 1) ? "" : Object.values(pv.defaults || {}).map((d) => `${esc(d.what)}: <b>${esc(d.name)}</b>`).join(" · ")}</div>` : ""}
            ${up.length ? `<div><b>~</b> ${up.map((x) => `${esc(x.label)} (${Object.keys(x.fields).join(", ")})`).join(", ")}</div>` : ""}
            ${sk.length ? `<div style="color:var(--amber)">${sk.map((x) => `${esc(x.label)}.${esc(x.field)} = "${esc(x.remote_value)}"`).join(" · ")}</div>` : ""}
            ${(cr.length || up.length) ? `<button type="button" class="btn xs primary" id="v49-cm-apply-go" style="margin-top:6px">${esc(t("cmdbConfirmSendBtn", "Confirm & Send"))}</button>` : ""}`;
          pbox.querySelector("#v49-cm-apply-go")?.addEventListener("click", async () => {
            try {
              const hdrs = await stepUpHeaders(t("cmdbConfirmSendBtn", "Confirm & Send"));
              if (!hdrs) return;
              const res = await postJson("/api/v49/cmdb/push-apply", { deviceIds: ids }, hdrs);
              const wrong = [...(res.errors || []).map((x) => [x.label, x.error]), ...(res.created || []).filter((x) => x.ip_warning).map((x) => [x.label, x.ip_warning])];
              st.textContent = `${wrong.length ? "⚠" : "✓"} +${(res.created || []).length} · ~${(res.updated || []).length}`;
              pbox.innerHTML = wrong.map(([label, why]) => `<div style="color:var(--amber)">⚠ ${esc(label)}: ${esc(why)}</div>`).join("");
            } catch (err) { st.textContent = `✕ ${err.message}`; }
          });
        } catch (err) { pbox.textContent = `✕ ${err.message}`; }
      });
    });
  }

  function boot() {
    mountCmdbCard();
    window.addEventListener("lanmap:signed-in", () => fillCmdb());
    window.addEventListener("lanmap:langchange", () => redrawCard("settings-v49-cmdb-card", mountCmdbCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
