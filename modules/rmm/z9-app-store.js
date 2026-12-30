/* Z9 Control Center — The app store, a tab of the window "Deep Control": installs or removes an app on one endpoint, a group or all of them. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, rmmHeaders, fetchJson, postJson, postConfirmed, drawCard, press, askDelete } = window.Z9Core;
  const { addTab, target, targetSelect } = window.Z9DeepControl;
  const MANAGERS = ["winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew"];

  const parseTarget = (val) => {
          if (!val) return null;
          if (val === "__all__") return {};
          if (val.startsWith("os:")) return { os_filter: val.slice(3) };
          if (val.startsWith("role:")) return { role_filter: val.slice(5) };
          if (val.startsWith("grp:")) return { group_id: val.slice(4) };
          return { agent_ids: [val] };
        };

  async function render(box, again, fresh) {
    const cat = await fetchJson("/api/v59/software-catalog", { headers: rmmHeaders() });
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("appStoreTitle", "Zero-Touch Software Deployment Catalog"))}</h4>
              ${targetSelect("v59-app-agent")}
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="v59-cust-mgr" aria-label="${esc(t("epListColPkgMgrs", "Package managers"))}" style="width:120px">${MANAGERS.map((m) => `<option value="${m}">${m}</option>`).join("")}</select>
              <input id="v59-cust-pkg" type="text" placeholder="${esc(t("appStorePkgIdPh", "Package ID (e.g. sysinternals, VideoLAN.VLC, htop)"))}" style="flex:1.4;min-width:190px" />
              <input id="v59-cust-name" type="text" placeholder="${esc(t("appStoreDisplayNamePh", "Display Name (optional)"))}" style="flex:1;min-width:140px" />
              <button type="button" class="btn xs primary" id="v59-cust-install">${esc(t("appStoreInstallNow", "Install Now"))}</button>
              <button type="button" class="btn xs" id="v59-cust-add">${esc(t("appStoreAddToCatalog", "+ Add to Catalog"))}</button>
            </div>
            <div id="v78-appstore-status" role="status" style="display:none;padding:7px 10px;border-radius:8px;font-size:12px;font-weight:600"></div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px">
              ${(cat.catalog || []).map((a) => `
                <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px">
                  <div style="font-weight:700;font-size:12.5px">${esc(a.name)} <span class="badge" style="font-size:10px">${esc(a.category)}</span></div>
                  <div class="hint" style="font-size:10.5px">${MANAGERS.map((k) => a[k] && `${k}:${a[k]}`).filter(Boolean).join(" · ")}</div>
                  <div style="display:flex;gap:6px;margin-top:auto">
                    <button type="button" class="btn xs primary" data-app-act="install" data-app-id="${esc(a.id)}">${esc(t("appStoreInstall", "Install"))}</button>
                    <button type="button" class="btn xs" data-app-act="uninstall" data-app-id="${esc(a.id)}">${esc(t("appStoreUninstall", "Uninstall"))}</button>
                    ${a.own ? `<button type="button" class="btn xs" data-app-del="${esc(a.id)}" title="${esc(t("commonDelBtn", "Delete"))}" aria-label="${esc(t("commonDelBtn", "Delete"))}" style="margin-inline-start:auto">${ico("trash", 12)}</button>` : ""}
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
    `, fresh);
    const $ = (id) => box.querySelector(`#v59-${id}`);
    $("app-agent").value = target(); // an endpoint that is gone: nothing is chosen
    const say = (msg, ok = true) => {
      const el = box.querySelector("#v78-appstore-status");
      el.style.display = "block";
      el.style.background = ok ? "rgba(34,197,94,0.12)" : "rgba(239,68,68,0.12)";
      el.style.border = ok ? "1px solid rgba(34,197,94,0.45)" : "1px solid rgba(239,68,68,0.45)";
      el.style.color = ok ? "var(--green)" : "var(--red)";
      el.textContent = (ok ? "✓ " : "✕ ") + msg;
      if (!box.isConnected) toast(msg, ok ? "ok" : "err");  // another tab is open by now
    };
    const nameOf = (id) => (cat.catalog || []).find((a) => a.id === id)?.name || id;
    const deploy = async (btn, body, app, done) => {
      const sel = $("app-agent");
      const tgt = parseTarget(sel.value);
      if (!tgt) { say(t("epErrNoTargets", "Pick at least one endpoint."), false); return; }
      if (!tgt.agent_ids && !(await window.Z9UI.confirm(t("dcAppConfirm", "{act}: {app} → {target}. Continue?", { act: btn.textContent.trim(), app, target: sel.selectedOptions[0].textContent }), { danger: body.action === "uninstall" }))) return;
      try {
        const r = await postConfirmed("/api/v59/software/deploy", { ...body, ...tgt }, t("appStoreTitle", "Zero-Touch Software Deployment Catalog"));
        if (!r) return;
        const rows = r.deployment?.results || [];
        const n = rows.filter((x) => x.status === "queued").length;
        const skipped = rows.filter((x) => x.status === "skipped").length;
        say(done(n) + (skipped ? ` · ${t("dcAppSkipped", "{n} skipped: the app has no package for their system.", { n: skipped })}` : ""), n > 0);
      } catch (e) { say(trMsg(e.message), false); }
    };
    const typedApp = () => {
      const pkg = $("cust-pkg").value.trim();
      if (!pkg) say(t("appStoreToastEnterPkg", "Enter a package ID first"), false);
      return { mgr: $("cust-mgr").value, pkg };
    };
    press($("cust-install"), async (ev) => {
      const { mgr, pkg } = typedApp();
      if (pkg) await deploy(ev.currentTarget || $("cust-install"), { action: "install", custom_pkg: pkg, pkg_manager: mgr }, pkg, (n) => t("appStoreToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)", { mgr, pkg, n }));
    });
    press($("cust-add"), async () => {
      const { mgr, pkg } = typedApp();
      if (!pkg) return;
      const name = $("cust-name").value.trim() || pkg;
      await postJson("/api/v59/software/save", { name, category: "Custom", [mgr]: pkg });
      toast(t("appStoreToastAddedCatalog", "Added {name} ({mgr}:{pkg}) to catalog", { name, mgr, pkg }), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-app-act]").forEach((b) => press(b, () => deploy(b, { app_id: b.dataset.appId, action: b.dataset.appAct }, nameOf(b.dataset.appId),
      (n) => t("appStoreToastQueuedAct", "Queued {act} on {n} endpoint(s)", { act: b.textContent.trim(), n }))));
    box.querySelectorAll("[data-app-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(nameOf(b.dataset.appDel)))) return;
      await postJson("/api/v59/software/remove", { id: b.dataset.appDel });
      await again();
    }));
  }

  addTab("apps", () => t("appStoreTabApps", "App Store"), render);
})();
