/* Z9 Control Center — The card with the fleet's scorecard in Settings → RMM. Its tabs for update rules and the ComStore come from their own
 * files (addTab); the scorecard itself and the audit log are here. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, newSettingsCard, keepCard, loadOrSay, moreRows, tabView } = window.LanMapCore;
  const URL = "/api/v82/overview", ORDER = ["scorecard", "patch", "comstore", "audit"], RECORDS = 6;
  const tabs = {};
  let current = "scorecard", refresh = null, loaded = null;

  // render(box, data, again, fresh): data is what the server answers on /api/v82/overview
  const addTab = (id, name, render) => {
    tabs[id] = {
      id, name,
      render: async (box, again, fresh) => {
        if (id === current) refresh = again;
        const data = loaded || await fetchJson(URL, { headers: rmmHeaders() });
        loaded = null;
        await render(box, data, again, fresh);
      },
    };
  };

  async function mount() {
    const card = newSettingsCard("z9-phase29-card", "rmm");
    if (!card) return;
    const title = `${ico("building", 16)} ${esc([t("v82TabScorecard", "Scorecard"), t("v82TabPatch", "Patch Policies"), t("v82TabComStore", "ComStore"), t("v61AirgapLog", "Audit log")].join(" · "))}`;
    const data = await loadOrSay(card, title, URL, mount, rmmHeaders());
    if (!data) return;
    loaded = data;
    const shown = ORDER.filter((id) => id !== "audit" || data.compliance_audit);  // only for those who may read it
    const key = [window.LanMapI18n?.getLang?.(), ...shown].join();
    if (card.dataset.drawn === key) { refresh?.(); return; }
    card.dataset.drawn = key;
    card.innerHTML = `
      <div class="settings-card-head"><h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px"></div>
      <div></div>`;
    tabView(card.children[1], card.children[2], shown.map((id) => tabs[id]), current, (id) => { current = id; });
  }

    const pct = (v) => (v == null ? "—" : `${v}%`);  // a value no endpoint has reported is not 100%

  addTab("scorecard", () => t("v82TabScorecard", "Scorecard"), (box, data) => {
    const sc = data.scorecard || {};
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:10px">
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("v82GradeLbl", "Executive Grade"))}</div>
          <div style="font-size:20px;font-weight:700;color:var(--ok,#22c55e)">${esc(sc.grade || "—")}${sc.composite_score == null ? "" : ` (${esc(sc.composite_score)})`}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("v82PatchPctLbl", "Patch Compliance"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.patch_compliance_pct))}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("v47MobOnline", "Online"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.sla_uptime_pct))}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("v82EncPctLbl", "Encryption"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.encryption_pct))}</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn xs primary" href="/api/v82/scorecard?format=html" target="_blank" rel="noopener">${esc(t("v82ExportScorecard", "Open Printable Scorecard"))}</a>
        <span class="hint" style="font-size:11.5px;align-self:center">${esc(t("v82LifecycleCount", "Hardware lifecycle flags"))}: ${(sc.lifecycle_flags || []).length}</span>
      </div>`;
  });

  addTab("audit", () => t("v61AirgapLog", "Audit log"), (box, data) => {
    const aud = data.compliance_audit || { chain_valid: true, total_records: 0, records: [] };
    const rows = (aud.records || []).slice(0, RECORDS).map((r) =>
      `<div style="font-size:11.5px;padding:4px 6px;border-bottom:1px solid var(--border)"><code>#${esc(r.seq)}</code> <b>${esc(r.actor)}</b> · ${esc(r.action)} · ${esc(r.target)} <span class="hint">${esc(String(r.hash || "").slice(0, 10))}…</span></div>`
    ).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v82NoAuditRecs", "No compliance chain entries recorded yet."))}</div>`;
    box.innerHTML = `
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <span class="v24-pill ${aud.chain_valid ? "ok" : "err"}" style="font-size:11px">${aud.chain_valid ? esc(t("v82ChainValid", "SHA-256 Audit Chain Verified")) : esc(t("v82ChainBroken", "Audit Chain Integrity Warning"))} (${esc(aud.total_records || 0)})</span>
      </div>
      <div>${rows}${moreRows(Number(aud.total_records || 0), RECORDS)}</div>`;
  });

  keepCard(mount);
  window.LanNocFleetScorecard = { addTab };
})();

/* Z9 Control Center — Rules for operating system updates, a tab of the scorecard card: which are approved, after how many days. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, serverText, postJson, postConfirmed, drawCard, press, askDelete } = window.LanMapCore;
  const RULES = "/api/v82/patch-policies";
  const ACTIONS = () => ({ approve: t("v83PpApprove", "Auto-approve"), manual: t("v83PpManual", "Manual review"), decline: t("v83PpDecline", "Decline") });
  const kind = (c) => ({ security: t("v75Security", "Security"), critical: t("v84LvlCritical", "Critical"), feature: t("updKindFeature", "Features"), preview: t("updKindPreview", "Previews") }[c] || c);

  function render(box, data, again, fresh) {
    const pe = data.patch_enterprise || { policies: [] };
    const polList = pe.policies || [];
    const polRows = polList.map((p, idx) =>
      `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
        <span><span class="badge" style="font-size:10px;margin-right:4px">#${idx + 1}</span><b>${esc(p.name)}</b> · ${esc((p.categories || []).map(kind).join(", "))} → <code>${esc(ACTIONS()[p.action] || p.action)}</code> (${esc(t("v83DelayDays", "delay {n} d", { n: p.delay_days }))})</span>
        <span style="display:inline-flex;gap:3px;flex-shrink:0">
          <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="-1" ${idx === 0 ? "disabled" : ""} title="${esc(t("moveUp", "Move up"))}" aria-label="${esc(t("moveUp", "Move up"))}">▲</button>
          <button type="button" class="btn xs" data-move-ppol="${idx}" data-dir="1" ${idx === polList.length - 1 ? "disabled" : ""} title="${esc(t("moveDown", "Move down"))}" aria-label="${esc(t("moveDown", "Move down"))}">▼</button>
          <button type="button" class="btn xs" data-del-ppol="${esc(p.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
        </span>
      </div>`
    ).join("");
    drawCard(box, `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="p29-pp-name" type="text" placeholder="${esc(t("v83PolicyNamePh", "Policy name"))}" aria-label="${esc(t("v83PolicyNamePh", "Policy name"))}" style="flex:1;min-width:140px" />
        <select id="p29-pp-act">${Object.entries(ACTIONS()).map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("")}</select>
        <input id="p29-pp-delay" type="number" min="0" max="90" value="3" style="width:66px" title="${esc(t("v83DelayDaysTip", "Delay (days)"))}" aria-label="${esc(t("v83DelayDaysTip", "Delay (days)"))}" />
        <button type="button" class="btn xs primary" id="p29-pp-add">+ ${esc(t("v82AddPolicyBtn", "Add Policy"))}</button>
        <button type="button" class="btn xs" id="p29-pp-eval">${esc(t("v86EvalPatchesBtn", "Evaluate Now"))}</button>
      </div>
      <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;margin-bottom:8px"><input type="checkbox" id="p29-pp-auto" ${pe.auto_install ? "checked" : ""} /> ${esc(t("v86PatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)"))}</label>
      <div style="display:flex;flex-direction:column;gap:5px">${polRows}</div>`, fresh);
    const $ = (id) => box.querySelector(`#p29-pp-${id}`);
    press($("add"), async () => {
      await postJson(`${RULES}/save`, { name: $("name").value.trim(), action: $("act").value, delay_days: Number($("delay").value || 0), categories: ["security", "critical"] });
      toast(t("v82Saved", "Saved"), "ok");
      await again(true);
    });
    const auto = $("auto");
    auto.addEventListener("change", async () => {
      const url = "/api/v82/patch-enterprise/auto-install", body = { enabled: auto.checked };
      auto.disabled = true;
      try {
        if (await (auto.checked ? postConfirmed(url, body, t("v86PatchAutoInstall", "Install approved updates automatically (checked every 15 minutes)")) : postJson(url, body))) {
          auto.defaultChecked = body.enabled;
          toast(t("v82Saved", "Saved"), "ok");
        }
      } catch (e) { toast(trMsg(e.message), "err"); }
      auto.checked = auto.defaultChecked;
      auto.disabled = false;
    });
    press($("eval"), async () => {
      const r = await postConfirmed("/api/v82/patch-enterprise/evaluate-now", {}, t("v82TabPatch", "Patch Policies"));  // it installs what they approve
      if (!r) return;
      const failed = r.failed || [];
      failed.slice(0, 5).forEach((f) => toast(`${f.hostname}: ${serverText(f.error_key, f.error, f.error_params)}`, "err"));
      if (failed.length > 5) toast(serverText("listMore", "+{n} more", { n: failed.length - 5 }), "err");
      toast(t("v86PatchesEvaluated", "Evaluated {n} pending patches ({d} endpoints dispatched).", { n: r.evaluated || 0, d: r.dispatched_endpoints || 0 }), "ok");
    });
    box.querySelectorAll("[data-move-ppol]").forEach((b) => press(b, async () => {
      const ids = polList.map((p) => p.id), i = Number(b.dataset.movePpol), j = i + Number(b.dataset.dir);
      [ids[i], ids[j]] = [ids[j], ids[i]];
      await postJson(`${RULES}/reorder`, { ordered_ids: ids });
      await again();
    }));
    box.querySelectorAll("[data-del-ppol]").forEach((b) => press(b, async () => {
      if (!(await askDelete(polList.find((p) => p.id === b.dataset.delPpol)?.name || ""))) return;
      await postJson(`${RULES}/delete`, { id: b.dataset.delPpol });
      await again();
    }));
  }

  window.LanNocFleetScorecard.addTab("patch", () => t("v82TabPatch", "Patch Policies"), render);
})();

/* Z9 Control Center — The ComStore, a tab of the scorecard card: apps to install on endpoints, and rules that keep them there and up to date. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, postConfirmed, drawCard, press, askDelete } = window.LanMapCore;
  const { lookup, customers: loadCustomers, nameIn, faultLine } = window.LanNocRmmHubs;

  // Asks which of the online endpoints get the app, and installs it there.
  async function deploy(item) {
    const [found, names] = await Promise.all([fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }), loadCustomers()]);
    const agents = (found.agents || []).map((a) => ({ ...a, customer: nameIn(names, a.customer_id) || "" }));
    const osKind = (o) => (/mac|darwin/i.test(o) ? "macos" : (/^win/i.test(o) ? "windows" : "linux"));
    const eligible = agents.filter((a) => a.online && !a.revoked && (item.os || []).includes(osKind(String(a.os || ""))));
    const none = t("v88ComstoreNone", "Nothing was sent: no online endpoint can take {name}.", { name: item.name });
    if (!eligible.length) { toast(none, "err"); return; }
    const customers = [...new Set(eligible.map((a) => a.customer).filter(Boolean))].sort();
    const wrap = document.createElement("div");
    wrap.style.cssText = "max-width:460px;display:flex;flex-direction:column;gap:8px;font-size:12px";
    wrap.innerHTML = `
      ${customers.length ? `<select id="cs-pick-cust" aria-label="${esc(t("v75Customer", "Customer"))}"><option value="">${esc(t("v86ComstoreAllCust", "All customers"))}</option>${customers.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>` : ""}
      <div id="cs-pick-list" style="max-height:220px;overflow:auto;border:1px solid var(--border);border-radius:8px;padding:6px;display:flex;flex-direction:column;gap:4px"></div>
      <div style="display:flex;justify-content:flex-end;gap:6px"><button type="button" class="btn xs primary" id="cs-pick-go">${esc(t("v74DcInstall", "Install"))}</button></div>
    `;
    const renderList = () => {
      const cf = wrap.querySelector("#cs-pick-cust")?.value || "";
      const rows = eligible.filter((a) => !cf || a.customer === cf);
      wrap.querySelector("#cs-pick-list").innerHTML = rows.map((a) => `<label style="display:flex;align-items:center;gap:6px"><input type="checkbox" class="cs-pick-cb" value="${esc(a.agent_id)}" checked /> <strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint">${esc(a.customer || a.os || "")}</span></label>`).join("");
    };
    renderList();
    wrap.querySelector("#cs-pick-cust")?.addEventListener("change", renderList);
    const modal = window.LanMapUI.openModal({ title: `${t("v86ComstorePickTitle", "Select target endpoints")}: ${item.name}`, content: wrap });
    press(wrap.querySelector("#cs-pick-go"), async () => {
      const chosen = [...wrap.querySelectorAll(".cs-pick-cb:checked")].map((c) => c.value);
      if (!chosen.length) { toast(t("epErrNoTargets", "Pick at least one endpoint."), "err"); return; }
      const r = await postConfirmed("/api/v82/comstore/install", { item_id: item.id, target_agent_ids: chosen }, item.name);
      if (!r) return;
      window.LanMapUI.closeModal(modal);
      const n = r.deployment?.dispatched_count || 0;
      if (n > 0) toast(t("v86ComstoreDispatched", "Dispatched to {n} online endpoint(s).", { n }), "ok");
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
          <button type="button" class="btn xs" data-cs-pol-edit="${esc(p.id)}">${esc(t("v87EditProv", "Edit"))}</button>
          <button type="button" class="btn xs" data-cs-pol-del="${esc(p.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
        </span>
      </div>`;
    }).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("csPolEmpty", "No ComStore software policies yet."))}</div>`;

    const items = (cs.catalog || []).map((c) =>
      `<div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid var(--border);border-radius:6px;font-size:12px">
        <span><b>${esc(c.name)}</b> <span class="hint">(${esc(c.category)} · ${esc((c.os || []).map((o) => ({ windows: "Windows", macos: "macOS", linux: "Linux" })[o] || o).join(", "))})</span></span>
        <button type="button" class="btn xs" data-cs-deploy="${esc(c.id)}">${esc(t("v82QueueDeploy", "Queue"))}</button>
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
      toast(t("v82Saved", "Saved"), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-cs-pol-enforce]").forEach((b) => press(b, async () => {
      const r = await postConfirmed("/api/v82/comstore/policies/enforce", { policy_id: b.dataset.csPolEnforce }, b.textContent);
      if (!r) return;
      toast(t("csPolEnforcedMsg", "Enforced policy: {n} command(s) dispatched.", { n: r.dispatched || 0 }), "ok");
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

  window.LanNocFleetScorecard.addTab("comstore", () => t("v82TabComStore", "ComStore"), render);
})();
