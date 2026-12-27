/* Z9 Control Center — The settings card that compares the map with JSM Assets. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, loadOrSay, drawCard, say, press, ensureCardVisibility, stepUpHeaders } = window.LanMapCore;

  async function mountJsmAssetsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v50-jsm-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v50-jsm-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "rmm";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const title = `🔷 ${esc(t("v50JsmTitle", "JSM Assets comparison"))}`;
    const c = await loadOrSay(card, title, "/api/v50/jsm-assets/config", () => mountJsmAssetsCard());
    if (!c) return;
    const field = (id, label, value, ph, type = "text") => `<label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(label)}</span><input id="v50-jsm-${id}" type="${type}" value="${esc(value)}" placeholder="${esc(ph)}" /></label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v50-jsm-test">🔌 ${esc(t("v48TestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50JsmDesc", "Shows which devices on the map are missing from JSM Assets, and the other way round. Nothing is changed in either place."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        ${field("url", "API Base URL", c.baseUrl || "https://api.atlassian.com", "https://api.atlassian.com")}
        ${field("ws", "Workspace ID", c.workspaceId || "", "xxxxxxxx-xxxx-xxxx")}
        ${field("sch", "Object Schema ID", c.schemaId || "1", "1")}
        ${field("email", "Atlassian Email", c.email || "", "noc@company.com")}
        ${field("tok", "API Token", "", c.apiTokenMasked || "API Token", "password")}
        ${field("ot", `Object Type ID (${t("optionalLabel", "optional")})`, c.objectTypeId || "", "12")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-jsm-en" ${c.enabled ? "checked" : ""} /> ${esc(t("v48Enabled", "Enabled"))}</label>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v50-jsm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-sync">🔄 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
        <button type="button" class="btn xs" id="v50-jsm-push-open">${esc(t("cmdbSendDevsBtn", "Send Devices…"))}</button>
        <span class="hint" id="v50-jsm-status" style="font-size:11px"></span>
      </div>
      <div class="hint" id="v50-jsm-result" style="font-size:11.5px;margin-top:6px;max-height:240px;overflow:auto"></div>
    `, fresh === true);

    press(card.querySelector("#v50-jsm-save"), async () => {
      await fetchJson("/api/v50/jsm-assets/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-jsm-en").checked,
          baseUrl: card.querySelector("#v50-jsm-url").value,
          workspaceId: card.querySelector("#v50-jsm-ws").value,
          schemaId: card.querySelector("#v50-jsm-sch").value,
          objectTypeId: card.querySelector("#v50-jsm-ot").value,
          email: card.querySelector("#v50-jsm-email").value,
          apiToken: card.querySelector("#v50-jsm-tok").value,
        }),
      });
      await mountJsmAssetsCard(true);
      say("v50-jsm-status", t("v48SavedOk", "Saved ✓"));
    });
    press(card.querySelector("#v50-jsm-test"), async () => {
      const st = card.querySelector("#v50-jsm-status");
      try { const r = await fetchJson("/api/v50/jsm-assets/test", { method: "POST", headers: authHeaders(), body: "{}" }); st.textContent = `✓ ${(r.schemas || []).map((s) => `${s.id}: ${s.name}`).join(" · ") || r.schemaCount}`; }
      catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    press(card.querySelector("#v50-jsm-sync"), async () => {
      const st = card.querySelector("#v50-jsm-status");
      const out = card.querySelector("#v50-jsm-result");
      st.textContent = t("v24Loading", "Loading…");
      out.textContent = "";
      try {
        const r = await fetchJson("/api/v50/jsm-assets/sync", { method: "POST", headers: authHeaders(), body: "{}" });
        const list = (title, names, count) => (count ? `<div style="margin-top:4px"><b>${esc(title)} (${count}):</b> ${names.map(esc).join(", ")}${count > names.length ? " …" : ""}</div>` : "");
        st.textContent = `✓ ${t("v49CmdbBoth", "In both")}: ${r.matchCount}`;
        out.innerHTML = list(t("v49CmdbOnlyMap", "Only on the map"), r.onlyOnMap || [], r.onlyOnMapCount)
          + list(t("v49CmdbOnlyThere", "Only in {system}").replace("{system}", "JSM Assets"), r.onlyThere || [], r.onlyThereCount);
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v50-jsm-push-open")?.addEventListener("click", async () => {
      const st = card.querySelector("#v50-jsm-status");
      const out = card.querySelector("#v50-jsm-result");
      const nodes = (window.LanMapApp?.getData?.()?.nodes || []).filter((n) => n?.id);
      if (!nodes.length) { st.textContent = t("v74DcMdmNone", "None"); return; }
      out.innerHTML = `
        <div style="border:1px solid var(--border);border-radius:8px;padding:8px;margin-top:4px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <b>${esc(t("cmdbPickDevsTitle", "Choose devices to send"))}</b>
            <button type="button" class="btn xs primary" id="v50-jsm-preview-go">${esc(t("cmdbPreviewBtn", "Preview"))}</button>
          </div>
          <div style="max-height:110px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:4px">
            ${nodes.map((n) => `<label style="display:flex;align-items:center;gap:4px;font-size:11px"><input type="checkbox" class="v50-jsm-dev-cb" value="${esc(n.id)}" /> ${esc(n.label || n.id)}</label>`).join("")}
          </div>
          <div id="v50-jsm-preview-box" style="margin-top:6px"></div>
        </div>`;
      press(out.querySelector("#v50-jsm-preview-go"), async () => {
        const ids = Array.from(out.querySelectorAll(".v50-jsm-dev-cb:checked")).map((cb) => cb.value);
        const pbox = out.querySelector("#v50-jsm-preview-box");
        if (!ids.length) { pbox.textContent = t("cmdbPickDevsTitle", "Choose devices to send"); return; }
        pbox.textContent = t("v24Loading", "Loading…");
        try {
          const pv = await fetchJson("/api/v50/jsm-assets/push-preview", { method: "POST", headers: authHeaders(), body: JSON.stringify({ deviceIds: ids }) });
          const cr = pv.creates || [], up = pv.updates || [], sk = pv.skippedRemoteEdits || [];
          pbox.innerHTML = `
            <div style="margin-bottom:6px">${esc(t("cmdbPrevSummary", "Create: {c} · Update: {u} · Protected remote edits: {p}").replace("{c}", cr.length).replace("{u}", up.length).replace("{p}", sk.length))}</div>
            ${cr.length ? `<div><b>+</b> ${cr.map((x) => esc(x.label)).join(", ")}</div>` : ""}
            ${up.length ? `<div><b>~</b> ${up.map((x) => `${esc(x.label)} (${Object.keys(x.fields).join(", ")})`).join(", ")}</div>` : ""}
            ${sk.length ? `<div style="color:var(--amber)">${sk.map((x) => `${esc(x.label)}.${esc(x.field)} = "${esc(x.remote_value)}"`).join(" · ")}</div>` : ""}
            ${(cr.length || up.length) ? `<button type="button" class="btn xs primary" id="v50-jsm-apply-go" style="margin-top:6px">${esc(t("cmdbConfirmSendBtn", "Confirm & Send"))}</button>` : ""}`;
          press(pbox.querySelector("#v50-jsm-apply-go"), async () => {
            try {
              const hdrs = await stepUpHeaders(t("cmdbConfirmSendBtn", "Confirm & Send"));
              if (!hdrs) return;
              const res = await postJson("/api/v50/jsm-assets/push-apply", { deviceIds: ids }, hdrs);
              st.textContent = `✓ +${(res.created || []).length} · ~${(res.updated || []).length}${res.errors?.length ? ` · ✕${res.errors.length}` : ""}`;
              // Sent: the same preview must not go out a second time. What was refused is listed with its reason.
              pbox.innerHTML = (res.errors || []).map((x) => `<div>✕ ${esc([x.label || x.id, x.error].filter(Boolean).join(": "))}</div>`).join("");
            } catch (err) { st.textContent = `✕ ${err.message}`; }
          });
        } catch (err) { pbox.textContent = `✕ ${err.message}`; }
      });
    });
  }

  function boot() {
    mountJsmAssetsCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => mountJsmAssetsCard());
    window.addEventListener("lanmap:signed-in", mountJsmAssetsCard);
    window.addEventListener("lanmap:langchange", mountJsmAssetsCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
