/* Merging a duplicate endpoint into the one to keep, linking an endpoint to a map device, and undoing either. */
(() => {
  "use strict";
  const { t, esc, toast, rmmHeaders, fetchJson, postJson } = window.LanMapCore;

  async function open() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:0;max-width:620px";
    const pickerHtml = (key, label, ph) => `
      <div data-pick="${key}" style="display:flex;flex-direction:column;gap:4px">
        <label style="font-size:12px;font-weight:600">${esc(label)}</label>
        <div class="v68-pick-sel" style="display:none;align-items:center;justify-content:space-between;gap:8px;padding:6px 10px;border:1px solid var(--accent,#3b82f6);border-radius:8px;font-size:12px"></div>
        <input type="search" class="v68-pick-q" placeholder="${esc(ph)}" autocomplete="off" />
        <div class="v68-pick-list" style="max-height:170px;overflow:auto;border:1px solid var(--border);border-radius:8px;display:none"></div>
      </div>`;
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 10px">${esc(t("v68MgIntro", "Combine a re-enrolled endpoint with its old record, or link an endpoint to a device on the LAN map. Search by hostname, IP address, MAC address, customer or ID."))}</p>
      <div id="v63-mg-suggested" style="margin-bottom:10px"></div>
      <div style="display:grid;gap:12px;margin-bottom:10px">
        ${pickerHtml("prim", t("v68MgPrimary", "Endpoint to keep"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("dup", t("v68MgDuplicate", "Duplicate endpoint to retire (optional)"), t("v68MgSearchAgents", "Search endpoints…"))}
        ${pickerHtml("node", t("v68MgNode", "LAN map device to link (optional)"), t("v68MgSearchDevices", "Search devices…"))}
      </div>
      <button type="button" class="btn xs primary" id="v63-mg-go" disabled>${esc(t("v68MgGo", "Merge / Link"))}</button>
      <div id="v63-mg-out" class="hint" style="font-size:11.5px;margin-top:8px"></div>
      <div id="v63-mg-list" style="margin-top:8px"></div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v68MgTitle", "Merge or link endpoints"), content: wrap });

    let everyone = [];
    let agents = [];
    let nodes = [];
    let mounted = false;
    // Everything the window lists, again after each merge and undo.
    const load = async () => {
      const get = (url) => fetchJson(url, { headers: rmmHeaders() });
      try { everyone = (await get("/api/v56/rmm-agent/list")).agents || []; } catch (_) {}
      agents = everyone.filter((a) => !a.revoked);  // a retired one can neither be kept nor retired again
      try { nodes = ((await get("/api/topology")).nodes || []).filter((n) => n && n.id); } catch (_) {}
      let merges = [];
      let suggested = [];
      try {
        const mr = await get("/api/v63/rmm/merges");
        merges = mr.merges || [];
        suggested = mr.suggested_duplicates || [];
      } catch (_) {}
      const sugBox = wrap.querySelector("#v63-mg-suggested");
      if (sugBox) {
        sugBox.innerHTML = !suggested.length ? "" : `<div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px"><strong style="display:block;margin-bottom:4px">${esc(t("mrgSuggestedHdr", "Possible duplicate enrollments"))}</strong>`
          + suggested.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 0"><span><strong>${esc(p.primary_hostname)}</strong> ← ${esc(p.duplicate_hostname)} <span class="badge">${esc(p.reason)}</span></span><button type="button" class="btn xs" data-sug-p="${esc(p.primary_agent_id)}" data-sug-d="${esc(p.duplicate_agent_id)}">${esc(t("mrgPickPairBtn", "Select pair"))}</button></div>`).join("") + `</div>`;
        sugBox.querySelectorAll("[data-sug-p]").forEach((b) => b.addEventListener("click", () => {
          const pa = agents.find((a) => a.agent_id === b.dataset.sugP);
          const da = agents.find((a) => a.agent_id === b.dataset.sugD);
          if (pa) choose("prim", pa);
          if (da) choose("dup", da);
        }));
      }
      const host = (id) => everyone.find((a) => a.agent_id === id)?.hostname || id;
      wrap.querySelector("#v63-mg-list").innerHTML = !merges.length ? "" : `<strong style="font-size:12px">${esc(t("mrgList", "Earlier merges and links"))}</strong>` + merges.slice(-20).reverse().map((m) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-top:1px solid var(--border);font-size:12px">
          <span><strong>${esc(host(m.primary_agent_id))}</strong> ← ${esc([m.duplicate_agent_id && host(m.duplicate_agent_id), nodes.find((n) => n.id === m.topology_node_id)?.label || m.topology_node_id].filter(Boolean).join(", "))}
            <span class="hint" style="margin:0">${esc(window.LanMapI18n?.formatTs?.(m.merged_at) ?? m.merged_at)} · ${esc(m.merged_by || "")}</span></span>
          <button type="button" class="btn xs" data-undo="${esc(m.merge_id)}">${esc(t("mrgUndo", "Undo"))}</button>
        </div>`).join("");
      if (mounted) ["prim", "dup", "node"].forEach((k) => choose(k, null));
    };
    await load();
    wrap.querySelector("#v63-mg-list").addEventListener("click", async (ev) => {
      const id = ev.target.closest("[data-undo]")?.dataset.undo;
      if (!id) return;
      try { await postJson("/api/v63/rmm/unmerge", { merge_id: id }); toast(t("v68MgDone", "Done."), "ok"); await load(); } catch (e) { toast(e.message, "err"); }
    });
    const sel = { prim: null, dup: null, node: null };
    const norm = (v) => String(v ?? "").toLowerCase();
    const macN = (v) => norm(v).replace(/[^0-9a-f]/g, "");
    const agentText = (a) => [a.hostname, a.ip, a.agent_id, a.customer_name, a.customer_id, a.site, a.os, a.serial, a.manufacturer, a.model, a.form_factor].map(norm).join(" ");
    const nodeText = (n) => [n.label, n.name, n.hostname, n.ip, n.mac, n.id, n.type, n.vendor].map(norm).join(" ");
    const nodeIps = (n) => [n.ip, ...(Array.isArray(n.ips) ? n.ips : [])].map(norm).filter(Boolean);
    // Likely matches for the chosen primary endpoint come first.
    const dupHint = (a) => sel.prim && a.agent_id !== sel.prim.agent_id && norm(a.hostname) && norm(a.hostname) === norm(sel.prim.hostname);
    const nodeHint = (n) => {
      const p = sel.prim;
      if (!p) return false;
      const host = norm(p.hostname);
      return (p.ip && nodeIps(n).includes(norm(p.ip)))
        || (host && (norm(n.hostname) === host || norm(n.label) === host || norm(n.name) === host))
        || (p.mac && macN(n.mac) && macN(n.mac) === macN(p.mac));
    };
    const agentRow = (a) => `<strong>${esc(a.hostname || a.agent_id)}</strong> <span class="hint" style="margin:0">${esc([a.ip, a.customer_name || a.site, a.os].filter(Boolean).join(" · "))}</span>
      <span class="badge" style="font-size:10px">${a.online ? esc(t("v56OnlineLbl", "Online")) : esc(t("v56OfflineLbl", "Offline"))}</span>
      <code style="font-size:10px;opacity:.7">${esc(a.agent_id)}</code>`;
    const nodeRow = (n) => `<strong>${esc(n.label || n.name || n.id)}</strong> <span class="hint" style="margin:0">${esc([n.ip, n.mac, n.type].filter(Boolean).join(" · "))}</span>
      <code style="font-size:10px;opacity:.7">${esc(n.id)}</code>`;
    const cfg = {
      prim: { items: () => agents, text: agentText, row: agentRow, key: (a) => a.agent_id, hint: () => false },
      dup: { items: () => agents.filter((a) => !sel.prim || a.agent_id !== sel.prim.agent_id), text: agentText, row: agentRow, key: (a) => a.agent_id, hint: dupHint },
      node: { items: () => nodes, text: nodeText, row: nodeRow, key: (n) => n.id, hint: nodeHint },
    };
    const syncGo = () => {
      const go = wrap.querySelector("#v63-mg-go");
      if (go) go.disabled = !(sel.prim && (sel.dup || sel.node));
    };
    const renderList = (k) => {
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const c = cfg[k];
      const q = norm(box.querySelector(".v68-pick-q").value).trim();
      const terms = q.split(/\s+/).filter(Boolean);
      let items = c.items().filter((it) => { const tx = c.text(it); return terms.every((w) => tx.includes(w)); });
      items.sort((x, y) => Number(c.hint(y)) - Number(c.hint(x)));
      const list = box.querySelector(".v68-pick-list");
      const show = !sel[k] && (q || items.some(c.hint) || document.activeElement === box.querySelector(".v68-pick-q"));
      list.style.display = show ? "block" : "none";
      if (!show) return;
      list.innerHTML = items.length
        ? items.slice(0, 50).map((it, i) => `<button type="button" data-i="${i}" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;width:100%;text-align:left;padding:6px 10px;border:0;border-bottom:1px solid var(--border);background:${c.hint(it) ? "var(--panel2)" : "transparent"};color:inherit;cursor:pointer;font-size:12px">${c.hint(it) ? `<span class="badge" style="font-size:10px">${esc(t("v68MgSuggested", "likely match"))}</span>` : ""}${c.row(it)}</button>`).join("")
          + (items.length > 50 ? `<div class="hint" style="padding:6px 10px;margin:0">${esc(t("v68MgMore", "{n} more: refine the search").replace("{n}", String(items.length - 50)))}</div>` : "")
        : `<div class="hint" style="padding:8px 10px;margin:0">${esc(t("v68MgNone", "Nothing matches."))}</div>`;
      list.querySelectorAll("[data-i]").forEach((btn) => btn.addEventListener("click", () => choose(k, items[Number(btn.dataset.i)])));
    };
    const choose = (k, it) => {
      sel[k] = it;
      const box = wrap.querySelector(`[data-pick="${k}"]`);
      const chip = box.querySelector(".v68-pick-sel");
      const q = box.querySelector(".v68-pick-q");
      if (it) {
        chip.innerHTML = `<span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${cfg[k].row(it)}</span><button type="button" class="btn xs">${esc(t("v68MgChange", "Change"))}</button>`;
        chip.style.display = "flex";
        q.style.display = "none";
        chip.querySelector("button").addEventListener("click", () => { choose(k, null); q.focus(); });
      } else {
        chip.style.display = "none";
        q.style.display = "";
      }
      if (k === "prim") {
        if (sel.dup && it && sel.dup.agent_id === it.agent_id) choose("dup", null);
        renderList("dup");
        renderList("node");
      }
      renderList(k);
      syncGo();
    };
    ["prim", "dup", "node"].forEach((k) => {
      const q = wrap.querySelector(`[data-pick="${k}"] .v68-pick-q`);
      q.addEventListener("input", () => renderList(k));
      q.addEventListener("focus", () => renderList(k));
    });
    mounted = true;
    if (!agents.length) wrap.querySelector("#v63-mg-out").textContent = t("v68MgNoAgents", "No RMM endpoints found.");

    wrap.querySelector("#v63-mg-go")?.addEventListener("click", async () => {
      const go = wrap.querySelector("#v63-mg-go");
      const what = [sel.dup ? `${t("v68MgRetire", "retire")} ${sel.dup.hostname || sel.dup.agent_id}` : "", sel.node ? `${t("v68MgLinkTo", "link to")} ${sel.node.label || sel.node.id}` : ""].filter(Boolean).join(", ");
      const label = t("v68MgGo", "Merge / Link");
      if (!(await window.LanMapUI.confirm(`${sel.prim.hostname || sel.prim.agent_id}: ${what}?`, { title: label, confirmText: label, cancelText: t("v64CmdCancel", "Cancel") }))) return;
      go.disabled = true;
      try {
        await postJson("/api/v63/rmm/merge", {
          primary_agent_id: sel.prim.agent_id,
          duplicate_agent_id: sel.dup?.agent_id || "",
          topology_node_id: sel.node?.id || "",
          topology_node_label: sel.node ? (sel.node.label || sel.node.name || "") : "",
        });
        wrap.querySelector("#v63-mg-out").textContent = "";
        toast(t("v68MgDone", "Done."), "ok");
        await load();
      } catch (e) {
        wrap.querySelector("#v63-mg-out").textContent = e.message;
        go.disabled = false;
      }
    });
  }

  window.LanMapEndpointMerge = { open };

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("rmmmerge", ...["v90HelpTRmmMerge", "Merge / link endpoints", [["v90HelpRmmMerge1", "Join two records of the same computer (for example after a reinstall), or link an endpoint to its device on the map so both show the same details."]]]);
})();
