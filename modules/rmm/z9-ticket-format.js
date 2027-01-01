/* Z9 Control Center — A message of a ticket with its formatting: pictures that Z9 keeps are fetched, pictures on the internet only when somebody
 * asks. The HTML was cleaned by the server when it was saved (z9_ticket_format.py). */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const fetched = new Map(); // ticket and picture -> its address in this page
  const allowed = new Set(); // the messages whose pictures somebody has loaded from the internet

  // key: names the message on the page. inside: a note among technicians, where @names are marked.
  const show = (key, html, inside) => `${html.includes("data-remote=") && !allowed.has(key) ? `<button type="button" class="btn xs" data-load="${esc(key)}" title="${esc(t("tktPicWhy", "The sender can then see that the message was opened."))}" style="margin-top:6px">${ico("image", 12)} ${esc(t("tktPicLoad", "Load pictures from the internet"))}</button>` : ""}
    <div class="z9-rich" data-i18n-skip data-rich="${esc(key)}" ${inside ? "data-inside" : ""} style="margin-top:4px">${html}</div>`;

  function load(root) {
    root.querySelectorAll("img[data-remote]").forEach((img) => { img.referrerPolicy = "no-referrer"; img.src = img.dataset.remote; });
  }

  async function picture(img, id) {
    const key = `${id} ${img.dataset.pic}`;
    try {
      if (!fetched.has(key)) {
        fetched.set(key, fetch(`/api/v57/tickets/picture?id=${encodeURIComponent(id)}&name=${encodeURIComponent(img.dataset.pic)}`, { headers: authHeaders() })
          .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(r.statusText)))).then((b) => URL.createObjectURL(b)));
      }
      img.src = await fetched.get(key);
      img.addEventListener("click", () => window.open(img.src, "_blank", "noopener"));
    } catch {
      fetched.delete(key);
      img.replaceWith(`[${img.alt || t("edPicture", "Picture")}]`);
    }
  }

  function bind(box, tk, people) {
    box.querySelectorAll("[data-rich]").forEach((root) => {
      root.querySelectorAll("img[data-pic]").forEach((img) => picture(img, tk.id));
      if (allowed.has(root.dataset.rich)) load(root);
      if (!("inside" in root.dataset)) return;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), texts = [];
      while (walker.nextNode()) if (walker.currentNode.data.includes("@")) texts.push(walker.currentNode);
      for (const node of texts) node.replaceWith(document.createRange().createContextualFragment(Desk.people.marked(node.data, people)));
    });
    box.querySelectorAll("[data-load]").forEach((b) => b.addEventListener("click", () => {
      allowed.add(b.dataset.load);
      box.querySelectorAll("[data-rich]").forEach((root) => { if (root.dataset.rich === b.dataset.load) load(root); });
      b.remove();
    }));
  }

  Desk.format = { show, bind };
})();
