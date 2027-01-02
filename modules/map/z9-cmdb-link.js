/* Z9 Control Center — Opens the page of an item in the CMDB: from a link, from the address /?item=ID, and from the panel of a device or cable. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;

  // Without the sidebar the CMDB is there only if the server wants it (z9-tab-visibility.js). The code of a label opens its item all the same.
  const shown = () => !document.body.classList.contains("z9-no-cmdb");

  // ref: the key of the item ("device:…", "cable:…"), its ID or its serial number. Empty: the list.
  const go = (ref) => window.Z9Features.open("sidebar", () => window.Z9CmdbPage.openItem(ref));

  const button = (ref) => `<button type="button" class="btn xs z9-in-cmdb" data-cmdb-item="${esc(ref)}">${ico("database", 12)} ${esc(t("cmdbOpen", "Open in CMDB"))}</button>`;

  document.addEventListener("click", (e) => {
    const btn = e.target.closest?.("[data-cmdb-item]");
    if (btn && shown()) go(btn.dataset.cmdbItem);
  });

  const { Z9LinkOpener } = window;
  const opening = Z9LinkOpener.open("item", async (ref) => { go(ref); return true; });
  window.Z9CmdbLink = { go, button, shown, isOpening: () => opening };
})();
