/* Z9 Control Center — The settings card for updates & installs of third-party apps on endpoints: custom apps, OS/role/group targets, schedule, preview and run now. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;

  async function mountAppPatchingCard(fresh) {
    const card = newSettingsCard("settings-v62-apppatch-card", "rmm");
    if (!card) return;
    const title = `${ico("download", 16)} ${esc(t("appPatchTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}`;
    const pol = await loadOrSay(card, title, "/api/v62/app-patching/policy", mountAppPatchingCard, rmmHeaders());
    if (!pol) return;

    const groups = Array.isArray(pol.available_groups) ? pol.available_groups : [];
    const groupById = Object.fromEntries(groups.map((g) => [g.id, g.name || g.id]));
    let apps = (pol.apps || []).map((a) => ({
      ...a,
      action: a.action === "install" ? "install" : "update",
      targets: {
        oses: Array.isArray(a.targets?.oses) ? [...a.targets.oses] : [],
        roles: Array.isArray(a.targets?.roles) ? [...a.targets.roles] : [],
        group_ids: Array.isArray(a.targets?.group_ids) ? [...a.targets.group_ids] : [],
      },
    }));
    let openEditorId = null;

    const [, day = "Sun", time = "03:00"] = /^(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}:\d{2})$/.exec(String(pol.maintenance_window || "").trim()) || [];
    const dayName = (i) => new Intl.DateTimeFormat(window.Z9I18n?.getLang?.() || "en", { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + i)));
    const shown = card.querySelector("#v62-ap-out")?.textContent || "";

    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("appPatchEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("appPatchDesc", "Keep common third-party apps up to date on the endpoints, with a rule for each app."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("appPatchPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by Z9 Control Center. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>

      <div id="v62-ap-list" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:6px;margin-bottom:8px"></div>
      <div id="v62-ap-editor" style="display:none;margin-bottom:8px;padding:10px 12px;border:1px solid var(--border);border-radius:9px;background:var(--panel2)"></div>

      <details id="v62-ap-add-box" style="margin-bottom:10px;border:1px solid var(--border);border-radius:9px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12px;list-style:none;display:flex;align-items:center;justify-content:space-between">
          <span>+ ${esc(t("apAddAppTitle", "Add custom application"))}</span>
          <span class="hint" style="margin:0;font-size:11px;font-weight:400">${esc(t("commonClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
          <div style="display:grid;grid-template-columns:minmax(160px,1.2fr) minmax(140px,1fr);gap:8px">
            <label style="display:flex;flex-direction:column;gap:2px">
              <span class="hint" style="margin:0">${esc(t("apAppName", "Application name"))}</span>
              <input id="v62-ap-new-name" type="text" maxlength="80" placeholder="Tailscale" />
            </label>
            <label style="display:flex;flex-direction:column;gap:2px">
              <span class="hint" style="margin:0">${esc(t("apAppAction", "Mode"))}</span>
              <select id="v62-ap-new-action">
                <option value="update">${esc(t("apActionUpdate", "Update only (if installed)"))}</option>
                <option value="install">${esc(t("apActionInstall", "Install & keep updated"))}</option>
              </select>
            </label>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px">
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">winget (Windows)</span><input id="v62-ap-new-winget" type="text" placeholder="Tailscale.Tailscale" style="font-family:monospace;font-size:11.5px" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">apt (Debian/Ubuntu)</span><input id="v62-ap-new-apt" type="text" placeholder="tailscale" style="font-family:monospace;font-size:11.5px" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">dnf (Fedora/RHEL)</span><input id="v62-ap-new-dnf" type="text" placeholder="tailscale" style="font-family:monospace;font-size:11.5px" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">zypper (openSUSE)</span><input id="v62-ap-new-zypper" type="text" placeholder="tailscale" style="font-family:monospace;font-size:11.5px" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">brew (macOS)</span><input id="v62-ap-new-brew" type="text" placeholder="tailscale" style="font-family:monospace;font-size:11.5px" /></label>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:12px;align-items:center">
            <span class="hint" style="margin:0;font-weight:600">${esc(t("apTargetsLbl", "Targets"))}:</span>
            <label class="check-row"><input type="checkbox" class="v62-ap-new-os" value="windows" /> Windows</label>
            <label class="check-row"><input type="checkbox" class="v62-ap-new-os" value="linux" /> Linux</label>
            <label class="check-row"><input type="checkbox" class="v62-ap-new-os" value="macos" /> macOS</label>
            <span style="opacity:.4">|</span>
            <label class="check-row"><input type="checkbox" class="v62-ap-new-role" value="workstation" /> ${esc(t("apRoleWorkstations", "Workstations"))}</label>
            <label class="check-row"><input type="checkbox" class="v62-ap-new-role" value="server" /> ${esc(t("apRoleServers", "Servers"))}</label>
          </div>
          ${groups.length ? `
          <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
            <span class="hint" style="margin:0;font-weight:600">${esc(t("apGroupsLbl", "Asset groups"))}:</span>
            ${groups.map((g) => `<label class="check-row"><input type="checkbox" class="v62-ap-new-grp" value="${esc(g.id)}" /> ${esc(g.name || g.id)}</label>`).join("")}
          </div>` : ""}
          <div style="display:flex;gap:8px;align-items:center">
            <button type="button" class="btn xs primary" id="v62-ap-add-btn">+ ${esc(t("apAddAppBtn", "Add application"))}</button>
            <span class="hint" style="margin:0;font-size:11px">${esc(t("apTargetsHint", "Leave platforms, roles, or groups unticked to apply to all."))}</span>
          </div>
        </div>
      </details>

      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("appPatchCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("rmmGrpInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("rmmGrpInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("appPatchWindow", "Maintenance window (server time)"))}
          <select id="v62-ap-day" aria-label="${esc(t("appPatchWindow", "Maintenance window (server time)"))}" ${pol.cadence === "daily" ? "hidden" : ""}>${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => `<option value="${d}" ${d.toLowerCase() === day.toLowerCase() ? "selected" : ""}>${esc(dayName(i))}</option>`).join("")}</select>
          <input id="v62-ap-win" type="time" value="${esc(time.padStart(5, "0"))}" required />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("appPatchHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps set to Install & keep updated are also installed where missing."))}
        ${pol.last_run_at ? `<br>${esc(t("appPatchLast", "Last run"))}: ${esc(window.Z9I18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("appPatchSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("appPatchSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("appPatchPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("appPatchRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `, fresh);

    const $ = (id) => card.querySelector(`#v62-ap-${id}`);
    const showOut = (text) => { $("out").textContent = text; $("out").style.display = text ? "block" : "none"; };
    const showDay = () => { $("day").hidden = $("cad").value === "daily"; };
    if (fresh !== true) showOut(shown);
    showDay();
    $("cad").addEventListener("change", showDay);

    const targetBadges = (a) => {
      const chips = [];
      for (const os of (a.targets?.oses || [])) chips.push(os === "windows" ? "Win" : (os === "macos" ? "macOS" : "Linux"));
      for (const r of (a.targets?.roles || [])) chips.push(r === "server" ? t("apRoleServers", "Servers") : t("apRoleWorkstations", "Workstations"));
      for (const gid of (a.targets?.group_ids || [])) chips.push(groupById[gid] || gid);
      return chips.length ? `<div style="display:flex;flex-wrap:wrap;gap:3px;margin-top:3px">${chips.map((c) => `<span class="badge" style="font-size:9px;opacity:.85">${esc(c)}</span>`).join("")}</div>` : "";
    };

    const renderApps = () => {
      const list = $("list");
      list.innerHTML = apps.map((a) => `
        <div style="padding:6px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;display:flex;flex-direction:column;gap:2px;${a.rule === "block" ? "opacity:.68" : ""}">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
            <label class="check-row" style="margin:0;flex:1;min-width:0">
              <input type="checkbox" class="v62-ap-cb" id="v62-ap-app-${esc(a.id)}" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} />
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(a.name)}">${esc(a.name)}</span>
            </label>
            <span style="display:flex;gap:4px;align-items:center;flex-shrink:0">
              <span class="badge ${a.action === "install" && a.rule !== "block" ? "ok" : ""}" style="font-size:9.5px">${esc(a.rule === "block" ? t("appPatchNever", "never update") : (a.action === "install" ? t("apBadgeInstall", "install + update") : t("appPatchAuto", "auto-update")))}</span>
              <button type="button" class="btn xs v62-ap-cfg" data-aid="${esc(a.id)}" title="${esc(t("apEditTargets", "Edit targets & mode"))}" style="padding:1px 5px">⚙</button>
              ${a.custom ? `<button type="button" class="btn xs v62-ap-del" data-aid="${esc(a.id)}" title="${esc(t("deleteBtn", "Delete"))}" style="padding:1px 5px">✕</button>` : ""}
            </span>
          </div>
          ${targetBadges(a)}
        </div>`).join("");

      list.querySelectorAll(".v62-ap-cb").forEach((cb) => cb.addEventListener("change", () => {
        const item = apps.find((x) => x.id === cb.dataset.aid);
        if (item) {
          item.rule = cb.checked ? "allow" : "block";
          renderApps();
        }
      }));
      list.querySelectorAll(".v62-ap-cfg").forEach((btn) => btn.addEventListener("click", () => {
        openEditorId = openEditorId === btn.dataset.aid ? null : btn.dataset.aid;
        renderEditor();
      }));
      list.querySelectorAll(".v62-ap-del").forEach((btn) => btn.addEventListener("click", () => {
        apps = apps.filter((x) => x.id !== btn.dataset.aid);
        if (openEditorId === btn.dataset.aid) openEditorId = null;
        renderApps();
        renderEditor();
      }));
    };

    const renderEditor = () => {
      const box = $("editor");
      const a = apps.find((x) => x.id === openEditorId);
      if (!a) {
        box.style.display = "none";
        box.innerHTML = "";
        return;
      }
      box.style.display = "block";
      box.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
          <strong style="font-size:12.5px">${esc(a.name)} — ${esc(t("apEditTargets", "Edit targets & mode"))}</strong>
          <button type="button" class="btn xs" id="v62-ap-ed-close">✕</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:8px">
            <span>${esc(t("apAppAction", "Mode"))}:</span>
            <select id="v62-ap-ed-action">
              <option value="update" ${a.action !== "install" ? "selected" : ""}>${esc(t("apActionUpdate", "Update only (if installed)"))}</option>
              <option value="install" ${a.action === "install" ? "selected" : ""}>${esc(t("apActionInstall", "Install & keep updated"))}</option>
            </select>
          </label>
          <div style="display:flex;flex-wrap:wrap;gap:12px;align-items:center">
            <span class="hint" style="margin:0;font-weight:600">${esc(t("apTargetsLbl", "Targets"))}:</span>
            ${["windows", "linux", "macos"].map((os) => `<label class="check-row"><input type="checkbox" class="v62-ap-ed-os" value="${os}" ${a.targets.oses.includes(os) ? "checked" : ""} /> ${os === "windows" ? "Windows" : (os === "macos" ? "macOS" : "Linux")}</label>`).join("")}
            <span style="opacity:.4">|</span>
            <label class="check-row"><input type="checkbox" class="v62-ap-ed-role" value="workstation" ${a.targets.roles.includes("workstation") ? "checked" : ""} /> ${esc(t("apRoleWorkstations", "Workstations"))}</label>
            <label class="check-row"><input type="checkbox" class="v62-ap-ed-role" value="server" ${a.targets.roles.includes("server") ? "checked" : ""} /> ${esc(t("apRoleServers", "Servers"))}</label>
          </div>
          ${groups.length ? `
          <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
            <span class="hint" style="margin:0;font-weight:600">${esc(t("apGroupsLbl", "Asset groups"))}:</span>
            ${groups.map((g) => `<label class="check-row"><input type="checkbox" class="v62-ap-ed-grp" value="${esc(g.id)}" ${a.targets.group_ids.includes(g.id) ? "checked" : ""} /> ${esc(g.name || g.id)}</label>`).join("")}
          </div>` : `<div class="hint" style="margin:0;font-size:11px">${esc(t("apNoGroupsHint", "No asset groups yet — create device groups under RMM → Asset Groups to target specific fleets."))}</div>`}
          ${a.custom ? `
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:6px;padding-top:6px;border-top:1px solid var(--border)">
            ${[["winget", "winget"], ["apt", "apt"], ["dnf", "dnf"], ["zypper", "zypper"], ["brew", "brew"]].map(([k, lbl]) => `
              <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${lbl}</span><input class="v62-ap-ed-pkg" data-k="${k}" type="text" value="${esc(a[k] || "")}" style="font-family:monospace;font-size:11.5px" /></label>`).join("")}
          </div>` : ""}
        </div>`;

      box.querySelector("#v62-ap-ed-close")?.addEventListener("click", () => { openEditorId = null; renderEditor(); });
      box.querySelector("#v62-ap-ed-action")?.addEventListener("change", (ev) => { a.action = ev.target.value; renderApps(); });
      box.querySelectorAll(".v62-ap-ed-os").forEach((cb) => cb.addEventListener("change", () => {
        a.targets.oses = [...box.querySelectorAll(".v62-ap-ed-os:checked")].map((x) => x.value);
        renderApps();
      }));
      box.querySelectorAll(".v62-ap-ed-role").forEach((cb) => cb.addEventListener("change", () => {
        a.targets.roles = [...box.querySelectorAll(".v62-ap-ed-role:checked")].map((x) => x.value);
        renderApps();
      }));
      box.querySelectorAll(".v62-ap-ed-grp").forEach((cb) => cb.addEventListener("change", () => {
        a.targets.group_ids = [...box.querySelectorAll(".v62-ap-ed-grp:checked")].map((x) => x.value);
        renderApps();
      }));
      box.querySelectorAll(".v62-ap-ed-pkg").forEach((inp) => inp.addEventListener("input", () => {
        a[inp.dataset.k] = inp.value.trim();
      }));
    };

    renderApps();

    press($("add-btn"), async () => {
      const name = ($("new-name")?.value || "").trim();
      const winget = ($("new-winget")?.value || "").trim();
      const apt = ($("new-apt")?.value || "").trim();
      const dnf = ($("new-dnf")?.value || "").trim();
      const zypper = ($("new-zypper")?.value || "").trim();
      const brew = ($("new-brew")?.value || "").trim();
      if (!name || !(winget || apt || dnf || zypper || brew)) {
        toast(t("apAddAppNeedFields", "Enter an application name and at least one package ID."), "err");
        return;
      }
      const nextApps = [...apps, {
        name,
        custom: true,
        rule: "allow",
        action: $("new-action")?.value === "install" ? "install" : "update",
        winget, apt, dnf, zypper, brew,
        targets: {
          oses: [...card.querySelectorAll(".v62-ap-new-os:checked")].map((x) => x.value),
          roles: [...card.querySelectorAll(".v62-ap-new-role:checked")].map((x) => x.value),
          group_ids: [...card.querySelectorAll(".v62-ap-new-grp:checked")].map((x) => x.value),
        },
      }];
      await postJson("/api/v62/app-patching/policy", {
        enabled: $("en").checked,
        apps: nextApps,
        cadence: $("cad").value,
        maintenance_window: `${$("day").value} ${$("win").value}`,
      });
      toast(t("apAppAddedToast", "Application added to patching policy."), "ok");
      await mountAppPatchingCard(true);
    });

    press($("save"), async () => {
      await postJson("/api/v62/app-patching/policy", {
        enabled: $("en").checked,
        apps,
        cadence: $("cad").value,
        maintenance_window: `${$("day").value} ${$("win").value}`,
      });
      toast(t("appPatchSaved", "App patching policy saved."), "ok");
      await mountAppPatchingCard(true);
    });
    press($("dry"), async () => {
      const scripts = (await postJson("/api/v62/app-patching/run", { dry_run: true, apps })).scripts || {};
      showOut(["windows", "macos", "linux"].map((k) => `# ${k}\n${scripts[k] || "–"}`).join("\n\n"));
    });
    press($("run"), async () => {
      if (!(await window.Z9UI.confirm(t("appPatchRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?")))) return;
      const r = await postConfirmed("/api/v62/app-patching/run", { dry_run: false, apps }, t("appPatchRunNow", "Update now"));
      if (r) toast(t("commonSchedSent", "Sent to {n} endpoint(s), skipped {s}", { n: r.sent ?? 0, s: r.skipped ?? 0 }), "ok");
    });
  }

  keepCard(mountAppPatchingCard);
})();
