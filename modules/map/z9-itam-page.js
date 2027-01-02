/* Z9 Control Center — IT asset management as a page of its own, for the sidebar. With the top bar it opens in a window. The content is in
 * z9-itam-assets.js, z9-itam-stock.js and z9-itam-licenses.js. */
(() => {
  "use strict";

  const { t, esc, ico, tabWindow, subpages, tellSubpage } = window.Z9Core;
  const PARTS = () => [["", "box", t("itamPage", "Assets")], ["stock", "layers", t("itamStock", "Stock")], ["licenses", "key", t("itamLicenses", "Software licenses")]];
  const pageName = () => t("itamPage", "Assets"); // it stands under the heading ITAM in the sidebar
  let at = "";

  async function render(box, again) {
    const part = { "": "Z9ItamAssets", stock: "Z9ItamStock", licenses: "Z9ItamLicenses" }[at];
    const body = document.createElement("div");
    await window[part].render(body, again);
    box.innerHTML = `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">${PARTS().map(([id, icon, name]) => `<button type="button" class="btn sm ${id === at ? "primary" : ""}" data-part="${id}" aria-pressed="${id === at}">${ico(icon, 14)} ${esc(name)}</button>`).join("")}</div>`;
    box.appendChild(body);
    box.querySelectorAll("[data-part]").forEach((b) => b.addEventListener("click", () => { at = b.dataset.part; again(); }));
    tellSubpage();
  }

  const page = window.Z9SidebarPages.add({ id: "itam", name: pageName, feature: "itam", render });

  window.addEventListener("z9:item-closed", () => { if (document.getElementById("itam-view")?.classList.contains("hidden") === false) page.open(); });

  // The entries below the page in the sidebar.
  subpages.itam = {
    list: () => PARTS().map(([id, , label]) => ({ id, label })),
    current: () => at,
    open: (id) => { at = id; document.getElementById("tab-itam").click(); },
  };

  function open() {
    window.Z9Features.open("itam", () => {
      if (page.isThere()) page.open();
      else tabWindow("z9-itam-window", `${ico("box", 16)} ITAM`, [{ id: "itam", name: pageName, render }], "itam", { width: 1180 });
    });
  }

  window.Z9ItamPage = { open };
})();
