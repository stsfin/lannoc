/* Z9 Control Center — The knowledge base as a page of its own, for the sidebar. What is on it is z9-runbook-wiki.js. */
(() => {
  "use strict";

  const { t } = window.Z9Core;
  const page = window.Z9SidebarPages.add({ id: "kb", name: () => t("kbTitle", "Knowledge Base"), render: (...args) => window.Z9KnowledgeBase.render(...args) });

  // An article, or the list without an id: on the page, or with the top bar in the window Enterprise Ops.
  function openArticle(id) {
    window.Z9Features.open("ops", () => {
      window.Z9KnowledgeBase.want(id);
      if (page.isThere()) page.open();
      else window.Z9OpsWindow.open("wiki");
    });
  }

  window.Z9KbPage = { openArticle };
})();
