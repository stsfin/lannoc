/* Z9 Control Center — The boxes that features add to the side panel of a device. */
(() => {
  "use strict";

  const parts = [];

  // place: "top" (under the fields) or "tools" (further down). part: {html(node), bind(q, node, panel)}; q finds an element of the panel by its id.
  function add(place, order, part) {
    parts.push({ place, order, ...part });
    parts.sort((a, b) => a.order - b.order);
  }

  const html = (place, node) => (node ? parts.filter((p) => p.place === place).map((p) => p.html(node) || "").join("") : "");

  function bind(place, panel, node) {
    const q = (id) => (panel || document).querySelector(`#${id}`);
    for (const p of parts) if (p.place === place) p.bind?.(q, node, panel);
  }

  window.LanMapDevicePanel = { add, html, bind };
})();
