/* Z9 Control Center — The CMDB as a page of its own, for the sidebar. With the top bar it opens in a window. The content is z9-cmdb-list.js. */
(() => {
  "use strict";

  const { t, ico, tabWindow } = window.Z9Core;
  const NAME = "CMDB";
  const pageName = () => t("cmdbItems", "Configuration items"); // it stands under the heading CMDB in the sidebar
  const render = (...args) => window.Z9CmdbList.render(...args);
  // Every click on the button leads to the list. An item that somebody looks at stays open when only the language changes.
  const page = window.Z9SidebarPages.add({ id: "cmdb", name: pageName, feature: "cmdb", render, onClick: () => window.Z9CmdbList?.openAt("") });

  function openItem(ref) {
    window.Z9Features.open("cmdb", () => {
      window.Z9CmdbList.openAt(ref || "");
      if (page.isThere() && window.Z9PageRights().cmdb) page.open();
      else {
        const win = tabWindow("z9-cmdb-window", `${ico("database", 16)} ${window.Z9PageRights().cmdb ? NAME : "ITAM"}`, [{ id: "cmdb", name: pageName, render }], "cmdb", { width: 1180 });
        const close = win.remove.bind(win);
        win.remove = () => { close(); window.dispatchEvent(new Event("z9:item-closed")); }; // the list below it may have changed
      }
    });
  }

  window.Z9CmdbPage = { openItem };
})();
