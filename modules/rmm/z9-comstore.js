/* Z9 Control Center — The ComStore, a tab of the scorecard card: apps to install on endpoints, and rules that keep them there and up to date. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, postConfirmed, drawCard, press, askDelete } = window.Z9Core;
  const { lookup, customers: loadCustomers, nameIn, faultLine } = window.Z9RmmHubs;

  // Asks which of the online endpoints get the app, and installs it there.
  async function deploy(item) {
    const [found, names] = await Promise.all([fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }), loadCustomers()]);
    const agents = (found.agents || []).map((a) => ({ ...a, customer: nameIn(names, a.customer_id) || "" }));
    const osKind = (o) => (/mac|darwin/i.test(o) ? "macos" : (/^win/i.test(o) ? "windows" : "linux"));
    const eligible = agents.filter((a) => a.online && !a.revoked && (item.os || []).includes(osKind(String(a.os || ""))));
    const none = t("comstoreNone", "Nothing was sent: no online endpoint can take {name}.", { name: item.name });
    if (!eligible.length) { toast(none, "err"); return; }
    const customers = [...new Set(eligible.map((a) => a.customer).filter(Boolean))].sort();
    const wrap = document.createElement("div");
    wrap.style.cssText = "max-width:460px;display:flex;flex-direction:column;gap:8px;font-size:12px";
    wrap.innerHTML = `
      ${customers.length ? `<select id="cs-pick-cust" aria-label="${esc(t("commonCustomer", "Customer"))}"><option value="">${esc(t("comstoreAllCust", "All customers"))}</option>${customers.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>` : ""}
      <div id="cs-pick-list" style="max-height:220px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px;display:flex;flex-direction:column;gap:4px"></div>
      <div style="display:flex;justify-content:flex-end;gap:6px"><button type="button" class="btn xs primary" id="cs-pick-go">${esc(t("appStoreInstall", "Install"))}</button></div>
    `;
    const renderList = () => {
      const cf = wrap.querySelector("#cs-pick-cust")?.value || "";
      const rows = eligible.filter((a) => !cf || a.customer === cf);
      wrap.querySelector("#cs-pick-list").innerHTML = rows.map((a) => `<label style="display:flex;align-items:center;gap:6px"><input type="checkbox" class="cs-pick-cb" value="${esc(a.agent_id)}" checked /> <strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint">${esc(a.customer || a.os || "")}</span></label>`).join("");
    };
    renderList();
    wrap.querySelector("#cs-pick-cust")?.addEventListener("change", renderList);
    const modal = window.Z9UI.openModal({ title: `${t("comstorePickTitle", "Select target endpoints")}: ${item.name}`, content: wrap });
    press(wrap.querySelector("#cs-pick-go"), async () => {
      const chosen = [...wrap.querySelectorAll(".cs-pick-cb:checked")].map((c) => c.value);
      if (!chosen.length) { toast(t("epErrNoTargets", "Pick at least one endpoint."), "err"); return; }
      const r = await postConfirmed("/api/v82/comstore/install", { item_id: item.id, target_agent_ids: chosen }, item.name);
      if (!r) return;
      window.Z9UI.closeModal(modal);
      const n = r.deployment?.dispatched_count || 0;
      if (n > 0) toast(t("comstoreDispatched", "Dispatched to {n} online endpoint(s).", { n }), "ok");
      else toast(none, "err");
    });
  }

  async function render(box, data, again, fresh) {
    const cs = data.comstore || { catalog: [], policies: [] };
    const found = await lookup("/api/v56/policies", "folders");  // without the folders only "all endpoints" could be chosen
    const folders = found.rows;
    // The rule in the form; none: a new one
    if (fresh === true || !(cs.policies || []).some((p) => p.id === box.dataset.editing)) box.dataset.editing = "";
    const folderLabel = (fid) => {
      if (!fid || fid === "root") return t("csPolFolderAll", "All endpoints (root)");
      const f = folders.find((x) => String(x.id) === String(fid));
      return f ? String(f.name || fid) : String(fid);
    };
    const appCatalog = (cs.catalog || []).filter((c) => (c.kind || "app") === "app");
    const appName = (aid) => (appCatalog.find((c) => c.id === aid)?.name || aid);
    const polRows = (cs.policies || []).map((p) => {
      const flags = [
        p.auto_install ? t("csPolAutoInstall", "Auto-install missing apps") : "",
        p.auto_update ? t("csPolAutoUpdate", "Auto-update installed apps") : "",
        p.scheduled ? t("csPolScheduled", "Run automatically every 6 hours") : "",
      ].filter(Boolean).join(" · ");
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
        <div style="min-width:0">
          <b>${esc(p.name)}</b> <span class="badge" style="font-size:10px">${esc(folderLabel(p.policy_folder_id))}</span>
          <div class="hint" style="font-size:11px">${esc((p.app_ids || []).map(appName).join(", ") || "—")}${flags ? ` · ${esc(flags)}` : ""}</div>
        </div>
        <span style="display:inline-flex;gap:4px;flex-shrink:0">
          <button type="button" class="btn xs" data-cs-pol-enforce="${esc(p.id)}">${esc(t("csPolEnforceBtn", "Enforce Now"))}</button>
          <button type="button" class="btn xs" data-cs-pol-edit="${esc(p.id)}">${esc(t("dnsCtlEditProv", "Edit"))}</button>
          <button type="button" class="btn xs" data-cs-pol-del="${esc(p.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
        </span>
      </div>`;
    }).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("csPolEmpty", "No ComStore software policies yet."))}</div>`;

    const items = (cs.catalog || []).map((c) =>
      `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
        <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.category)} · ${esc((c.os || []).map((o) => ({ windows: "Windows", macos: "macOS", linux: "Linux" })[o] || o).join(", "))})</span></span>
        <button type="button" class="btn xs" data-cs-deploy="${esc(c.id)}">${esc(t("comstoreQueueDeploy", "Queue"))}</button>
      </div>`
    ).join("");
    drawCard(box, `
      <div style="margin-bottom:12px;padding:10px;border:1px solid var(--border);border-radius:8px">
        <div style="font-weight:700;font-size:12.5px;margin-bottom:4px">${ico("box", 13)} ${esc(t("csPolHeading", "Software Policies"))}</div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("csPolHint", "Automatically install and keep chosen ComStore apps up to date on endpoints in a policy folder."))}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
          <input id="p29-csp-name" type="text" placeholder="${esc(t("csPolNamePh", "Policy name"))}" aria-label="${esc(t("csPolNamePh", "Policy name"))}" style="flex:1;min-width:140px" />
          <select id="p29-csp-folder" aria-label="${esc(t("csPolFolderAll", "All endpoints (root)"))}" style="min-width:150px">
            <option value="root">${esc(t("csPolFolderAll", "All endpoints (root)"))}</option>
            ${folders.map((f) => `<option value="${esc(f.id)}">${esc(f.name || f.id)}</option>`).join("")}
          </select>
          <button type="button" class="btn xs primary" id="p29-csp-save" ${found.fault ? "disabled" : ""}>${esc(t("csPolSaveBtn", "Save Policy"))}</button>
              <button type="button" class="btn xs" id="p29-csp-cancel" hidden>${esc(t("cancelBtn", "Cancel"))}</button>
        </div>
        ${faultLine(found)}
        <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:11.5px;margin-bottom:6px">
          <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-inst" checked /> ${esc(t("csPolAutoInstall", "Auto-install missing apps"))}</label>
          <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-upd" checked /> ${esc(t("csPolAutoUpdate", "Auto-update installed apps"))}</label>
          <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="p29-csp-sched" /> ${esc(t("csPolScheduled", "Run automatically every 6 hours"))}</label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;max-height:96px;overflow:auto;padding:6px;border:1px solid var(--border);border-radius:6px;margin-bottom:8px;font-size:11.5px">
          ${appCatalog.map((c) => `<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" class="p29-csp-app" data-id="${esc(c.id)}" value="${esc(c.id)}" /> ${esc(c.name)}</label>`).join("")}
        </div>
        <div style="display:flex;flex-direction:column;gap:5px">${polRows}</div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:6px">${items}</div>
    `, fresh);
    const $ = (id) => box.querySelector(`#p29-csp-${id}`);
    const policy = (id) => cs.policies.find((p) => p.id === id);
    const apps = [...box.querySelectorAll(".p29-csp-app")];
    const edit = (p) => {
      const folder = $("folder"), fid = p?.policy_folder_id || "root";
      if (![...folder.options].some((o) => o.value === fid)) folder.add(new Option(fid, fid));  // a deleted folder must not turn into "all endpoints"
      folder.value = fid;
      box.dataset.editing = p?.id || "";
      $("name").value = p?.name || "";
      $("inst").checked = p ? Boolean(p.auto_install) : true;
      $("upd").checked = p ? Boolean(p.auto_update) : true;
      $("sched").checked = Boolean(p?.scheduled);
      apps.forEach((cb) => { cb.checked = (p?.app_ids || []).includes(cb.value); });
      $("cancel").hidden = !p;
      if (p) $("name").focus();
    };
    $("cancel").hidden = !box.dataset.editing;
    $("cancel").addEventListener("click", () => edit(null));
    box.querySelectorAll("[data-cs-pol-edit]").forEach((b) => b.addEventListener("click", () => edit(policy(b.dataset.csPolEdit))));
    const heading = t("csPolHeading", "Software Policies");
    press($("save"), async () => {
      const id = box.dataset.editing, name = $("name").value.trim(), app_ids = apps.filter((cb) => cb.checked).map((cb) => cb.value);
      if (!app_ids.length) { toast(t("csPolPickApp", "Select at least one app first."), "warn"); return; }
      const body = { ...(id ? { id } : {}), name, policy_folder_id: $("folder").value, app_ids, auto_install: $("inst").checked, auto_update: $("upd").checked, scheduled: $("sched").checked };
      if (!(await postConfirmed("/api/v82/comstore/policies/save", body, name || heading))) return;
      toast(t("commonSavedToast", "Saved"), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-cs-pol-enforce]").forEach((b) => press(b, async () => {
      const r = await postConfirmed("/api/v82/comstore/policies/enforce", { policy_id: b.dataset.csPolEnforce }, b.textContent);
      if (!r) return;
      toast(t("csPolEnforcedMsg", "Enforced policy: {n} command(s) dispatched.", { n: (r.dispatched || []).length }), "ok");
      await again();
    }));
    box.querySelectorAll("[data-cs-pol-del]").forEach((b) => press(b, async () => {
      const id = b.dataset.csPolDel;
      if (!(await askDelete(policy(id).name)) || !(await postConfirmed("/api/v82/comstore/policies/delete", { id }, heading))) return;
      if (box.dataset.editing === id) edit(null);
      await again();
    }));
    box.querySelectorAll("[data-cs-deploy]").forEach((b) => press(b, () => deploy(cs.catalog.find((c) => c.id === b.dataset.csDeploy))));
  }

  window.Z9FleetScorecard.addTab("comstore", () => t("comstoreTabComStore", "ComStore"), render);
})();
