/* Z9 Control Center — The names and profile pictures of the people who can sign in, for every page that shows who did something. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.Z9Core;

  const known = new Map(); // a name as the logs write it -> {displayName, picture, …}
  let list = null, asking = null;

  const key = (name) => String(name || "").trim().toLowerCase();
  const shownName = (p, name) => p?.displayName || (p?.username === "Admin PIN" ? t("presenceAdmin", "Administrator") : p?.username === "Emergency code" ? t("bgCode", "Emergency code") : String(name || p?.username || ""));

  function initials(name) {
    const words = String(name).trim().split(/[\s._-]+/).filter(Boolean);
    return ((words[0]?.[0] || "?") + (words.length > 1 ? words[words.length - 1][0] : "")).toUpperCase();
  }

  // The round picture, or the initials on a colour that stays the same for a name.
  function face(p, size = 20) {
    const name = shownName(p, p?.username);
    const box = `width:${size}px;height:${size}px;font-size:${Math.round(size * 0.42)}px`;
    if (p?.picture) return `<img class="z9-face" src="${esc(p.picture)}" alt="" style="${box}" />`;
    const hue = [...key(name)].reduce((n, c) => (n * 31 + c.codePointAt(0)) % 360, 7);
    return `<span class="z9-face" aria-hidden="true" style="${box};background:hsl(${hue} 45% 38%)">${esc(initials(name))}</span>`;
  }

  // Only somebody who can sign in gets a face: a helpdesk or an API token is just a name.
  const inside = (name, size) => {
    const p = known.get(key(name));
    return (p ? face(p, size) : "") + `<span>${esc(p ? shownName(p, name) : name)}</span>`;
  };

  // A person in a list. The picture comes in by itself once the names are loaded.
  function tag(name, size = 18) {
    if (!name) return "";
    load();
    return `<span class="z9-person" data-person="${esc(name)}" data-size="${size}" data-i18n-skip>${inside(name, size)}</span>`;
  }

  function redraw() {
    document.querySelectorAll(".z9-person").forEach((el) => { el.innerHTML = inside(el.dataset.person, Number(el.dataset.size)); });
  }

  // Everybody, loaded once. Without them the pages show the names as they are.
  function load() {
    if (list) return Promise.resolve(list);
    asking = asking || fetchJson("/api/v90/people", { headers: authHeaders() }).then((d) => {
      list = d.people || [];
      known.clear();
      list.forEach((p) => p.names.forEach((n) => known.set(key(n), p)));
      redraw();
      return list;
    }).catch(() => []).finally(() => { asking = null; });
    return asking;
  }

  function refresh() {
    list = null;
    if (document.querySelector(".z9-person")) load();
  }

  ["z9:signed-in", "z9:accounts-changed", "z9:my-account"].forEach((name) => window.addEventListener(name, refresh));
  window.addEventListener("z9:langchange", redraw);

  window.Z9People = { face, tag, load, shownName };
})();
