/* Z9 Control Center — The Tools tab: one page per group of tools, and the links from a tool to its settings.
   The pages load when the tab is opened. A page adds itself with Z9ToolsTab.addPage({ id, order, label, draw }); draw(box) gets the same box each time. */
(() => {
  "use strict";

  const { t, esc, ico, subpages, tellSubpage } = window.Z9Core;
  const pages = [];
  let current = "utilities";

  async function draw() {
    const host = document.getElementById("tools-view");
    if (!host || !(await window.Z9Features.loadInto(host, "tools", draw))) return;
    if (!host.querySelector("#v47-tools-body")) {
      host.innerHTML = `
        <div class="v41-bar" style="max-width:1340px;margin:0 auto 14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap"></div>
        <div id="v47-tools-body" style="max-width:1340px;margin:0 auto"></div>`;
    }
    const bar = host.querySelector(".v41-bar");
    const body = host.querySelector("#v47-tools-body");
    bar.innerHTML = pages.map((p) => `<button type="button" class="v41-pill ${p.id === current ? "active" : ""}" data-sub="${p.id}">${esc(p.label())}</button>`).join("")
      + `<button type="button" class="btn xs" id="v47-replay-tour" style="margin-inline-start:auto">🎓 ${esc(t("toolsTourReplayBtn", "Interactive Tour"))}</button>`;
    bar.querySelectorAll("[data-sub]").forEach((b) => b.addEventListener("click", () => openPage(b.dataset.sub)));
    bar.querySelector("#v47-replay-tour").addEventListener("click", () => window.Z9Features.open("tour", () => window.Z9Tour.start()));
    for (const p of pages) {
      p.box ||= body.appendChild(document.createElement("div"));
      p.box.hidden = p.id !== current;
    }
    const page = pages.find((p) => p.id === current);
    page?.draw(page.box);
    tellSubpage();
  }

  function addPage(page) {
    pages.push(page);
    subpages.tools = {
      list: () => pages.map((p) => ({ id: p.id, label: p.label() })),
      current: () => current,
      open: (id) => { current = id; document.getElementById("tab-tools").click(); },
    };
    pages.sort((a, b) => a.order - b.order);
  }

  function openPage(id) {
    current = id;
    draw();
  }

  // The settings a tool works with, as small links: [{ key, label, cat }] or [{ key, label, tab }].
  function linksHtml(links) {
    if (!links?.length) return "";
    return `<div class="v42-dep-bar" style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin:4px 0 6px;font-size:10.5px;color:var(--muted)">
      <span>🔗 ${esc(t("toolsDepsLbl", "Links"))}:</span>
      ${links.map((d) => {
        const label = String(t(d.key, d.label));
        const zap = label.includes("⚡") ? ico("zap", 11) : "";
        return `<button type="button" class="v42-dep-link v47-dep-jump" data-tab="${esc(d.tab || "")}" data-cat="${esc(d.cat || "")}" style="cursor:pointer;font-size:10px;padding:1px 7px;border-radius:999px;background:rgba(56,189,248,.10);border:1px solid rgba(56,189,248,.38);color:var(--accent,#38bdf8);font-weight:600;display:inline-flex;align-items:center;gap:4px">● ${zap}${esc(label.replace(/⚡\s*/g, "").trim())} ↗</button>`;
      }).join("")}
    </div>`;
  }

  const wireLinks = (box) => box.querySelectorAll(".v47-dep-jump").forEach((btn) => btn.addEventListener("click", () => {
    const { tab, cat } = btn.dataset;
    document.getElementById(tab || "tab-settings")?.click();
    if (!tab) setTimeout(() => window._openSettingsCategory?.(cat), 80);
  }));

  window.Z9ToolsTab = { draw, openPage, linksHtml, wireLinks, addPage };

  window.addEventListener("z9:langchange", () => {
    if (document.getElementById("tools-view")?.classList.contains("hidden") === false) draw();
  });
})();
