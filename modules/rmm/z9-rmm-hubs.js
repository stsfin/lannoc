/* Z9 Control Center — The two hubs of the RMM page, one for operations and one for service providers: a row of tabs that come from the
 * files of their features (addTab), and what those tabs share. */
(() => {
  "use strict";

  const { t, esc, trMsg, rmmHeaders, fetchJson, tabView } = window.LanMapCore;

  // The RMM page is drawn again all the time. The hub stays the same element, so what is typed in it stays too.
  function hub(order) {
    const tabs = {};
    let current = order[0], root = null, refresh = null;

    function mount(container) {
      if (!container) return;
      // A part of a module that is switched off (Settings → Modules) is not shown.
      const shown = order.map((id) => tabs[id]).filter((x) => x && (window.Z9_ENABLED_MODULES || {})[x.module] !== false);
      const key = [window.LanMapI18n?.getLang?.(), ...shown.map((x) => x.id)].join();
      if (root?.dataset.key === key) {
        container.replaceChildren(root);
        refresh?.();
        return;
      }
      root = document.createElement("div");
      root.className = "settings-card";
      root.style.cssText = "margin:0;gap:12px";
      root.dataset.key = key;
      root.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:8px"></div><div></div>`;
      container.replaceChildren(root);
      tabView(root.firstElementChild, root.lastElementChild, shown, current, (id) => { current = id; });
    }
    window.addEventListener("lanmap:langchange", () => { if (root?.isConnected) mount(root.parentElement); });

    const addTab = (id, name, render, module = "") => {
      tabs[id] = { id, name, module, render: (box, again, fresh) => { if (id === current) refresh = again; return render(box, again, fresh); } };
    };
    return { addTab, mount };
  }

  // A list that only helps to choose: the tab also opens without it, and says why it is missing.
  async function lookup(url, name) {
    try { return { rows: (await fetchJson(url, { headers: rmmHeaders() }))[name] || [], fault: "" }; } catch (e) { return { rows: [], fault: trMsg(e.message) }; }
  }
  const customers = () => lookup("/api/v56/rmm-agent/customers", "customers");
  const nameIn = (list, id) => list.rows.find((x) => x.id === id)?.name || id;
  const customerSelect = (id, list) => `<select id="${id}" aria-label="${esc(t("v75Customer", "Customer"))}"><option value="">${esc(t("v75Customer", "Customer"))}: —</option>${list.rows.map((c) => `<option value="${esc(c.id)}">${esc(c.name || c.id)}</option>`).join("")}</select>`;
  const faultLine = (...lists) => [...new Set(lists.map((x) => x.fault).filter(Boolean))].map((f) => `<div class="hint" role="alert" style="margin:0 0 8px;color:var(--danger,#ef4444)">⚠️ ${esc(f)}</div>`).join("");

  // Empties the fields of one form: what is typed in the others of the tab stays.
  const reset = (box, ...ids) => ids.forEach((id) => {
    const el = box.querySelector(`#${id}`);
    if (el.type === "checkbox") el.checked = el.defaultChecked;
    else if (el.options) el.selectedIndex = Math.max(0, [...el.options].findIndex((o) => o.defaultSelected));
    else el.value = el.defaultValue;
  });

  const ops = hub(["maint", "rings", "tls", "containers", "wan", "nocpro"]);
  const msp = hub(["policies", "psa", "portal", "fields", "integrations", "nocpro"]);
  [ops, msp].forEach((h) => h.addTab("nocpro", () => t("v28TabNocPro", "Rules, Probes & Quick Jobs"), (box) => window.LanNocNocPro.renderNocProTab(box)));

  window.LanNocRmmHubs = { ops, msp, lookup, customers, nameIn, customerSelect, faultLine, reset };
})();
