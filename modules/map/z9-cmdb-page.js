/* Z9 Control Center — The CMDB as a page of its own, for the sidebar. With the top bar it opens in a window. The content is z9-cmdb-list.js. */
(() => {
  "use strict";

  const { ico, tabWindow } = window.Z9Core;
  const NAME = "CMDB";
  const render = (...args) => window.Z9CmdbList.render(...args);
  // Every click on the button leads to the list. An item that somebody looks at stays open when only the language changes.
  const page = window.Z9SidebarPages.add({ id: "cmdb", name: () => NAME, feature: "cmdb", render, onClick: () => window.Z9CmdbList?.openAt("") });

  function openItem(ref) {
    window.Z9Features.open("cmdb", () => {
      window.Z9CmdbList.openAt(ref || "");
      if (page.isThere()) page.open();
      else tabWindow("z9-cmdb-window", `${ico("database", 16)} ${NAME}`, [{ id: "cmdb", name: () => NAME, render }], "cmdb", { width: 1180 });
    });
  }

  window.Z9CmdbPage = { openItem };
})();
